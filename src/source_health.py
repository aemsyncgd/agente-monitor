"""Salud de fuentes externas con circuit breaker para errores de autenticación.

Un 401 sostenido no es un dato: es una credencial vencida. Tras cinco de
ellos se deja de disparar peticiones durante un cuarto de hora y la ficha se
sirve del histórico, declarando la fuente como degradada en lugar de fingir
que respondió vacía.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

AUTH_ERRORES_PARA_DEGRADAR = 5
REINTENTO_SEGUNDOS = 900
TIPOS_AUTH = {"401", "403", "auth", "unauthorized", "forbidden"}


class SourceHealth:
    """Contador de fallos de una fuente, con reintento periódico."""

    def __init__(self, nombre: str, reloj: Optional[Callable[[], float]] = None):
        self.nombre = nombre
        self._reloj = reloj or time.time
        self.errores_auth = 0
        self.errores_totales = 0
        self.degrado_desde: Optional[float] = None

    @property
    def degradada(self) -> bool:
        return self.degrado_desde is not None

    def record_ok(self) -> None:
        """Una respuesta válida cierra el circuito y limpia el contador."""
        self.errores_auth = 0
        self.degrado_desde = None

    def record_error(self, tipo: str) -> None:
        self.errores_totales += 1
        if str(tipo).strip().lower() not in TIPOS_AUTH:
            return
        self.errores_auth += 1
        if self.errores_auth >= AUTH_ERRORES_PARA_DEGRADAR and not self.degradada:
            self.degrado_desde = self._reloj()

    def debe_consultar(self, ahora: float) -> bool:
        if not self.degradada:
            return True
        return (ahora - self.degrado_desde) >= REINTENTO_SEGUNDOS

    def a_dict(self) -> dict:
        return {
            "nombre": self.nombre,
            "degradada": self.degradada,
            "degrado_desde": self.degrado_desde,
            "errores_auth": self.errores_auth,
            "errores_totales": self.errores_totales,
        }
