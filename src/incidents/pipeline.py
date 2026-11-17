"""Normalización de eventos, correlación y apertura de casos persistentes.

Los eventos crudos (syslog, SNMP/ICMP, OLT, cambios de titular) no son
incidencias: alimentan casos con identidad estable y ciclo de vida. El número
que ve el operador sale del store de casos, nunca del ZSET de eventos
(spec §6.1 y §6.2).
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .store import (
    INCIDENT_OPEN,
    INCIDENT_RESOLVED,
    SEVERITY_CRITICAL,
    SEVERITY_INFO,
    Incident,
    IncidentStore,
)

logger = logging.getLogger(__name__)

_REFS_CONOCIDOS = (
    "puerto", "pon", "nap", "serial_onu", "serial", "documento", "usuario",
    "usuario_pppoe", "olt", "onu_index", "ip", "ref", "ref_id",
)


def _norm(valor: Any) -> str:
    return str(valor or "").strip().lower()


def _parse_ts(valor: Any, default: float) -> float:
    if isinstance(valor, (int, float)):
        return float(valor)
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return default


@dataclass
class Event:
    """Evento normalizado: materia prima del pipeline, no una incidencia."""

    tipo: str
    fuente: str
    equipo: str
    ts: float
    refs: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tipo": self.tipo,
            "fuente": self.fuente,
            "equipo": self.equipo,
            "ts": self.ts,
            "refs": dict(self.refs),
        }


def normalize_event(raw: dict) -> Event:
    """Convierte un evento crudo heterogéneo en `Event`."""
    raw = raw or {}
    refs: Dict[str, Any] = {}
    for clave in _REFS_CONOCIDOS:
        valor = raw.get(clave)
        if valor not in (None, ""):
            refs[clave] = valor
    return Event(
        tipo=str(raw.get("tipo") or "desconocido"),
        fuente=str(raw.get("fuente") or ""),
        equipo=str(raw.get("equipo") or raw.get("olt") or ""),
        ts=_parse_ts(raw.get("ts"), time.time()),
        refs=refs,
    )


def correlation_key(event: Event) -> str:
    """Huella determinista `equipo + puerto/servicio + tipo` (spec §6.2)."""
    puerto = event.refs.get("puerto") or event.refs.get("pon") or ""
    return "|".join(_norm(x) for x in (event.equipo, puerto, event.tipo))


def _nuevo_id() -> str:
    """ID legible y único aunque se abran varios casos en el mismo segundo."""
    fecha = time.strftime("%Y-%m-%d", time.gmtime())
    return f"INC-{fecha}-{uuid.uuid4().hex[:10].upper()}"


class IncidentPipeline:
    """Abre, actualiza y reabre casos a partir de eventos normalizados."""

    def __init__(self, store: IncidentStore, ventana_segundos: int = 1800,
                 max_por_hora: int = 20):
        self.store = store
        self.ventana_segundos = int(ventana_segundos)
        self.max_por_hora = int(max_por_hora)

    def _ref(self, event: Event) -> Dict[str, Any]:
        return {
            "fuente": event.fuente,
            "equipo": event.equipo,
            "tipo": event.tipo,
            "ts": event.ts,
            "refs": dict(event.refs),
        }

    def _evidencia(self, event: Event) -> Dict[str, Any]:
        """Puntero al evento más una copia materializada del mismo.

        La copia (`evento`) hace que el detalle siga funcionando aunque se
        pierda el JSONL de eventos (spec §5.1.1).
        """
        return {
            "tipo": event.tipo,
            "ref": self._ref(event),
            "valor": dict(event.refs),
            "ts": event.ts,
            "fuente": event.fuente,
            "evento": event.to_dict(),
        }

    def _fuentes_detalle(self, eventos: List[Event]) -> Dict[str, Any]:
        detalle: Dict[str, Any] = {}
        for ev in eventos:
            item = detalle.setdefault(ev.fuente or "desconocida",
                                      {"eventos": 0, "ultimo_ts": 0.0})
            item["eventos"] += 1
            item["ultimo_ts"] = max(item["ultimo_ts"], ev.ts)
        return detalle

    def _crear(self, clave: str, eventos: List[Event], ahora: float) -> Incident:
        primero = eventos[0]
        ultimo_ts = max(e.ts for e in eventos)
        caso = Incident(
            id=_nuevo_id(),
            olt=primero.equipo,
            pon=str(primero.refs.get("puerto") or primero.refs.get("pon") or ""),
            nap=str(primero.refs.get("nap") or ""),
            clave=clave,
            estado=INCIDENT_OPEN,
            severidad=SEVERITY_CRITICAL,
            inicio=primero.ts,
            detectado=ahora,
            ultimo_evento=ultimo_ts,
            causa=primero.tipo,
            confianza=100.0 if len(eventos) > 1 else 60.0,
            evidencia=[self._evidencia(ev) for ev in eventos],
            impacto={"eventos": len(eventos),
                     "fuentes": len({e.fuente for e in eventos})},
            fuentes={e.fuente: True for e in eventos if e.fuente},
            fuentes_detalle=self._fuentes_detalle(eventos),
            historial_estados=[{"estado": INCIDENT_OPEN, "ts": primero.ts,
                                "motivo": "apertura"}],
        )
        self.store.save(caso)
        self.store.index_key(clave, caso.id)
        self.store.registrar_caso_nuevo(clave, caso.id, ahora)
        return caso

    def _actualizar(self, caso: Incident, eventos: List[Event],
                    ahora: float) -> None:
        caso.evidencia.extend(self._evidencia(ev) for ev in eventos)
        caso.ultimo_evento = max([caso.ultimo_evento] + [e.ts for e in eventos])
        caso.impacto["eventos"] = len(caso.evidencia)
        caso.fuentes.update({e.fuente: True for e in eventos if e.fuente})
        caso.fuentes_detalle.update(self._fuentes_detalle(eventos))
        caso.actualizado = ahora
        self.store.save(caso)
        self.store.index_key(caso.clave, caso.id)

    def _reabrir(self, caso: Incident, ahora: float) -> None:
        caso.historial_estados.append({"estado": INCIDENT_OPEN, "ts": ahora,
                                       "motivo": "reapertura"})
        caso.estado = INCIDENT_OPEN
        caso.severidad = SEVERITY_CRITICAL
        caso.fin = None
        caso.actualizado = ahora
        self.store.save(caso)
        self.store.index_key(caso.clave, caso.id)

    @staticmethod
    def _subgrupos(eventos: List[Event], ventana: int) -> List[List[Event]]:
        """Divide una clave en tandas separadas por más de la ventana.

        Dentro de un mismo lote, dos eventos de la misma clave distantes más
        allá de la ventana de correlación no sostienen el mismo caso.
        """
        grupos: List[List[Event]] = []
        actual: List[Event] = []
        for ev in sorted(eventos, key=lambda e: e.ts):
            if actual and (ev.ts - actual[-1].ts) > ventana:
                grupos.append(actual)
                actual = []
            actual.append(ev)
        if actual:
            grupos.append(actual)
        return grupos

    def procesar(self, eventos: List[Event]) -> Dict[str, Any]:
        """Correlaciona eventos y devuelve el resumen de casos del lote."""
        out: Dict[str, Any] = {
            "casos_creados": 0, "casos_actualizados": 0,
            "eventos": 0, "por_clave": {},
        }
        ahora = time.time()
        agrupados: Dict[str, List[Event]] = {}
        for ev in eventos or []:
            agrupados.setdefault(correlation_key(ev), []).append(ev)

        for clave, evs in agrupados.items():
            for tanda in self._subgrupos(evs, self.ventana_segundos):
                ultimo_ts = max(e.ts for e in tanda)
                caso = self.store.get_by_key(clave)
                if caso is not None:
                    if caso.estado == INCIDENT_RESOLVED:
                        # Reapertura: un evento igual tras un cierre dentro de
                        # 24 h reabre el mismo caso con historial (spec §6.2).
                        if caso.fin and (ahora - caso.fin) <= 24 * 3600:
                            self._reabrir(caso, ahora)
                        else:
                            caso = None
                    elif (ultimo_ts - caso.ultimo_evento) > self.ventana_segundos:
                        # Anti-fatiga: agotado el tope de casos nuevos por hora,
                        # se sigue alimentando el caso vigente en vez de abrir
                        # otro (spec §6.2).
                        if (self.store.casos_nuevos_ultima_hora(clave, ahora)
                                < self.max_por_hora):
                            caso = None

                if caso is None:
                    caso = self._crear(clave, tanda, ahora)
                    out["casos_creados"] += 1
                else:
                    self._actualizar(caso, tanda, ahora)
                    out["casos_actualizados"] += 1
                out["por_clave"][clave] = caso.id
                out["eventos"] += len(tanda)
        return out

    def registrar_cambio_titular(self, datos: dict) -> Incident:
        """Abre el caso de auditoría por reasignación de titular (spec §7.7)."""
        datos = datos or {}
        ts = _parse_ts(datos.get("ts"), time.time())
        serial = str(datos.get("serial") or "")
        ahora = time.time()
        anterior = Event(
            tipo="cambio_titular", fuente="wisp", equipo=serial, ts=ts,
            refs={"serial": serial, "usuario": datos.get("usuario_anterior", ""),
                  "documento": datos.get("de", ""), "rol": "anterior"},
        )
        nuevo = Event(
            tipo="cambio_titular", fuente="wisp", equipo=serial, ts=ts,
            refs={"serial": serial, "usuario": datos.get("usuario_nuevo", ""),
                  "documento": datos.get("a", ""), "rol": "nuevo"},
        )
        caso = Incident(
            id=_nuevo_id(),
            olt=str(datos.get("olt") or ""),
            clave="cambio_titular|" + _norm(serial),
            estado=INCIDENT_OPEN,
            severidad=SEVERITY_INFO,
            inicio=ts,
            detectado=ahora,
            ultimo_evento=ts,
            causa="cambio_titular",
            confianza=100.0,
            evidencia=[self._evidencia(anterior), self._evidencia(nuevo)],
            impacto={"seriales": 1, "fichas": 2},
            fuentes={k: bool(v) for k, v in (datos.get("fuentes") or {}).items()},
            fuentes_detalle=dict(datos.get("fuentes") or {}),
            historial_estados=[{"estado": INCIDENT_OPEN, "ts": ts,
                                "motivo": "cambio_titular"}],
        )
        self.store.save(caso)
        self.store.index_key(caso.clave, caso.id)
        self.store.registrar_caso_nuevo(caso.clave, caso.id, ahora)
        return caso
