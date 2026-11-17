"""Pruebas del núcleo puro de fusión no destructiva y reasignación."""
from src.ficha_merge import (
    apply_reassignment,
    detect_reassignment,
    merge_ficha,
)


def test_merge_nunca_vacia_sobre_lleno():
    base = {
        "nombre": "SUGEINE COROMOTO COLMENARES LINAREZ",
        "_procedencia": {"nombre": "wisp"},
        "_actualizado": {"nombre": 100.0},
    }
    out = merge_ficha(base, [{"nombre": "", "documento": "13044862"}], ahora=200.0)

    assert out["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
    assert out["_actualizado"]["nombre"] == 100.0
    assert out["documento"] == "13044862"
    assert out["_procedencia"]["documento"] == "ficha"


def test_detecta_cambio_de_titular():
    assert detect_reassignment(
        "HWTCCC9638BA", "sugeinec", "13044862", "otrouser", "99999999"
    ) is True
    assert detect_reassignment(
        "HWTCCC9638BA", "sugeinec", "13044862", "sugeinec", "13044862"
    ) is False
    assert detect_reassignment(
        "HWTCCC9638BA", "sugeinec", "13044862", "otrouser", ""
    ) is False


def test_reasignacion_actualiza_ambas_fichas():
    fichas = {
        "13044862": {
            "documento": "13044862",
            "serial_onu": "HWTCCC9638BA",
            "mac": "AA:BB:CC:DD:EE:FF",
            "usuario_pppoe": "sugeinec",
            "nombre": "SUGEINE",
        },
        "99999999": {"documento": "99999999", "nombre": "NUEVO"},
    }
    out = apply_reassignment(
        fichas,
        "HWTCCC9638BA",
        "sugeinec",
        "otrouser",
        "13044862",
        "99999999",
        1000.0,
    )

    assert out["13044862"]["serial_onu"] == ""
    assert out["13044862"]["mac"] == ""
    assert out["13044862"]["nombre"] == "SUGEINE"
    assert out["13044862"]["usuario_pppoe"] == "sugeinec"
    assert out["99999999"]["serial_onu"] == "HWTCCC9638BA"
    assert out["99999999"]["usuario_pppoe"] == "otrouser"
    assert out["13044862"]["_historial_vinculos"][-1]["nuevo_titular"] == "99999999"
    assert out["99999999"]["_historial_vinculos"][-1]["serial"] == "HWTCCC9638BA"
    # Las fichas originales no se mutan: la reasignación es pura.
    assert fichas["13044862"]["serial_onu"] == "HWTCCC9638BA"
    assert "_historial_vinculos" not in fichas["99999999"]
