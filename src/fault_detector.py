# src/fault_detector.py
"""
FaultDetector: detección de fallas agregadas por NAP / OLT (broadcast).

Línea base: estado de cada cliente enriquecido proviene de `clientes_enriquecidos`
(enriquecido previamente desde `onu_location`, que ya incluye `estado_onu`,
donde 3 = Online). Cuando un NAP (o una OLT entera) supera el umbral de clientes
con estado != 3, se dispara UNA alerta agregada en lugar de alertas individuales.

Si `refresh_after_grouping` está activo, tras agrupar se hace un *pull* puntual
de `estado_onu` por SNMP sobre las OLTs de los grupos candidatos (patrón del
antiguo verifier.py) para confirmar antes de alertar. Si el pull falla, se
mantiene la línea base.

Recuperaciones: cuando un grupo vuelve a estar bajo el umbral se envía una
alerta de recuperación con la duración de la caída (LastStateStore dedicado).
"""
import logging
import os
import shutil
import subprocess
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field

from .alert_state import LastStateStore
from .snmp_target import snmp_agent
from .config_ia import FaultDetectionConfig

logger = logging.getLogger(__name__)

# OID estado ONU (3 = Online) - igual que OltCollector
OID_ONU_STATUS = "1.3.6.1.4.1.37950.1.1.6.1.1.1.1.5"

# Campos de clientes_enriquecidos que consume el detector. Un `last()` plano
# devuelve UNA fila (1 campo aleatorio) por serie porque los campos son
# registros separados en Flux; se consulta `last()` por campo y las filas se
# fusionan por tags/serial en _clients_from_rows.
# pon_port es FIELD (no tag) en clientes_enriquecidos; sin él no se puede
# agrupar por PON ni ubicar el puerto afectado.
_CLIENT_FIELDS = ("estado_onu", "nombre", "onu_index", "pon_port", "direccion")


def _norm_state(estado) -> Optional[int]:
    """Normaliza un estado a int, o None si es desconocido (-1 / vacío)."""
    if estado is None:
        return None
    try:
        v = int(estado)
    except (ValueError, TypeError):
        return None
    if v in (-1, 0):
        return None
    return v


# ---------------------------------------------------------------------------
# Lógica pura de agrupación (sin I/O, testeable)
# ---------------------------------------------------------------------------

@dataclass
class NAPGroup:
    key: str
    olt: str
    label: str
    clients: List[dict] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.clients)

    @property
    def down(self) -> int:
        return sum(1 for c in self.clients if c.get("_down"))

    @property
    def unknown(self) -> int:
        return sum(1 for c in self.clients if c.get("_unknown"))

    def names(self, limit: int = 10) -> List[str]:
        known = [c.get("nombre") or c.get("documento") or "" for c in self.clients
                 if c.get("_down") and (c.get("nombre") or c.get("documento"))]
        return [n for n in known if n][:limit]


@dataclass
class OLTGroup:
    olt: str
    clients: List[dict] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.clients)

    @property
    def down(self) -> int:
        return sum(1 for c in self.clients if c.get("_down"))

    @property
    def unknown(self) -> int:
        return sum(1 for c in self.clients if c.get("_unknown"))


def _is_broadcast(olt_group: OLTGroup, config: FaultDetectionConfig) -> bool:
    known = max(olt_group.total - olt_group.unknown, 0)
    if known == 0 or olt_group.down < config.threshold_clients_los:
        return False
    return (olt_group.down / known) >= config.broadcast_down_ratio


def analyze_network(clients: List[dict],
                    config: FaultDetectionConfig) -> (Dict[str, NAPGroup], Dict[str, OLTGroup]):
    """Agrupa clientes por NAP (caja) y por OLT. Marca _down/_unknown por cliente."""
    nap_groups: Dict[str, NAPGroup] = {}
    olt_groups: Dict[str, OLTGroup] = {}

    for c in clients:
        estado = _norm_state(c.get("estado_onu"))
        c["_down"] = estado in (config.status_down_values or [])
        c["_unknown"] = estado is None

        olt = (c.get("olt") or c.get("nodo") or "").strip()
        if not olt:
            continue

        nap = (c.get("nap") or "").strip()
        pon = (c.get("pon_port") or "").strip()
        label = nap if nap else f"PON {pon}".strip()
        group_key = f"{olt}::{label}"

        ng = nap_groups.setdefault(group_key, NAPGroup(key=group_key, olt=olt, label=label))
        ng.clients.append(c)

        og = olt_groups.setdefault(olt, OLTGroup(olt=olt))
        og.clients.append(c)

    return nap_groups, olt_groups


