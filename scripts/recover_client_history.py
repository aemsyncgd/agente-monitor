#!/usr/bin/env python3
"""Recupera el último dato conocido de una ONU desde el histórico de InfluxDB.

Durante semanas un ciclo OLT-only escribió expedientes vacíos en
`clientes_enriquecidos`, borrando la PII ya resuelta. Este script rellena esas
fichas con su identidad histórica sin borrar ningún dato: usa
`FichaService.historico_por_serial` (consulta sin ventana) y
`ClientStore.upsert` (fusión no destructiva e idempotente).

No consulta WISP: el objetivo es restaurar el último dato conocido, no
refrescar fuentes vivas. Tampoco crea expedientes nuevos: solo rellena fichas
que ya existen en el snapshot (spec §7.2).
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ficha_merge import merge_ficha  # noqa: E402
from src.ficha_service import FichaService  # noqa: E402
from src.redis_store import ClientStore, get_client_store  # noqa: E402

logger = logging.getLogger(__name__)


def _load_env(root=None) -> None:
    """Carga `.env.ia`/`.env` para usar la credencial vigente (Task 10).

    Sin esto, el script en vivo caía en el token del YAML y podía consultar con
    una credencial WISP/Influx desactualizada. Lo que ya esté en el entorno
    gana (`override=False`).
    """
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    base = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    for name in (".env.ia", ".env"):
        path = base / name
        if path.is_file():
            load_dotenv(path, override=False)


def _config_manager():
    """ConfigManager listo para usar, inicializado si hace falta."""
    import os

    from src.config_manager import get_config_manager, init_config_manager

    try:
        return get_config_manager()
    except RuntimeError:
        return init_config_manager(
            os.environ.get("CONFIG_PATH", "config/config_ia.yaml"),
            os.environ.get("NODES_PATH", "config/nodes.yaml"),
        )


def _influx_client():
    """InfluxClient conectado con la configuración del entorno."""
    import os

    from src.storage.influx_client import InfluxClient

    cm = _config_manager()
    influx = InfluxClient(
        url=os.environ.get("INFLUXDB_URL", cm.config.influxdb.url),
        token=os.environ.get("INFLUXDB_TOKEN", cm.config.influxdb.token),
        org=os.environ.get("INFLUXDB_ORG", cm.config.influxdb.org),
        bucket=os.environ.get("INFLUXDB_BUCKET", cm.config.influxdb.bucket),
    )
    influx.connect()
    return influx


def _ficha_anfitriona(store: ClientStore, serial: str, documento: str):
    """Devuelve (documento, ficha) de la ficha ya existente para ese serial."""
    docs = []
    if documento:
        docs.append(documento)
    docs.extend(store.by_serial(str(serial).strip().upper()))
    for doc in docs:
        ficha = store.get_ficha(doc)
        if ficha:
            return doc, ficha
    return documento, {}


def recover(serial: str, influx=None, store: ClientStore = None,
            dry_run: bool = False) -> Optional[dict]:
    """Rellena la ficha de `serial` con su identidad histórica.

    Devuelve la ficha resultante, o None si no hay histórico ni ficha
    anfitriona que recuperar. Con `dry_run=True` calcula el resultado pero no
    escribe en Redis.
    """
    if not serial:
        return None
    influx = influx if influx is not None else _influx_client()
    store = store if store is not None else get_client_store()

    historico = FichaService(influx, wisp=None, store=store).historico_por_serial(serial)
    campos = historico.get("campos") or {}
    if not campos:
        return None

    ts_por_campo = historico.get("ts_por_campo") or {}
    documento = str(campos.get("documento") or "").strip()
    doc_anfitrion, existente = _ficha_anfitriona(store, serial, documento)
    if not existente:
        logger.info("Sin ficha anfitriona para %s; no se crea un expediente nuevo", serial)
        return None

    fila = dict(campos)
    fila["_fuente"] = "historico"
    fila["_ts"] = max(ts_por_campo.values(), default=0.0)
    fila["_procedencia"] = {c: "historico" for c in campos}
    fila["_actualizado"] = dict(ts_por_campo)
    fusionada = merge_ficha(existente, [fila], ahora=time.time())
    fusionada["documento"] = doc_anfitrion

    if dry_run:
        return fusionada
    return store.upsert(fusionada)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--serial", help="Serial ONU único a recuperar")
    ap.add_argument("--serials", help="Archivo con un serial por línea")
    ap.add_argument("--dry-run", action="store_true",
                    help="Mostrar cuántas fichas se recuperarían sin escribir")
    ap.add_argument("--limit", type=int, default=200,
                    help="Máximo de seriales por lote (default: 200)")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    _load_env()
    influx = _influx_client()
    store = get_client_store()

    if args.serial:
        seriales = [args.serial]
    elif args.serials:
        seriales = [ln.strip() for ln in Path(args.serials).read_text().splitlines()
                    if ln.strip()]
    else:
        # Por defecto, las fichas del snapshot que aún no tienen identidad.
        seriales = []
        for doc in store.search("", limit=max(args.limit, 1)):
            ficha = store.get_ficha(doc) or {}
            if not ficha.get("nombre"):
                serial = str(ficha.get("serial_onu") or "").strip()
                if serial:
                    seriales.append(serial)

    recuperadas = 0
    for serial in seriales[:max(args.limit, 1)]:
        try:
            resultado = recover(serial, influx=influx, store=store,
                                dry_run=args.dry_run)
        except Exception as e:
            logger.warning("No se pudo recuperar %s: %s", serial, e)
            continue
        if resultado:
            recuperadas += 1

    accion = "serían recuperadas" if args.dry_run else "recuperadas"
    print(f"{recuperadas} fichas {accion} de {len(seriales[:max(args.limit, 1)])} seriales")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
