"""Lector canónico de la ficha de cliente.

Resuelve una identidad desde todas las fuentes disponibles y devuelve una
ficha fusionada, con la procedencia y la fecha de cada campo. Las identidades
no tienen ventana de caducidad: el último dato conocido se muestra siempre,
con su fecha, salvo reasignación confirmada (spec §7.2 y §7.7).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Optional

from .ficha_merge import merge_ficha
from .wisp_client import normalize_client

logger = logging.getLogger(__name__)

INICIO_HISTORICO = "1970-01-01T00:00:00Z"
META = {"_procedencia", "_actualizado", "_historial_vinculos"}


def _parse_ts(valor) -> float:
    if isinstance(valor, (int, float)):
        return float(valor)
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _norm(valor) -> str:
    return str(valor or "").strip()


class FichaService:
    """Sirve fichas completas combinando WISP vivo, histórico y Redis."""

    def __init__(self, influx, wisp, store=None):
        self.influx = influx
        self.wisp = wisp
        self.store = store

    def _historico_por(self, campo: str, valor: str) -> dict:
        """Último valor de cada field para una identidad, sin ventana."""
        if not valor:
            return {"campos": {}, "ts_por_campo": {}}
        seguro = _norm(valor).replace('"', "")
        bucket = getattr(self.influx, "bucket", "monitoreo")
        # `last()` por serie (Flux agrupa por field/tagset): sin él, un rango
        # desde 1970 materializa TODO el historial en Python y disparó un pico
        # de 7 GB que OOM-killeó al scheduler. El valor más reciente por campo
        # basta para la ficha; el histórico completo no se usa aquí.
        flux = (
            f'from(bucket: "{bucket}")\n'
            f"  |> range(start: {INICIO_HISTORICO})\n"
            '  |> filter(fn: (r) => r["_measurement"] == "clientes_enriquecidos")\n'
            f'  |> filter(fn: (r) => r["{campo}"] == "{seguro}")\n'
            "  |> last()\n"
            '  |> yield(name: "ficha_historica")\n'
        )
        try:
            filas = self.influx.query(flux) or []
        except Exception as e:
            logger.warning(f"Histórico de ficha no disponible ({campo}={seguro}): {e}")
            return {"campos": {}, "ts_por_campo": {}}

        campos: dict = {}
        ts_por_campo: dict = {}
        for fila in filas:
            ts = _parse_ts(fila.get("_time") or fila.get("time"))
            # Los tags de la fila (serial, documento, usuario, OLT...) también
            # son datos de la ficha; no solo el field consultado.
            for clave, valor in fila.items():
                if (clave.startswith("_") or clave in ("field", "value", "time",
                                                       "table", "result")
                        or clave in META or valor in (None, "")):
                    continue
                if ts >= ts_por_campo.get(clave, -1.0):
                    campos[clave] = valor
                    ts_por_campo[clave] = ts
            nombre = str(fila.get("_field") or fila.get("field") or "")
            valor_campo = fila.get("_value", fila.get("value"))
            if (nombre and nombre not in META and valor_campo not in (None, "")
                    and ts >= ts_por_campo.get(nombre, -1.0)):
                campos[nombre] = valor_campo
                ts_por_campo[nombre] = ts
        return {"campos": campos, "ts_por_campo": ts_por_campo}

    def historico_por_serial(self, serial: str) -> dict:
        return self._historico_por("serial_onu", _norm(serial).upper())

    def historico_por_documento(self, documento: str) -> dict:
        return self._historico_por("documento", _norm(documento))

    def usuarios_por_serial(self) -> dict:
        """Mapping serial→PPPoe del histórico, sin ventana de 168 h."""
        try:
            bucket = getattr(self.influx, "bucket", "monitoreo")
            filas = self.influx.query(
                f'from(bucket: "{bucket}")\n'
                f"  |> range(start: {INICIO_HISTORICO})\n"
                '  |> filter(fn: (r) => r["_measurement"] == "clientes_enriquecidos")\n'
                '  |> filter(fn: (r) => r["_field"] == "nombre")\n'
                "  |> last()\n"
                '  |> yield(name: "usuarios_por_serial")\n'
            ) or []
        except Exception as e:
            logger.warning(f"Usuarios históricos por serial: {e}")
            return {}
        out: dict = {}
        for fila in filas:
            serial = _norm(fila.get("serial_onu") or fila.get("serial")).upper()
            usuario = _norm(fila.get("usuario_pppoe") or fila.get("usuario")).lower()
            if serial and usuario and serial not in out:
                out[serial] = usuario
        return out

    def _desde_wisp(self, serial: Optional[str], documento: Optional[str],
                    fuentes: dict) -> dict:
        health = getattr(self.wisp, "health", None)
        if health is not None and not health.debe_consultar(time.time()):
            fuentes["wisp"] = "degradada"
            return {}
        crudo = None
        try:
            if serial:
                crudo = self.wisp.fetch_by_serial(serial)
            elif documento:
                crudo = self.wisp.fetch_by_document(documento)
        except Exception as e:
            logger.warning(f"WISP vivo no disponible: {e}")
            fuentes["wisp"] = "error"
            return {}
        if not crudo:
            fuentes["wisp"] = "sin_datos"
            return {}
        fuentes["wisp"] = "ok"
        if "nombre" in crudo and "documento" in crudo:
            return dict(crudo)
        return normalize_client(crudo)

    def _desde_redis(self, serial: Optional[str], documento: Optional[str],
                     fuentes: dict) -> dict:
        if self.store is None:
            return {}
        docs = []
        if documento:
            docs.append(documento)
        if serial:
            docs.extend(self.store.by_serial(_norm(serial).upper()))
        ficha = {}
        for doc in docs:
            fila = self.store.get_ficha(doc)
            if fila:
                ficha = dict(fila)
                break
        fuentes["redis"] = "ok" if ficha else "sin_datos"
        return ficha

    def get(self, serial=None, documento=None, mac=None, nombre=None) -> dict:
        """Devuelve ``{"found", "ficha", "fuentes"}`` para una identidad."""
        fuentes = {"wisp": "no_consultado", "historico": "no_consultado",
                   "redis": "no_consultado"}
        serial = _norm(serial)
        documento = _norm(documento)

        resultado: dict = {}
        redis_row = self._desde_redis(serial, documento, fuentes)
        if redis_row:
            resultado = merge_ficha(
                resultado,
                [dict(redis_row, _fuente="redis",
                      _ts=redis_row.get("_actualizado", {}).get("nombre", 0.0))],
                ahora=time.time(),
            )

        historico = {}
        if serial:
            historico = self.historico_por_serial(serial)
        elif documento:
            historico = self.historico_por_documento(documento)
        if historico.get("campos"):
            fuentes["historico"] = "ok"
            fila = dict(historico["campos"])
            origenes = {c: "historico" for c in fila}
            ts = {c: historico["ts_por_campo"].get(c, 0.0) for c in fila}
            fila["_fuente"] = "historico"
            fila["_ts"] = max(ts.values(), default=0.0)
            fila["_procedencia"] = origenes
            fila["_actualizado"] = ts
            resultado = merge_ficha(resultado, [fila], ahora=time.time())
        else:
            fuentes["historico"] = "sin_datos"

        vivo = self._desde_wisp(serial or None, documento or None, fuentes)
        if vivo:
            vivo = dict(vivo)
            vivo["_fuente"] = "wisp"
            vivo["_ts"] = _parse_ts(vivo.get("_ts")) or time.time()
            resultado = merge_ficha(resultado, [vivo], ahora=time.time())

        # WISP y el histórico aportan `estado`; la ficha vital y la UI leen
        # `estado_servicio`. Sin el alias el modal mostraba "—" aunque la
        # fuente dijera "activo". Se respeta un valor ya conocido y se copia
        # su procedencia/fecha para no perder la trazabilidad campo por campo.
        if resultado.get("estado") and not resultado.get("estado_servicio"):
            resultado["estado_servicio"] = resultado["estado"]
            for meta in ("_procedencia", "_actualizado"):
                valor = (resultado.get(meta) or {}).get("estado")
                if valor is not None:
                    resultado.setdefault(meta, {})["estado_servicio"] = valor

        encontrado = any(k not in META and v not in (None, "")
                         for k, v in resultado.items())
        return {"found": encontrado, "ficha": resultado, "fuentes": fuentes}
