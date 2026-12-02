#!/usr/bin/env python3
"""
Log Monitor para Agente-Monitor
Lee logs JSONL generados por rsyslog (MikroTik/OLTs) y los envía filtrados a Redis
para que el Agente LLM pueda analizarlos en tiempo real.
"""

import hashlib
import json
import time
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
import redis
from redis.exceptions import ConnectionError as RedisConnectionError
import yaml
import logging
import sys

# systemd ejecuta este script directamente (/usr/bin/python3 scripts/log_monitor.py),
# así que sys.path[0] es scripts/: hay que añadir la raíz del repo para importar src/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.syslog_severity import effective_severity

# ==================== CONFIGURACIÓN ====================
LOG_FILE = "/home/server/agente-monitor/mikrotik-syslog/logs/all.jsonl"
REDIS_HOST = "127.0.0.1"
REDIS_PORT = 6380
REDIS_DB = 0
REDIS_QUEUE = "cola_logs_para_llm"
TAIL_SLEEP = 0.1
NODES_YAML = "/home/server/agente-monitor/config/nodes.yaml"
LLM_CONFIG = "/home/server/agente-monitor/config/llm_config.json"

# Al arrancar, Redis solo tendría eventos nuevos: el tail salta al EOF. Con
# este backfill se recuperan los últimos minutos del archivo para que un
# reinicio no oculte fallos recientes (p. ej. un netwatch "down").
BACKFILL_MINUTES = max(0, int(os.getenv("SYSLOG_BACKFILL_MINUTES", "1440")))
BACKFILL_MAX_BYTES = max(0, int(os.getenv("SYSLOG_BACKFILL_MAX_BYTES", str(64 * 1024 * 1024))))
# El rsyslog de este host escribe la hora local con sufijo "+00:00". Con
# "local" se interpreta como hora local del servidor (la misma zona del tail);
# "utc" respeta el offset real para productores correctamente sincronizados.
BACKFILL_TS_MODE = os.getenv("SYSLOG_BACKFILL_TS_MODE", "local").lower()
BACKFILL_DONE = {"done": False}

# Rendimiento: agrupa escrituras en Redis y evita trabajo por línea
BATCH_MAX = 500                    # eventos máximos por pipeline
ZSET_MAX = 10000                   # tamaño de syslog:recent
DEVICE_RECENT_MAX = 1000           # tamaño de syslog:device:<ip>:recent
DEVICE_MAP_RELOAD_SECONDS = 60     # recarga nodes.yaml como mucho 1 vez/min

# Archivo de eventos normalizados: copia duradera de los eventos que alimentan
# casos. Rotación mensual, 12 meses de retención (spec §5.1.1).
EVENTOS_DIR = Path(__file__).resolve().parents[1] / "logs"
EVENTOS_FILE = EVENTOS_DIR / "incidents_events.jsonl"
_ARCHIVO_MES = None
_PIPELINE = None
_PIPELINE_CLIENT_ID = None

# ==================== LOGGING DEL PROPIO SCRIPT ====================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("log_monitor")

# ==================== MAPEO DE DISPOSITIVOS DESDE NODES.YAML ====================
DEVICE_MAP = {}
LAST_NODES_MTIME = 0

def load_device_map():
    global DEVICE_MAP, LAST_NODES_MTIME
    try:
        if not os.path.exists(NODES_YAML):
            logger.warning(f"No se encuentra {NODES_YAML}, usando mapeo vacío")
            return
        mtime = os.path.getmtime(NODES_YAML)
        if mtime == LAST_NODES_MTIME and DEVICE_MAP:
            return
        with open(NODES_YAML, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f) or {}
        new_map = {}
        for node_group in data.get('nodes', []):
            group_name = node_group.get('name') or ''
            # MikroTiks
            for mk in node_group.get('mikrotiks', []) or []:
                ip = str(mk.get('ip', '')).strip()
                if not ip:
                    continue
                new_map[ip] = {
                    'device_ip': ip,
                    'device_name': mk.get('hostname') or mk.get('name') or ip,
                    'device_type': 'mikrotik',
                    'node_id': mk.get('hostname') or ip,
                    'site': group_name,
                    'role': mk.get('role') or '',
                    'modelo': mk.get('modelo') or '',
                    'conectado_a': mk.get('conectado_a') or ''
                }
            # OLTs
            for olt in node_group.get('olts', []) or []:
                ip = str(olt.get('ip', '')).strip()
                if not ip:
                    continue
                new_map[ip] = {
                    'device_ip': ip,
                    'device_name': olt.get('hostname') or olt.get('descripcion') or ip,
                    'device_type': 'olt',
                    'node_id': olt.get('hostname') or ip,
                    'site': group_name,
                    'modelo': olt.get('modelo') or '',
                    'pon_count': olt.get('pon_count'),
                    'conectado_a': olt.get('conectado_a') or ''
                }
        DEVICE_MAP = new_map
        LAST_NODES_MTIME = mtime
        logger.info(f"Mapa de dispositivos cargado: {len(DEVICE_MAP)} entradas desde nodes.yaml")
    except Exception as e:
        logger.warning(f"Error cargando nodes.yaml: {e}")