def candidate_groups(nap_groups: Dict[str, NAPGroup],
                     olt_groups: Dict[str, OLTGroup],
                     config: FaultDetectionConfig) -> (List[NAPGroup], Set[str]):
    """Grupos NAP que superan el umbral, excluyendo los de OLTs en broadcast.

    Devuelve (candidatos NAP, OLTs en broadcast). Los candidatos de NAPs en una
    OLT en broadcast se suprimen (la alerta es una sola, agregada a nivel OLT).
    """
    broadcast: Set[str] = {
        olt for olt, og in olt_groups.items() if _is_broadcast(og, config)
    }
    candidates = [
        g for g in nap_groups.values()
        if g.olt not in broadcast and g.down >= config.threshold_clients_los
    ]
    candidates.sort(key=lambda g: g.down, reverse=True)
    return candidates, broadcast


# ---------------------------------------------------------------------------
# Pull puntual de estado ONU por SNMP (confirmación tras agrupar)
# ---------------------------------------------------------------------------

class OltStatusRefresher:
    """snmpbulkwalk de estado ONU (OID) sobre una OLT -> {idx_dot: int}."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def fetch(self, ip: str, community: str, snmp_port: int = 161) -> Dict[str, int]:
        if not shutil.which("snmpbulkwalk"):
            return {}
        tmp = None
        try:
            tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".snmp", delete=False)
            tmp.close()
            proc = subprocess.run(
                ["snmpbulkwalk", "-v2c", "-c", community,
                 "-Cr100", "-t", "10", "-r", "0", "-On",
                 snmp_agent(ip, snmp_port), OID_ONU_STATUS],
                stdout=open(tmp.name, "w"),
                stderr=subprocess.DEVNULL,
                timeout=self.timeout,
            )
            result: Dict[str, int] = {}
            with open(tmp.name, "r") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or "=" not in line:
                        continue
                    oid_part, _, val_part = line.partition("=")
                    oid_str = oid_part.strip().lstrip(".")
                    if not oid_str.startswith(OID_ONU_STATUS):
                        continue
                    suffix = oid_str[len(OID_ONU_STATUS) + 1:]
                    value = val_part.split(":", 1)[-1].strip().strip('"')
                    try:
                        result[suffix] = int(value)
                    except (ValueError, TypeError):
                        continue
            return result
        except Exception as e:
            logger.debug(f"SNMP status refresh failed for {ip}: {e}")
            return {}
        finally:
            if tmp:
                try:
                    os.unlink(tmp.name)
                except OSError:
                    pass

    @staticmethod
    def onu_suffix(onu_index: str) -> str:
        """'3_01' -> '3.01' (formato idx_dot del walk de estado ONU)."""
        parts = onu_index.split("_")
        if len(parts) == 2:
            return f"{parts[0].strip()}.{parts[1].strip()}"
        return onu_index.strip()


# ---------------------------------------------------------------------------
# Detector (orquestador)
# ---------------------------------------------------------------------------

@dataclass
class FaultStats:
    clients: int = 0
    nap_candidates: int = 0
    broadcast_olts: int = 0
    alerts_down: int = 0
    alerts_recovered: int = 0
    refresh_confirms: int = 0
    refresh_fail: int = 0


class FaultDetector:
    def __init__(self, influx, notifier, config: FaultDetectionConfig,
                 olt_lookup: Dict[str, tuple] = None,
                 refresher: Optional[OltStatusRefresher] = None,
                 group_analyzer: Optional[Callable] = None):
        """olt_lookup: {olt_name: (ip, community[, snmp_port])}. El detector es síncrono.
        group_analyzer: callable(serials) -> resultado de group_analysis
        (afectados con dirección) para enriquecer la alerta agregada."""
        self.influx = influx
        self.notifier = notifier
        self.config = config
        self.olt_lookup = olt_lookup or {}
        self.refresher = refresher or OltStatusRefresher(config.refresh_timeout_seconds)
        self.group_analyzer = group_analyzer
        self._state = LastStateStore(config.state_file)
        self.state = self._state
        self._notify = notifier is not None
        self._refresh_rotation = 0

    # ----- lectura de clientes enriquecidos -----
    def _load_clients(self) -> List[dict]:
        results = []
        for field in _CLIENT_FIELDS:
            flux = (
                f'from(bucket: "{self.influx.bucket}")\n'
                f'  |> range(start: -{self.config.onu_lookback_minutes}m)\n'
                f'  |> filter(fn: (r) => r["_measurement"] == "clientes_enriquecidos")\n'
                f'  |> filter(fn: (r) => r["_field"] == "{field}")\n'
                f'  |> last()\n'
                f'  |> yield(name: "fault")'
            )
            results.extend(self.influx.query(flux) or [])
        return _clients_from_rows(results)

    def _load_down_pon_ports(self) -> Set[Tuple[str, str]]:
        """Puertos PON DOWN confirmados (estuvieron UP en 7d) -> set((olt, pon_port))."""
        flux_last = f"""
