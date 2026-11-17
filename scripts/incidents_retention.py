#!/usr/bin/env python3
"""Retención declarada de incidencias (spec §6.4).

Política: casos abiertos o reconocidos viven siempre en Redis; los resueltos
se conservan 30 días en caliente y luego se archivan en JSONL con retención de
12 meses. Nada se borra por rotación implícita del ZSET: cada poda registra
cuántos elementos movió y en qué fecha de corte.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.incidents.store import INCIDENT_RESOLVED, IncidentStore  # noqa: E402

logger = logging.getLogger(__name__)

_RAIZ = Path(__file__).resolve().parents[1]
ARCHIVO_POR_DEFECTO = _RAIZ / "logs" / "incidents_archive.jsonl"

_DIA = 86400


def poda(store: IncidentStore, dias_calientes: int = 30,
         dias_archivo: int = 365, ahora: Optional[float] = None,
         archivo=None) -> dict:
    """Archivia resueltos viejos y purga el archivo; devuelve conteos.

    - `archivados`: resueltos cuyo `inicio` superó la ventana caliente,
      escritos en el JSONL y borrados de Redis (nunca abiertos/reconocidos).
    - `purgados_archivo`: entradas del JSONL anteriores a la retención del
      archivo (12 meses por defecto).
    - `revisados`: casos recorridos en esta pasada.
    """
    ahora = float(ahora if ahora is not None else time.time())
    corte_caliente = ahora - int(dias_calientes) * _DIA
    corte_archivo = ahora - int(dias_archivo) * _DIA
    ruta = Path(archivo) if archivo is not None else ARCHIVO_POR_DEFECTO

    casos = store.list_all(limit=100000)
    archivados = 0
    lineas_nuevas = []
    for caso in casos:
        if caso.estado != INCIDENT_RESOLVED or caso.reconocida:
            continue
        if (caso.inicio or 0.0) >= corte_caliente:
            continue
        registro = caso.to_dict()
        registro["_archivado"] = ahora
        registro["_motivo"] = "retencion_caliente"
        lineas_nuevas.append(json.dumps(registro, ensure_ascii=False, default=str))
        if store.delete(caso.id):
            archivados += 1

    if lineas_nuevas:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("a", encoding="utf-8") as fh:
            for linea in lineas_nuevas:
                fh.write(linea + "\n")

    purgados = 0
    if ruta.is_file():
        conservadas = []
        contenido = ruta.read_text(encoding="utf-8").splitlines()
        for linea in contenido:
            try:
                registro = json.loads(linea)
                inicio = float(registro.get("inicio") or 0.0)
            except (TypeError, ValueError):
                conservadas.append(linea)  # nunca descartar una línea ilegible
                continue
            if inicio < corte_archivo:
                purgados += 1
            else:
                conservadas.append(linea)
        if purgados:
            ruta.write_text("\n".join(conservadas) +
                            ("\n" if conservadas else ""), encoding="utf-8")

    return {
        "archivados": archivados,
        "purgados_archivo": purgados,
        "revisados": len(casos),
        "corte_caliente": corte_caliente,
        "corte_archivo": corte_archivo,
        "archivo": str(ruta),
    }


def _store_desde_entorno() -> IncidentStore:
    import redis
    url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    return IncidentStore(redis.Redis.from_url(url, socket_timeout=3,
                                             decode_responses=True))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dias-calientes", type=int, default=30)
    ap.add_argument("--dias-archivo", type=int, default=365)
    ap.add_argument("--archivo", default=str(ARCHIVO_POR_DEFECTO))
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    resultado = poda(_store_desde_entorno(),
                     dias_calientes=args.dias_calientes,
                     dias_archivo=args.dias_archivo,
                     archivo=args.archivo)
    logger.info("Poda de incidencias: %s", resultado)
    print(json.dumps(resultado, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