LAST_MAP_CHECK = 0.0

def maybe_reload_device_map():
    """Recarga nodes.yaml como máximo cada DEVICE_MAP_RELOAD_SECONDS.

    Antes se llamaba a load_device_map() por cada línea (un os.stat por línea,
    ~424/s). Ahora el stat se hace como mucho una vez por minuto.
    """
    global LAST_MAP_CHECK
    ahora = time.monotonic()
    if ahora - LAST_MAP_CHECK < DEVICE_MAP_RELOAD_SECONDS:
        return
    LAST_MAP_CHECK = ahora
    load_device_map()

# ==================== ESTADO DEL LLM ====================
LLM_STATE = {"mtime": None, "enabled": True}

def llm_habilitado():
    """Lee config/llm_config.json (con caché por mtime).

    Si el LLM está deshabilitado no se encola nada en cola_logs_para_llm.
    """
    try:
        mtime = os.path.getmtime(LLM_CONFIG)
        if LLM_STATE["mtime"] != mtime:
            with open(LLM_CONFIG, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            LLM_STATE["enabled"] = bool(cfg.get("enabled", True))
            LLM_STATE["mtime"] = mtime
            logger.info(f"LLM {'habilitado' if LLM_STATE['enabled'] else 'deshabilitado'} (config)")
        return LLM_STATE["enabled"]
    except Exception:
        # Ante la duda, preservar el comportamiento anterior (no perder eventos)
        return True

# ==================== CONEXIÓN A REDIS ====================
def get_redis_client():
    while True:
        try:
            client = redis.Redis(
                host=REDIS_HOST,
                port=REDIS_PORT,
                db=REDIS_DB,
                decode_responses=True,
                socket_connect_timeout=5,
                retry_on_timeout=True
            )
            client.ping()
            logger.info(f"✅ Conectado a Redis en {REDIS_HOST}:{REDIS_PORT}")
            return client
        except RedisConnectionError as e:
            logger.warning(f"⚠️  No se pudo conectar a Redis ({e}). Reintentando en 5s...")
            time.sleep(5)

# ==================== FILTRO DE EVENTOS RELEVANTES ====================
KEYWORDS_RELEVANTES = [
    'error', 'fail', 'failed', 'failure',
    'warning', 'warn',
    'critical', 'alert',
    'down', 'up', 'link', 'flap',
    'denied', 'drop', 'blocked',
    'login', 'logout', 'auth', 'authentication', 'invalid', 'wrong password',
    'dhcp', 'lease',
    'pppoe', 'radius',
    'interface', 'ether', 'sfp', 'fiber',
    'temperature', 'voltage', 'fan',
    'reboot', 'restart', 'shutdown',
    'backup', 'config', 'changed',
    'ospf', 'bgp', 'routing',
    'firewall', 'nat',
    'user', 'account'
]

SEVERIDADES_RELEVANTES = ['warning', 'err', 'crit', 'alert', 'emerg', 'error', 'critical']

# Tags de depuración (p.ej. "pppoe,ppp,debug,packet"): ruido de paquetes PPPoE.
# Se descartan salvo que la severidad sea realmente relevante.
DEBUG_TAG_RE = re.compile(r"(^|,)debug(,|$)")

# El relay del host (scripts/syslog_relay.py) antepone la IP real del equipo al
# mensaje porque el NAT de podman rootless la pierde. Se extrae aquí y se usa
# como device_ip; la marca se elimina para no ensuciar el panel.
SRCIP_MARK_RE = re.compile(r"^\s*__SRCIP__=([0-9A-Fa-f:.]+)\s?")

def es_linea_debug(log_data):
    tag = str(log_data.get('tag', '')).lower()
    if not DEBUG_TAG_RE.search(tag):
        return False
    # RouterOS manda severity=notice en casi todo: el nivel real está en el tag.
    severity = effective_severity(tag, log_data.get('severity'))
    return severity not in SEVERIDADES_RELEVANTES

def es_evento_relevante(log_data):
    tag = str(log_data.get('tag', '')).lower()
    severity = effective_severity(tag, log_data.get('severity'))
    message = str(log_data.get('message', '')).lower()
    program = str(log_data.get('program', '')).lower()
    
    if severity in SEVERIDADES_RELEVANTES:
        return True
    if any(kw in message for kw in KEYWORDS_RELEVANTES):
        return True
    if any(kw in tag for kw in KEYWORDS_RELEVANTES):
        return True
    if 'denied' in message or 'denied' in tag:
        return True
    if log_data.get('device_type') == 'mikrotik' and ('system' in tag or 'account' in tag):
        if any(kw in message for kw in ['login', 'logout', 'changed', 'added', 'removed']):
            return True
    return False

# ==================== PROCESAMIENTO DE LÍNEA ====================
def procesar_log(linea):
    """Parsea y enriquece una línea. Devuelve un evento listo para Redis o None.

    Descarta el ruido de debug y los eventos no relevantes antes de tocar Redis.
    """
    linea = linea.strip()
    if not linea:
        return None
    try:
        log_data = json.loads(linea)
    except json.JSONDecodeError:
        logger.debug(f"Línea no es JSON válido: {linea[:100]}")
        return None

    # El relay añade "__SRCIP__=<ip real>" al inicio del mensaje. Se restaura
    # como IP de origen antes de enriquecer y se quita del texto mostrado.
    message = str(log_data.get("message") or "")
    srcip_match = SRCIP_MARK_RE.match(message)
    if srcip_match:
        src_ip = srcip_match.group(1)
        log_data["srcip"] = src_ip
        log_data["fromip"] = src_ip
        log_data["fromhost_ip"] = src_ip
        log_data["message"] = SRCIP_MARK_RE.sub("", message, count=1)

    # rsyslog puede conservar los dos puntos finales en syslogtag
    # ("script,error:"). Se normaliza para que panel, filtros y deduplicación
    # vean siempre el mismo tag.
    for campo in ("tag", "program"):
        valor = log_data.get(campo)
        if isinstance(valor, str) and valor.endswith(":"):
            log_data[campo] = valor.rstrip(":")

    # El archivo declara "+00:00" pero escribe hora local (ver
    # _timestamp_a_epoch). Se guarda la hora local sin offset para que el
    # navegador del operador la muestre igual que el reloj del servidor.
    ts_evento = _timestamp_a_epoch(log_data)
    if ts_evento is not None:
        log_data["timestamp"] = datetime.fromtimestamp(ts_evento).isoformat()

    # 95%+ del syslog es "pppoe,ppp,debug,packet": no aporta a la detección
    if es_linea_debug(log_data):
        return None

    # Identidad estable del evento: permite deduplicar entre el tail en vivo y
    # el backfill, que escriben processed_at distinto para la misma línea.
    estable = {
        clave: log_data.get(clave)
        for clave in ("timestamp", "fromip", "host", "facility",
                      "severity", "tag", "program", "message")
    }
    ref = hashlib.sha1(
        json.dumps(estable, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:32]

    fromip = log_data.get('fromip') or log_data.get('host') or ''
    device_info = DEVICE_MAP.get(fromip, {})
    enriched = dict(log_data)
    enriched['device_ip'] = fromip
    enriched['device_name'] = device_info.get('device_name') or fromip
    enriched['device_type'] = device_info.get('device_type') or 'unknown'
    enriched['node_id'] = device_info.get('node_id') or fromip
    enriched['site'] = device_info.get('site') or ''
    enriched['role'] = device_info.get('role') or ''
    enriched['modelo'] = device_info.get('modelo') or ''
    enriched['processed_at'] = datetime.now().isoformat()
    enriched['severity_effective'] = effective_severity(
        enriched.get('tag'), enriched.get('severity')
    )
    enriched['ref'] = ref

    # Solo se guardan eventos relevantes (antes se guardaba todo el flujo)
    if not es_evento_relevante(enriched):
        return None

    return {
        "json": json.dumps(enriched, ensure_ascii=False),
        "ts": time.time(),
        "ip": fromip,
        "ref": ref,
    }


def _ruta_archivo_eventos():
    """Rota el archivo de eventos al cambiar de mes (retención en Task 10)."""
    global _ARCHIVO_MES
    mes = time.strftime("%Y-%m", time.gmtime())
    if _ARCHIVO_MES and _ARCHIVO_MES != mes and EVENTOS_FILE.exists():
        destino = EVENTOS_DIR / f"incidents_events_{_ARCHIVO_MES}.jsonl"
        try:
            EVENTOS_FILE.rename(destino)
        except OSError as e:
            logger.warning(f"No se pudo rotar archivo de eventos: {e}")
    _ARCHIVO_MES = mes
    return EVENTOS_FILE


def _archivar_eventos(lote):
    """Escribe cada evento normalizado como una línea JSON (copia duradera)."""
    try:
        EVENTOS_DIR.mkdir(parents=True, exist_ok=True)
        ruta = _ruta_archivo_eventos()
        with ruta.open("a", encoding="utf-8") as f:
            for ev in lote:
                f.write(json.dumps({
                    "ts": ev["ts"],
                    "ref": hashlib.sha1(str(ev["json"]).encode("utf-8")).hexdigest()[:16],
                    "raw": ev["json"],
                }, ensure_ascii=False) + "\n")
    except Exception as e:
        logger.error(f"Error archivando eventos de incidencias: {e}")


def _get_pipeline(redis_client):
    """Pipeline sobre el MISMO Redis que el store de la API."""
    global _PIPELINE, _PIPELINE_CLIENT_ID
    if _PIPELINE is None or _PIPELINE_CLIENT_ID != id(redis_client):
        from src.incidents.pipeline import IncidentPipeline
        from src.incidents.store import IncidentStore
        _PIPELINE = IncidentPipeline(IncidentStore(redis_client))
        _PIPELINE_CLIENT_ID = id(redis_client)
    return _PIPELINE


def _evento_para_pipeline(ev):
    """Traduce un evento de syslog al normalizador del pipeline."""
    from src.incidents.pipeline import normalize_event
    try:
        raw = json.loads(ev["json"])
    except (TypeError, ValueError):
        raw = {}
    return normalize_event({
        "tipo": raw.get("tag") or raw.get("program") or "syslog",
        "fuente": "syslog",
        "equipo": raw.get("device_name") or ev.get("ip") or "",
        "ts": ev["ts"],
        "puerto": raw.get("puerto") or raw.get("port") or "",
        "serial_onu": raw.get("serial_onu") or "",
        "documento": raw.get("documento") or "",
        "ip": ev.get("ip") or "",
        "ref_id": hashlib.sha1(str(ev["json"]).encode("utf-8")).hexdigest()[:16],
    })


def flush_lote(redis_client, lote, solo_redis=False):
    """Escribe un lote de eventos en un único pipeline de Redis.

    ``solo_redis`` se usa en el backfill de arranque: recupera el histórico
    reciente para el panel sin re-archivar eventos ya vistos ni inundar la
    cola del LLM / el pipeline de incidencias con datos viejos.
    """
    if not lote:
        return

    # Deduplicación entre el tail en vivo y el backfill: ambos escriben el
    # mismo evento con processed_at distinto, así que ZADD no basta. El índice
    # syslog:seen guarda una identidad estable por 7 días. Los lotes sin ref
    # (pruebas o llamadas legadas) se procesan como antes.
    if all(ev.get("ref") for ev in lote):
        pipe = redis_client.pipeline(transaction=False)
        for ev in lote:
            pipe.zscore("syslog:seen", ev["ref"])
        ya_vistos = pipe.execute()
        vistos_lote = set()
        nuevos = []
        for ev, score in zip(lote, ya_vistos):
            if score is not None or ev["ref"] in vistos_lote:
                continue
            vistos_lote.add(ev["ref"])
            nuevos.append(ev)
        lote = nuevos
        if not lote:
            return
        pipe = redis_client.pipeline(transaction=False)
        pipe.zadd("syslog:seen", {ev["ref"]: ev["ts"] for ev in lote}, nx=True)
        pipe.zremrangebyscore("syslog:seen", 0, time.time() - 7 * 24 * 3600)
        pipe.expire("syslog:seen", 7 * 24 * 3600)
        pipe.execute()

    try:
        pipe = redis_client.pipeline(transaction=False)
        pipe.zadd('syslog:recent', {ev["json"]: ev["ts"] for ev in lote})
        pipe.zremrangebyrank('syslog:recent', 0, -(ZSET_MAX + 1))  # últimos ZSET_MAX
        pipe.expire('syslog:recent', 60*60*24*7)  # 7 días

        por_dispositivo = {}
        for ev in lote:
            if ev["ip"]:
                key = f'syslog:device:{ev["ip"]}:recent'
                por_dispositivo.setdefault(key, []).append(ev["json"])
        for key, items in por_dispositivo.items():
            pipe.lpush(key, *items[:DEVICE_RECENT_MAX])
            pipe.ltrim(key, 0, DEVICE_RECENT_MAX - 1)  # últimos 1000 por dispositivo
            pipe.expire(key, 60*60*24*30)  # 30 días

        # Solo encolar para el LLM si está habilitado: si está apagado no hay
        # consumidor y la cola crecía sin límite. El backfill nunca encola.
        if not solo_redis and llm_habilitado():
            pipe.lpush(REDIS_QUEUE, *(ev["json"] for ev in lote))

        pipe.execute()
    except Exception as e:
        logger.error(f"Error guardando lote en Redis: {e}")

    if solo_redis:
        return

    # Archivo duradero + pipeline de casos. Van en `try` separado: un fallo al
    # correlacionar no debe tirar los eventos ya escritos en Redis.
    try:
        _archivar_eventos(lote)
        resumen = _get_pipeline(redis_client).procesar(
            [_evento_para_pipeline(ev) for ev in lote]
        )
        if resumen.get("casos_creados") or resumen.get("casos_actualizados"):
            logger.info(
                f"Incidencias: {resumen['casos_creados']} casos nuevos, "
                f"{resumen['casos_actualizados']} actualizados"
            )
    except Exception as e:
        logger.error(f"Error alimentando pipeline de incidencias: {e}")


# ==================== BACKFILL AL ARRANCAR ====================
def _timestamp_a_epoch(raw):
    """Convierte el ``timestamp`` ISO del archivo a epoch real.

    El productor de ``all.jsonl`` escribe hora local con sufijo ``+00:00``;
    interpretarlo como UTC desplazaría los eventos 4 h y los sacaría de las
    ventanas cortas del API. ``SYSLOG_BACKFILL_TS_MODE=utc`` desactiva esta
    corrección para archivos con offset real.
    """
    valor = raw.get("timestamp") or raw.get("processed_at")
    if not valor:
        return None
    try:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if BACKFILL_TS_MODE == "local" and dt.utcoffset() == timedelta(0):
        return dt.replace(tzinfo=None).timestamp()
    return dt.timestamp()


def backfill_desde_archivo(redis_client, backfill_minutes, log_file=LOG_FILE):
    """Carga en Redis los eventos de los últimos ``backfill_minutes`` minutos.

    El tail salta al EOF, así que sin este paso un reinicio dejaba fuera del
    API los fallos recientes. Se lee como máximo ``BACKFILL_MAX_BYTES`` desde
    el final del archivo (que no está garantizado en orden cronológico) y se
    filtra por el ``timestamp`` real de cada evento. Solo escribe en Redis:
    no re-archiva ni alimenta el pipeline de incidencias ni la cola del LLM.
    """
    if backfill_minutes <= 0 or not os.path.exists(log_file):
        return 0

    cutoff = time.time() - backfill_minutes * 60
    tamano = os.path.getsize(log_file)
    inicio = max(0, tamano - BACKFILL_MAX_BYTES) if BACKFILL_MAX_BYTES > 0 else 0

    insertados = 0
    lote = []
    with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
        if inicio:
            f.seek(inicio)
            f.readline()  # descarta la primera línea (posible corte a medias)
        for linea in f:
            try:
                raw = json.loads(linea)
            except (TypeError, ValueError):
                continue

            ts = _timestamp_a_epoch(raw)
            if ts is None or ts < cutoff:
                continue

            ev = procesar_log(linea)
            if ev is None:
                continue

            # ``procesar_log`` sella processed_at=ahora y ts=ahora. Para que el
            # ZSET quede ordenado y el backfill sea idempotente se conserva el
            # instante real del evento, en hora local como el tail en vivo.
            enriched = json.loads(ev["json"])
            momento = datetime.fromtimestamp(ts).isoformat()
            enriched["processed_at"] = momento
            enriched["timestamp"] = momento
            ev["json"] = json.dumps(enriched, ensure_ascii=False)
            ev["ts"] = ts

            lote.append(ev)
            if len(lote) >= BATCH_MAX:
                flush_lote(redis_client, lote, solo_redis=True)
                insertados += len(lote)
                lote = []

    flush_lote(redis_client, lote, solo_redis=True)
    insertados += len(lote)
    logger.info(
        f"📚 Backfill: {insertados} eventos recientes cargados "
        f"(ventana {backfill_minutes} min)"
    )
    return insertados


# ==================== TAIL CON DETECCIÓN DE ROTACIÓN ====================
def tail_log(redis_client):
    logger.info(f"🚀 Iniciando monitoreo de: {LOG_FILE}")
    if not os.path.exists(LOG_FILE):
        logger.warning(f"Archivo {LOG_FILE} no existe aún. Esperando...")
        while not os.path.exists(LOG_FILE):
            time.sleep(2)
    
    f = open(LOG_FILE, 'r', encoding='utf-8', errors='ignore')
    # Ir al final
    f.seek(0, 2)
    inode = os.fstat(f.fileno()).st_ino
    logger.info(f"📄 Archivo abierto (inode: {inode})")

    lote = []
    while True:
        try:
            linea = f.readline()
            if not linea:
                # Vaciar lo acumulado y, ya en reposo, recargar el mapa de nodos
                flush_lote(redis_client, lote)
                lote = []
                maybe_reload_device_map()
                # Verificar rotación
                try:
                    new_inode = os.stat(LOG_FILE).st_ino
                    if new_inode != inode:
                        logger.info("🔄 Rotación de log detectada, reabriendo archivo")
                        f.close()
                        f = open(LOG_FILE, 'r', encoding='utf-8', errors='ignore')
                        inode = new_inode
                        logger.info(f"📄 Archivo reabierto (inode: {inode})")
                except FileNotFoundError:
                    logger.warning("Archivo no encontrado, esperando...")
                    time.sleep(2)
                    continue
                time.sleep(TAIL_SLEEP)
                continue
            ev = procesar_log(linea)
            if ev is not None:
                lote.append(ev)
                if len(lote) >= BATCH_MAX:
                    flush_lote(redis_client, lote)
                    lote = []
        except Exception as e:
            lote = []
            logger.error(f"Error en tail_log: {e}")
            time.sleep(5)

# ==================== BUCLE PRINCIPAL CON RECONECCIÓN ====================
def main():
    logger.info("🔧 Iniciando Log Monitor para Agente-Monitor")
    load_device_map()
    while True:
        try:
            redis_client = get_redis_client()
            if not BACKFILL_DONE["done"]:
                try:
                    backfill_desde_archivo(redis_client, BACKFILL_MINUTES)
                except Exception as e:
                    logger.error(f"Backfill falló: {e}")
                BACKFILL_DONE["done"] = True
            tail_log(redis_client)
        except KeyboardInterrupt:
            logger.info("⛔ Monitor detenido por usuario")
            break
        except Exception as e:
            logger.error(f"Error fatal: {e}. Reintentando en 10s...")
            time.sleep(10)

if __name__ == '__main__':
    main()