from(bucket: "{self.influx.bucket}")
  |> range(start: -24h)
  |> filter(fn: (r) => r["_measurement"] == "interface_traffic")
  |> filter(fn: (r) => r["_field"] == "ifOperStatus")
  |> filter(fn: (r) => r["interface_type"] == "PON")
  |> group(columns: ["device_name", "interface_name"])
  |> last()
  |> filter(fn: (r) => r["_value"] != 1)
  |> keep(columns: ["device_name", "interface_name", "_value"])
"""
        flux_up = f"""
from(bucket: "{self.influx.bucket}")
  |> range(start: -7d)
  |> filter(fn: (r) => r["_measurement"] == "interface_traffic")
  |> filter(fn: (r) => r["_field"] == "ifOperStatus")
  |> filter(fn: (r) => r["interface_type"] == "PON")
  |> filter(fn: (r) => r["_value"] == 1)
  |> keep(columns: ["device_name", "interface_name"])
  |> distinct(column: "interface_name")
"""
        try:
            rows = self.influx.query(flux_last) or []
            up_rows = self.influx.query(flux_up) or []
        except Exception as e:
            logger.warning(f"Down PON port query failed: {e}")
            return set()
        up_keys = {(str(r.get('device_name') or ''), str(r.get('interface_name') or '')) for r in up_rows}
        out = set()
        for r in rows:
            dev = str(r.get('device_name') or '')
            iface = str(r.get('interface_name') or '')
            if (dev, iface) in up_keys:
                out.add((dev, iface))
        return out

    def _apply_port_down_override(self, clients: List[dict]) -> int:
        """Si el puerto PON está DOWN (SNMP interface_traffic), marca clientes como down.
        Esto cubre cortes de fibra aunque el estado ONU en enriquecidos esté stale."""
        down_ports = self._load_down_pon_ports()
        if not down_ports:
            return 0
        n = 0
        for c in clients:
            olt = str(c.get('olt') or c.get('nodo') or '').strip()
            pon = str(c.get('pon_port') or '').strip()
            if (olt, pon) in down_ports:
                # marcar como down para deteccion por zona (no muta fuente original)
                if not c.get('_port_down_override'):
                    c['_port_down_override'] = True
                # fuerza estado down si no estaba ya down
                try:
                    est = int(c.get('estado_onu'))
                except Exception:
                    est = None
                down_vals = list(self.config.status_down_values or [1,4,6])
                if est not in down_vals:
                    c['estado_onu'] = down_vals[0] if down_vals else 1  # marcar down por puerto
                    n += 1
        if n:
            logger.warning(f"Port-down override: {n} clientes marcados down por PON caído ({len(down_ports)} puertos)")
        return n

    # ----- ejecución -----
    def run(self) -> FaultStats:
        stats = FaultStats()
        if not self.config.enabled:
            return stats
        if not self.influx._query_api and not self.influx.connect():
            logger.error("InfluxDB no disponible; detección de fallas omitida")
            return stats

        clients = self._load_clients()
        stats.clients = len(clients)
        if not clients:
            logger.info("Sin clientes enriquecidos; no se evalúan fallas")
            # Aun sin clientes enriquecidos, sí evaluar puertos PON/GE down.
            try:
                d, r = self._run_interface_down_detection()
                stats.alerts_down += d
                stats.alerts_recovered += r
            except Exception as e:
                logger.warning(f"Interface-down detection failed (no clients path): {e}")
            return stats

        # Si el puerto PON está DOWN en SNMP, forzar clientes de ese puerto a down
        # (cubre corte de fibra cuando clientes_enriquecidos quedó stale).
        try:
            self._apply_port_down_override(clients)
        except Exception as e:
            logger.warning(f"Port-down override failed: {e}")

        nap_groups, olt_groups = analyze_network(clients, self.config)
        candidates, broadcast = candidate_groups(nap_groups, olt_groups, self.config)
        stats.nap_candidates = len(candidates)
        stats.broadcast_olts = len(broadcast)

        # Refresh puntual tras agrupar (solo sobre OLTs de candidatos/broadcast)
        if self.config.refresh_after_grouping and (candidates or broadcast):
            refreshed = self._refresh_groups(candidates, broadcast)
            if refreshed:
                stats.refresh_confirms += 1
                nap_groups, olt_groups = analyze_network(clients, self.config)
                candidates, broadcast = candidate_groups(nap_groups, olt_groups, self.config)
                stats.nap_candidates = len(candidates)
                stats.broadcast_olts = len(broadcast)
            else:
                stats.refresh_fail += 1

        # Estado en el ciclo actual por clave de alerta
        down_keys: Dict[str, dict] = {}
        for g in candidates:
            down_keys[f"fault:nap:{g.olt}:{g.label}"] = {
                "olt": g.olt, "label": g.label, "down": g.down, "total": g.total,
                "names": g.names(), "scope": "nap",
                "serials": [c.get("serial_onu") for c in g.clients
                            if c.get("serial_onu")],
            }
        for olt in broadcast:
            og = olt_groups[olt]
            down_keys[f"fault:olt:{olt}"] = {
                "olt": olt, "label": olt, "down": og.down, "total": og.total,
                "names": _olt_names(og, 8), "scope": "olt",
                "serials": [c.get("serial_onu") for c in og.clients
                            if c.get("serial_onu")],
                "clients": og.clients,
            }

        stats.alerts_down = self._emit_down(down_keys)
        stats.alerts_recovered = self._emit_recoveries(down_keys)
        # Alerta infraestructural independiente de clientes_enriquecidos: puertos PON/GE DOWN.
        try:
            d, r = self._run_interface_down_detection()
            stats.alerts_down += d
            stats.alerts_recovered += r
        except Exception as e:
            logger.warning(f"Interface-down detection failed: {e}")
        return stats


    def _load_interface_down(self) -> List[dict]:
        """Lee el último ifOperStatus por interfaz PON/GE (últimas 24h).
        Solo reporta interfaces que estuvieron UP en la ventana y ahora están DOWN.
        """
        flux_last = f"""
