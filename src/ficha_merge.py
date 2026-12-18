"""Fusión no destructiva de fichas de cliente y reasignación de titular.

Este módulo es puro: no consulta Redis, Influx ni WISP. Toda la verdad que
necesita llega en los diccionarios que recibe. La regla de oro es que un valor
vacío nunca sobrescribe un valor conocido: el "último dato conocido" se muestra
siempre con su fecha y procedencia (spec §7.2), salvo reasignación confirmada
(spec §7.7).
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

CLAVES_META = {"_procedencia", "_actualizado", "_historial_vinculos"}


@dataclass(frozen=True)
class Campo:
    """Un valor observado, con la fuente y el instante en que se vio."""

    valor: Any
    fuente: str
    ts: float

    def a_dict(self) -> dict[str, Any]:
        return {"valor": self.valor, "fuente": self.fuente, "ts": self.ts}


def _tiene_valor(valor: Any) -> bool:
    return valor is not None and valor != ""


def merge_ficha(base: dict, fuentes: list[dict], ahora: float) -> dict:
    """Fusiona `fuentes` sobre `base` sin destruir datos conocidos.

    Las fuentes se aplican en orden; el último valor no vacío gana. Las claves
    internas de metadatos se copian y se enriquecen campo por campo.
    """
    salida = deepcopy(base)
    procedencia = deepcopy(salida.get("_procedencia") or {})
    actualizado = deepcopy(salida.get("_actualizado") or {})

    for fuente in fuentes:
        if not isinstance(fuente, dict):
            continue
        nombre_fuente = fuente.get("_fuente") or fuente.get("fuente") or "ficha"
        for clave, valor in fuente.get("_procedencia", {}).items():
            if _tiene_valor(valor):
                procedencia[clave] = valor
        for clave, valor in fuente.get("_actualizado", {}).items():
            if isinstance(valor, (int, float)) and valor > 0:
                actualizado[clave] = valor
        for clave, valor in fuente.items():
            if clave in CLAVES_META or not _tiene_valor(valor):
                continue
            salida[clave] = valor
            procedencia[clave] = nombre_fuente
            actualizado[clave] = fuente.get("_ts", ahora)

    if procedencia:
        salida["_procedencia"] = procedencia
    if actualizado:
        salida["_actualizado"] = actualizado
    if "_historial_vinculos" in base:
        salida["_historial_vinculos"] = deepcopy(base["_historial_vinculos"])
    return salida


def detect_reassignment(
    serial: str,
    usuario_actual: str,
    documento_actual: str,
    usuario_observado: str,
    documento_observado: str,
) -> bool:
    """True cuando el mismo serial aparece con otro PPPoE y otro documento.

    Un documento vacío nunca basta para cambiar de titular: sin identidad
    destino no se puede desvincular al titular anterior con seguridad.
    """
    return bool(
        serial
        and documento_actual
        and documento_observado
        and documento_actual != documento_observado
        and usuario_actual != usuario_observado
    )


def apply_reassignment(
    fichas: dict[str, dict],
    serial: str,
    usuario_anterior: str,
    usuario_nuevo: str,
    doc_anterior: str,
    doc_nuevo: str,
    ts: float,
) -> dict[str, dict]:
    """Desvincula el ONU de la ficha anterior y lo vincula a la nueva.

    Devuelve una copia: ni `fichas` ni sus diccionarios internos se mutan.
    La ficha anterior conserva toda su PII; solo pierde el vínculo del equipo.
    """
    salida = deepcopy(fichas)
    anterior = salida.setdefault(doc_anterior, {"documento": doc_anterior})
    nuevo = salida.setdefault(doc_nuevo, {"documento": doc_nuevo})

    if doc_anterior == doc_nuevo:
        return salida

    mac_anterior = anterior.get("mac", "")
    historial_anterior = deepcopy(anterior.get("_historial_vinculos") or [])
    historial_anterior.append(
        {
            "serial": serial,
            "usuario": usuario_anterior,
            "hasta": ts,
            "motivo": "reasignado",
            "nuevo_titular": doc_nuevo,
            "nuevo_usuario": usuario_nuevo,
            "mac": mac_anterior,
        }
    )
    anterior["serial_onu"] = ""
    anterior["mac"] = ""
    anterior["_historial_vinculos"] = historial_anterior
    anterior.setdefault("_procedencia", {})["serial_onu"] = "reasignacion"
    anterior.setdefault("_actualizado", {})["serial_onu"] = ts

    historial_nuevo = deepcopy(nuevo.get("_historial_vinculos") or [])
    historial_nuevo.append(
        {
            "serial": serial,
            "usuario": usuario_nuevo,
            "desde": ts,
            "motivo": "reasignado",
            "titular_anterior": doc_anterior,
            "usuario_anterior": usuario_anterior,
        }
    )
    nuevo["serial_onu"] = serial
    nuevo["usuario_pppoe"] = usuario_nuevo
    nuevo["_historial_vinculos"] = historial_nuevo
    proc = nuevo.setdefault("_procedencia", {})
    proc["serial_onu"] = "reasignacion"
    proc["usuario_pppoe"] = "reasignacion"
    act = nuevo.setdefault("_actualizado", {})
    act["serial_onu"] = ts
    act["usuario_pppoe"] = ts

    # Un expediente nuevo sin datos de WISP queda pendiente: nunca se inventa
    # nombre, dirección ni teléfono para el nuevo titular.
    if not _tiene_valor(nuevo.get("nombre")):
        nuevo["estado"] = "pendiente_identificacion"
    return salida
