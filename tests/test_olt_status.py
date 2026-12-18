"""Pruebas del formateador canónico de estado OLT."""
import pytest

from src.olt_status import format_olt_status


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "Logging (0)"),
        (1, "LOS (1)"),
        (2, "SyncMIB (2)"),
        (3, "Online (3)"),
        (4, "DyingGasp (4)"),
        (5, "AuthFail (5)"),
        (6, "Offline (6)"),
    ],
)
def test_codigos_documentados(value, expected):
    assert format_olt_status(value) == expected


def test_codigo_numerico_como_texto():
    assert format_olt_status("3") == "Online (3)"


def test_codigo_numerico_como_float():
    assert format_olt_status(3.0) == "Online (3)"


def test_codigo_no_documentado_conserva_el_numero():
    assert format_olt_status(7) == "Desconocido (7)"


def test_codigo_negativo_no_es_estado():
    assert format_olt_status(-1) == ""


def test_valor_ausente_no_es_estado():
    assert format_olt_status(None) == ""


def test_cadena_vacia_no_es_estado():
    assert format_olt_status("") == ""


def test_texto_no_numerico_no_es_estado():
    assert format_olt_status("no-numérico") == ""


def test_booleano_no_es_estado():
    assert format_olt_status(True) == ""