from(bucket: "{self.influx.bucket}")
  |> range(start: -24h)
  |> filter(fn: (r) => r["_measurement"] == "interface_traffic")
  |> filter(fn: (r) => r["_field"] == "ifOperStatus")
  |> filter(fn: (r) => r["interface_type"] == "PON" or r["interface_type"] == "GE")
  |> group(columns: ["device_name", "interface_name", "interface_type"])
  |> last()
  |> filter(fn: (r) => r["_value"] != 1)
  |> keep(columns: ["_time", "_value", "device_name", "device_ip", "interface_name", "interface_type", "interface_index"])
"""
        flux_up = f"""
from(bucket: "{self.influx.bucket}")
  |> range(start: -7d)
  |> filter(fn: (r) => r["_measurement"] == "interface_traffic")
  |> filter(fn: (r) => r["_field"] == "ifOperStatus")
  |> filter(fn: (r) => r["interface_type"] == "PON" or r["interface_type"] == "GE")
  |> filter(fn: (r) => r["_value"] == 1)
  |> keep(columns: ["device_name", "interface_name", "interface_type"])
  |> distinct(column: "interface_name")
"""
        try:
            rows = self.influx.query(flux_last) or []
            up_rows = self.influx.query(flux_up) or []
        except Exception as e:
            logger.warning(f"Interface-down query failed: {e}")
            return []
        up_keys = {(str(r.get('device_name') or ''), str(r.get('interface_name') or ''), str(r.get('interface_type') or '').upper()) for r in up_rows}
        out = []
        for r in rows:
            dev = str(r.get("device_name") or r.get("device_ip") or "").strip()
            iface = str(r.get("interface_name") or r.get("interface_index") or "").strip()
            itype = str(r.get("interface_type") or "").upper().strip()
            if not dev or not iface:
                continue
            if (dev, iface, itype) not in up_keys:
                continue
            out.append({
                "device_name": dev,
                "device_ip": str(r.get("device_ip") or ""),
                "interface_name": iface,
                "interface_type": itype,
                "status": r.get("value"),
                "time": r.get("time"),
            })
        return out

    def _down_since(self, key: str) -> Optional[float]:
        entry = self.state.get(key) or {}
        v = entry.get("down_since")
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    def _iface_recovery_info(self, key: str, down_since: Optional[float]) -> dict:
        # fault:iface:<device>:<interface>
        parts = key.split(":", 3)
        dev = parts[2] if len(parts) > 2 else "unknown"
        iface = parts[3] if len(parts) > 3 else "unknown"
        # best-effort: infer type from name
        itype = "GE" if "GE" in iface.upper() and "GPON" not in iface.upper() else "PON"
        kind = "UPLINK GE" if itype == "GE" else "PON"
        label = f"{dev} / {iface} ({kind})"
        started = ended = duration_human = "?"
        if down_since:
            started = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(down_since))
            ended_dt = time.time()
            ended = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ended_dt))
            dur = max(0, int(ended_dt - down_since))
            h, rem = divmod(dur, 3600)
            m, s = divmod(rem, 60)
            duration_human = f"{h}h {m}m" if h else (f"{m}m {s}s" if m else f"{s}s")
        return {
            "olt": dev, "label": label, "scope": "iface", "kind": kind,
            "down_since": down_since, "started_at": started, "ended_at": ended,
            "duration_human": duration_human, "pin": True,
        }

    def _run_interface_down_detection(self) -> Tuple[int, int]:
        """Detecta PON/GE DOWN por interface_traffic (SNMP) y alerta/recupera."""
        rows = self._load_interface_down()
        down_keys: Dict[str, dict] = {}
        for r in rows:
            dev = r["device_name"]; iface = r["interface_name"]; itype = r.get("interface_type", "")
            key = _iface_key(dev, iface)
            label = _iface_label(dev, iface, itype)
            kind = "UPLINK GE" if (itype == "GE") else "PON"
            down_keys[key] = {
                "scope": "iface",
                "label": label,
                "kind": kind,
                "olt": dev,
                "olts": [dev],
                "down": 1,
                "total": 1,
                "unknown": 0,
                "names": [f"{iface} DOWN (ifOperStatus={r.get('status')})"],
                "serials": [],
                "pin": True,
            }
        down_sent = self._emit_down(down_keys)
        # recuperaciones iface
        rec_sent = 0
        for key in list(list(self.state._data.keys())):
            if not key.startswith("fault:iface:"):
                continue
            if key in down_keys:
                continue
            prev = self.state.state(key)
            if not prev or prev.get("status") != "down":
                continue
            rec = self._iface_recovery_info(key, self._down_since(key))
            if self.notifier.send_area_alert(
                kind=rec.get("kind", "PON"),
                name=rec.get("label", key),
                olt_names=[rec.get("olt", "")] if rec.get("olt") else [],
                affected=[],
                total=0,
                down=0,
                recovery=rec,
                pin=bool(rec.get("pin")),
            ):
                self.state.record(key, {"status": "up"})
                rec_sent += 1
        if down_keys:
            logger.warning(f"Interface DOWN detectadas: {len(down_keys)} ({', '.join(list(down_keys.keys())[:6])}{'...' if len(down_keys)>6 else ''})")
        return down_sent, rec_sent

    def run_interface_only(self) -> Tuple[int, int]:
        """Chequeo rápido de PON/GE DOWN (para schedule frecuente)."""
        if not self.influx:
            return (0, 0)
        try:
            if not self.influx._query_api:
                self.influx.connect()
        except Exception:
            try:
                self.influx.connect()
            except Exception:
                return (0, 0)
        try:
            return self._run_interface_down_detection()
        except Exception as e:
            logger.warning(f"Interface-only detection failed: {e}")
            return (0, 0)

    def _emit_interface_recoveries(self, down_keys: Dict[str, dict]) -> int:
        # handled by unified _emit_recoveries (now includes fault:iface)
        return 0

    def _refresh_groups(self, candidates: List[NAPGroup],
                        broadcast: Set[str]) -> bool:
        """Pull SNMP de estado ONU sobre OLTs candidatas y re-marca clientes.

        Devuelve True si al menos una OLT respondió.
        """
        olt_to_refresh = sorted({g.olt for g in candidates}.union(broadcast))

        # Techo por corrida con rotación: cada OLT refrescada cuesta 30-90 s
        # de SNMP secuencial; sin techo, 8 OLTs candidatas = ~10 min que
        # desbordan la ventana del job. Rotando el inicio, todas las OLTs se
        # cubren en ceil(N/max) corridas consecutivas.
        cap = max(1, int(getattr(self.config, "max_olts_refresh", 3) or 3))
        if len(olt_to_refresh) > cap:
            start = self._refresh_rotation % len(olt_to_refresh)
            olt_to_refresh = (olt_to_refresh[start:] +
                              olt_to_refresh[:start])[:cap]
            self._refresh_rotation = (start + cap) % max(1, len(olt_to_refresh))

        status_map: Dict[str, Dict[str, int]] = {}
        for olt in olt_to_refresh:
            lookup = self.olt_lookup.get(olt)
            if not lookup:
                logger.warning(f"Refresh SNMP: sin IP/community para OLT {olt}")
                continue
            ip, community = lookup[:2]
            snmp_port = lookup[2] if len(lookup) > 2 else 161
            status = self.refresher.fetch(ip, community, snmp_port)
            if status:
                status_map[olt] = status
                logger.info(f"Refresh SNMP {olt}: {len(status)} ONUs")
            else:
                logger.warning(f"Refresh SNMP {olt}: sin respuesta")

        if not status_map:
            return False

        def _reapply(client: dict):
            idx = self.refresher.onu_suffix((client.get("onu_index") or ""))
            if not idx:
                return
            st = status_map.get(client.get("olt") or client.get("nodo") or "")
            if not st or idx not in st:
                return
            estado = _norm_state(st[idx])
            client["estado_onu"] = estado
            client["_down"] = estado in (self.config.status_down_values or [])
            client["_unknown"] = estado is None

        for group in candidates:
            for client in group.clients:
                _reapply(client)

        return True

    # ----- alertas -----
    def _emit_down(self, down_keys: Dict[str, dict]) -> int:
        sent = 0
        for key, info in down_keys.items():
            if not self.state.should_send(key, {"status": "down"}):
                continue
            affected = []
            scope_detail = ""
            names = info.get("names") or []
            serials = info.get("serials")
            if self.group_analyzer and serials:
                try:
                    res = self.group_analyzer(list(serials)) or {}
                    if isinstance(res, dict):
                        # group_analysis devuelve {"afectados": [...], "scope": ...};
                        # pasar el dict entero rompía el detalle de afectados.
                        affected = res.get("afectados") or []
                        scope_detail = res.get("scope") or ""
                    else:
                        affected = res
                except Exception as e:
                    logger.warning(f"group_analyzer failed for {key}: {e}")
            if self.notifier.send_area_alert(
                kind=info.get("kind") or ("OLT" if info.get("scope") == "olt" else "NAP"),
                name=info["label"],
                olt_names=info.get("olts", [info.get("olt")] if info.get("olt") else []),
                affected=affected,
                names=names,
                scope_detail=scope_detail,
                total=info.get("total", 0),
                down=info.get("down", 0),
                pin=bool(info.get("pin")),
            ):
                self.state.record(key, {"status": "down"}, down_since=time.time())
                sent += 1
        return sent

    def _emit_recoveries(self, down_keys: Dict[str, dict]) -> int:
        sent = 0
        for key in list(list(self.state._data.keys())):
            # No tocar otras claves que vivan en el mismo state_file.
            # fault:iface:* lo maneja _run_interface_down_detection().
            if not (key.startswith("fault:nap:") or key.startswith("fault:olt:")):
                continue
            if key in down_keys:
                continue
            prev = self.state.state(key)
            if not prev or prev.get("status") != "down":
                continue
            rec = _recovery_info(key, self._down_since(key))
            if self.notifier.send_area_alert(
                kind="OLT" if rec["scope"] == "olt" else "NAP",
                name=rec["label"],
                olt_names=[rec["olt"]] if rec.get("olt") else [],
                affected=[],
                total=0,
                down=0,
                recovery=rec,
            ):
                self.state.record(key, {"status": "up"})
                sent += 1
        return sent


def _olt_names(og: OLTGroup, limit: int = 8) -> List[str]:
    names = []
    for c in og.clients:
        if c.get("_down"):
            n = c.get("nombre") or c.get("documento") or ""
            if n:
                names.append(n)
    return names[:limit]


def _recovery_info(key: str, down_since: Optional[float]) -> dict:
    """Parseo de claves de fault_state para generar información de recuperación.

    Formatos soportados:
    - fault:olt:<olt_name>      → scope="olt", label=<olt_name>
    - fault:nap:<olt>:<label>   → scope="nap", label=<label>
    """
    parts = key.split(":")

    # Validar formato básico: debe empezar con "fault"
    if len(parts) < 3 or parts[0] != "fault":
        return {"olt": "unknown", "label": "unknown", "scope": "unknown",
                "down": 0, "total": 0, "names": [], "down_since": down_since}

    # Detectar tipo de clave por el segundo componente
    if parts[1] == "olt":
        # Formato: fault:olt:<olt_name>
        olt_name = parts[2] if len(parts) > 2 else "unknown"
        return {"olt": olt_name, "label": olt_name, "scope": "olt",
                "down": 0, "total": 0, "names": [], "down_since": down_since}
    elif parts[1] == "nap" and len(parts) >= 4:
        # Formato: fault:nap:<olt_name>:<label>
        return {"olt": parts[2], "label": parts[3], "scope": "nap",
                "down": 0, "total": 0, "names": [], "down_since": down_since}
    else:
        # Formato desconocido o malformado
        return {"olt": parts[2] if len(parts) > 2 else "unknown",
                "label": "unknown", "scope": "unknown",
                "down": 0, "total": 0, "names": [], "down_since": down_since}


def _iface_key(device_name: str, interface_name: str) -> str:
    return f"fault:iface:{device_name}:{interface_name}"


def _iface_label(device_name: str, interface_name: str, interface_type: str) -> str:
    it = (interface_type or "").upper()
    if it == "GE":
        return f"{device_name} / {interface_name} (UPLINK GE)"
    return f"{device_name} / {interface_name} (PON)"


def _norm_pon_port(v: Any) -> str:
    s = str(v or "").strip()
    if not s:
        return ""
    # normalizar "1" -> "GPON0/1" solo si es numero puro
    if s.isdigit():
        return f"GPON0/{s}"
    return s


def _clients_from_rows(results: List[dict]) -> List[dict]:
    """Convierte filas de InfluxClient.query() en clientes fusionados por serial/documento/mac."""
    meta = {"measurement", "field", "value", "time", "result", "table"}
    rows: Dict[str, dict] = {}
    order: Dict[str, float] = {}
    for r in results:
        tags = {k: v for k, v in r.items() if k not in meta}
        # clave estable: serial_onu/serial > mac > documento (clientes_enriquecidos usa tags serial_onu/documento)
        serial = str(tags.get("serial_onu") or tags.get("serial") or "").strip()
        mac = str(tags.get("mac") or "").strip()
        doc = str(tags.get("documento") or "").strip()
        key = serial or mac or (f"doc:{doc}" if doc else "")
        if not key:
            continue
        ts = r.get("time")
        ts_key = 0.0
        if hasattr(ts, "timestamp"):
            ts_key = float(ts.timestamp())
        elif ts is not None:
            try:
                ts_key = float(ts)
            except (ValueError, TypeError):
                ts_key = 0.0
        if key in order and ts_key < order[key]:
            continue
        row = rows.setdefault(key, dict(tags))
        field = r.get("field", "")
        if field:
            row[field] = r.get("value")
        order[key] = ts_key

    out = []
    for row in rows.values():
        # normalizar campos clave (schema real: pon_port es FIELD; serial_onu tag)
        if not row.get("serial_onu") and row.get("serial"):
            row["serial_onu"] = row.get("serial")
        pon = _norm_pon_port(row.get("pon_port") or row.get("puerto_pon") or "")
        if not pon:
            # derivar desde onu_index "10_13" -> GPON0/10
            idx = str(row.get("onu_index") or "")
            if "_" in idx:
                pon = _norm_pon_port(idx.split("_", 1)[0])
        row["pon_port"] = pon
        # estado_onu puede venir como string/float
        if row.get("estado_onu") is not None and row.get("estado_onu") != "":
            try:
                row["estado_onu"] = int(float(row.get("estado_onu")))
            except Exception:
                pass
        out.append(row)
    return out