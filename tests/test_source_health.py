"""Pruebas de salud de fuentes y cortocircuito ante fallos de autenticación."""
from src.source_health import SourceHealth


class RelojFalso:
    def __init__(self, ahora: float):
        self.ahora = ahora

    def __call__(self) -> float:
        return self.ahora


def test_degrada_tras_cinco_401_y_deja_de_consultar():
    reloj = RelojFalso(1000.0)
    h = SourceHealth("czwisp", reloj=reloj)
    for _ in range(5):
        h.record_error("401")

    assert h.degradada is True
    assert h.degrado_desde == 1000.0
    assert h.debe_consultar(1000.0) is False
    assert h.debe_consultar(1000.0 + 901) is True

    h.record_ok()
    assert h.degradada is False
    assert h.degrado_desde is None
    assert h.a_dict()["degradada"] is False


def test_error_de_red_no_cuenta_como_auth():
    h = SourceHealth("czwisp")
    for _ in range(10):
        h.record_error("timeout")

    assert h.degradada is False
    assert h.debe_consultar(2000.0) is True
    assert h.a_dict()["errores_totales"] == 10
