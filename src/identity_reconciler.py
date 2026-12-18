# src/identity_reconciler.py
"""Reconciliación de identidad bajo demanda: CZWisp + observación física.

El enriquecedor tiene TTLs de horas y los tags de Influx son inmutables, así
que una búsqueda podía devolver la ficha vieja aunque la ONU ya estuviera en
otro serial. Este módulo consulta CZWisp con `force=True`, toma la observación
física más reciente y, si discrepan, borra la serie vieja, reescribe la
corregida, reindexa Redis y deja auditoría.
"""
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from src.audit import AuditLogger
from src.client_search import _is_mac, _looks_like_name
from src.instance_lock import FileLock
from src.storage.influx_client import MetricPoint

logger = logging.getLogger(__name__)


def _s(value: Any) -> str:
    return str(value or "").strip()


def _up(value: Any) -> str:
    return _s(value).upper()


def _esc(value: Any) -> str:
    """Escapa un valor para usarlo entre comillas en un predicado Influx."""
    return _s(value).replace("\\", "\\\\").replace('"', '\\"')


class IdentityReconciler:
    """Devuelve una ficha vigente y corrige la persistencia si hace falta."""

    def __init__(self, wisp, influx, client_search=None, store=None,
                 state_path: str = "data/enrichment_state.json",
                 audit_path: str = "logs/audit.jsonl",
                 lock_dir: Optional[str] = None):
        self.wisp = wisp
        self.influx = influx
        self.client_search = client_search
        self.store = store
        self.state_path = Path(state_path)
        self.audit_path = str(audit_path)
        self.lock_dir = Path(lock_dir) if lock_dir else None

    # --------------------------------------------------------------- estado #

    def _lock(self) -> FileLock:
        directorio = self.lock_dir or self.state_path.parent
        return FileLock("enrichment-state", directory=Path(directorio))

    def _read_state(self) -> Dict[str, Any]:
        try:
            with open(self.state_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
        return {}

    def _write_state(self, state: Dict[str, Any]) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            state["saved_at"] = time.time()
            with open(self.state_path, "w", encoding="utf-8") as fh:
                json.dump(state, fh, ensure_ascii=False, indent=2)
        except OSError as e:
            logger.warning(f"No se pudo invalidar estado WISP en "
                           f"{self.state_path}: {e}")

    @staticmethod
    def _invalidate_locked(state: Dict[str, Any],
                           claves: Iterable[str]) -> int:
        objetivo = {_up(k) for k in claves if _s(k)}
        eliminadas = 0
        for campo in ("wisp_serial_lookups", "wisp_doc_lookups"):
            mapa = state.get(campo)
            if not isinstance(mapa, dict):
                continue
            for clave in list(mapa):
                if _up(clave) in objetivo:
                    del mapa[clave]
                    eliminadas += 1
        return eliminadas

    def invalidate(self, serials: Iterable[str]) -> int:
        """Fuerza la próxima consulta a CZWisp para esas claves."""
        with self._lock():
            state = self._read_state()
            n = self._invalidate_locked(state, serials)
            if n:
                self._write_state(state)
        return n

    # --------------------------------------------------------------- lookup #

    def _clear_cached_serial(self, serial: str) -> None:
        cache = getattr(self.wisp, "_serial_cache", None)
        if isinstance(cache, dict):
            for clave in (_up(serial), _s(serial), _s(serial).lower()):
                cache.pop(clave, None)
            return
        limpiar = getattr(self.wisp, "clear_serial_cache", None)
        if callable(limpiar):
            limpiar()

    def _serial_lookup(self, serial: str, avisos: List[str]):
        if not serial:
            return None
        self._clear_cached_serial(serial)
        cliente, ok = self.wisp.fetch_by_serial_ex(serial, force=True)
        if not ok:
            avisos.append("fuentes_degradadas")
        return cliente

    def _document_lookup(self, documento: str, avisos: List[str]):
        if not documento:
            return None
        cliente, ok = self.wisp.fetch_by_document_ex(documento)
        if not ok:
            avisos.append("fuentes_degradadas")
        return cliente

    def _physical(self, serial: str) -> Optional[Dict[str, Any]]:
        if not serial or self.client_search is None:
            return None
        getter = getattr(self.client_search, "_optical_by_serial", None)
        if not callable(getter):
            return None
        try:
            return getter(serial)
        except Exception as e:
            logger.warning(f"Lectura física fallida para {serial}: {e}")
            return None

    # --------------------------------------------------------------- ficha #

    @staticmethod
    def _build_ficha(cliente: Optional[dict],
                     fisico: Optional[dict]) -> Dict[str, Any]:
        ficha: Dict[str, Any] = dict(cliente or {})
        ficha.setdefault("documento", "")
        ficha.setdefault("nombre", "")
        ficha.setdefault("serial_onu", "")
        ficha["serial_onu"] = (
            _up(fisico.get("onu_serial")) or _up(ficha.get("serial_onu"))
            if cliente else ""
        )
        for destino, origen in (
            ("olt", "olt_name"), ("nodo", "nodo"),
            ("pon_port", "pon_port"), ("onu_index", "onu_index"),
        ):
            ficha[destino] = _s((fisico or {}).get(origen))
        estado = (fisico or {}).get("status")
        if estado is not None:
            try:
                ficha["estado_onu"] = int(estado)
            except (TypeError, ValueError):
                ficha["estado_onu"] = estado
        for campo in ("rx_power", "tx_power", "time"):
            if campo in (fisico or {}):
                ficha[campo] = fisico[campo]
        if (fisico or {}).get("fisico_ambiguo"):
            ficha["fisico_ambiguo"] = True
            ficha["olts_vistos"] = list(fisico.get("olts_vistos") or [])
        return ficha

    def _puntos(self, cliente: dict, doc: str, serial: str,
                olt: str, fisico: dict) -> List[MetricPoint]:
        tags = {
            "documento": doc,
            "serial_onu": serial,
            "olt": olt,
            "nodo": _s(fisico.get("nodo")),
            "pon_port": _s(fisico.get("pon_port")),
            "onu_index": _s(fisico.get("onu_index")),
            "zona": _s(cliente.get("zona")),
        }
        fields = {
            k: v for k, v in cliente.items()
            if k not in ("raw", "documento", "serial_onu", "zona")
            and v not in (None, "")
        }
        fields["_ts"] = time.time()
        estado = fisico.get("status")
        if estado is not None:
            try:
                fields["estado_onu"] = int(estado)
            except (TypeError, ValueError):
                fields["estado_onu"] = estado
        return [
            MetricPoint("clientes_enriquecidos", dict(tags), dict(fields)),
            MetricPoint("wisp_clients", dict(tags), dict(fields)),
        ]

    # ------------------------------------------------------------ reconcile #

    def reconcile(self, query: str) -> Dict[str, Any]:
        """Resuelve `query`, la compara con la física y corrige si discrepa."""
        q = _s(query)
        avisos: List[str] = []
        cambios: List[dict] = []
        if not q:
            return {"ficha": None, "found": False, "cambios": cambios,
                    "avisos": avisos}

        cliente = None
        if not _looks_like_name(q) and not _is_mac(q):
            cliente = self._serial_lookup(q, avisos)
            if cliente is None:
                cliente = self._document_lookup(q, avisos)
        else:
            cliente = self._document_lookup(q, avisos)

        serial_objetivo = _up(cliente.get("serial_onu")) if cliente else _up(q)
        fisico = self._physical(serial_objetivo)

        if cliente is None and fisico:
            sn_fisico = _up(fisico.get("onu_serial"))
            if sn_fisico and sn_fisico != serial_objetivo:
                cliente = self._serial_lookup(sn_fisico, avisos)
                serial_objetivo = sn_fisico
                fisico = self._physical(serial_objetivo) or fisico

        ficha = self._build_ficha(cliente, fisico)
        if (fisico or {}).get("fisico_ambiguo"):
            avisos.append("fisico_ambiguo")

        if cliente is None:
            avisos.append("sin_titular_wisp")
            return {"ficha": ficha, "found": False, "cambios": cambios,
                    "avisos": list(dict.fromkeys(avisos))}

        doc = _s(cliente.get("documento"))
        guardada = self.store.get_ficha(doc) if self.store and doc else None
        serial_antes = _up(guardada.get("serial_onu")) if guardada else ""
        olt_antes = _s(guardada.get("olt")) if guardada else ""
        serial_despues = _up(fisico.get("onu_serial")) if fisico else ""
        serial_despues = serial_despues or _up(cliente.get("serial_onu"))
        olt_despues = _s((fisico or {}).get("olt_name"))

        difiere = (serial_antes and serial_antes != serial_despues) or (
            olt_antes and olt_despues and olt_antes != olt_despues)
        if not difiere or not doc or self.influx is None:
            return {"ficha": ficha, "found": True, "cambios": cambios,
                    "avisos": list(dict.fromkeys(avisos))}
        if getattr(self.influx, "last_error", None):
            avisos.append("fuentes_degradadas")
            return {"ficha": ficha, "found": True, "cambios": cambios,
                    "avisos": list(dict.fromkeys(avisos))}

        cambio = {
            "documento": doc,
            "serial_antes": serial_antes,
            "serial_despues": serial_despues,
            "olt_antes": olt_antes,
            "olt_despues": olt_despues,
            "fuentes": ["czwisp", "optical_power"],
        }
        predicates = (
            f'serial_onu="{_esc(serial_antes)}" and documento="{_esc(doc)}"'
        )
        with self._lock():
            actual = self.store.get_ficha(doc) if self.store else None
            if actual and _up(actual.get("serial_onu")) == serial_despues \
                    and (not olt_despues
                         or _s(actual.get("olt")) == olt_despues):
                return {"ficha": ficha, "found": True, "cambios": cambios,
                        "avisos": list(dict.fromkeys(avisos))}

            borrados = (
                self.influx.delete_points("wisp_clients", predicates)
                and self.influx.delete_points("clientes_enriquecidos",
                                              predicates)
            )
            if not borrados:
                avisos.append("fuentes_degradadas")
                return {"ficha": ficha, "found": True, "cambios": cambios,
                        "avisos": list(dict.fromkeys(avisos))}

            puntos = self._puntos(cliente, doc, serial_despues,
                                  olt_despues, fisico or {})
            if self.influx.write_points(puntos) != len(puntos):
                avisos.append("fuentes_degradadas")
                return {"ficha": ficha, "found": True, "cambios": cambios,
                        "avisos": list(dict.fromkeys(avisos))}

            estado = self._read_state()
            self._invalidate_locked(estado,
                                    [serial_antes, serial_despues, doc])
            self._write_state(estado)
            if self.store is not None:
                fila = dict(ficha)
                fila["documento"] = doc
                fila["serial_onu"] = serial_despues
                fila["olt"] = olt_despues
                self.store.upsert(fila,
                                  permitir_vaciar=("serial_onu", "mac"))
            audit = AuditLogger(log_file=self.audit_path)
            audit.log(
                actor="identity_reconciler",
                action="corregir_identidad_fisica",
                target=doc,
                parameters=cambio,
            )
            audit.flush()
            cambios.append(cambio)

        return {"ficha": ficha, "found": True, "cambios": cambios,
                "avisos": list(dict.fromkeys(avisos))}
