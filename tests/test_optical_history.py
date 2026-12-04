import pytest

from src.api import influx_helper as ih


def _row(time, rx=None, tx=None):
    return {"time": time, "rx_power": rx, "tx_power": tx}


def test_rango_invalido_falla():
    with pytest.raises(ValueError):
        ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "2a")


def test_1mes_usa_ventana_downsampling_y_filtros(monkeypatch):
    seen = {}

    def fake_query(flux):
        seen["flux"] = flux
        return [_row("2026-11-05T00:00:00Z", -19.3, 2.3)]

    monkeypatch.setattr(ih, "_query", fake_query)
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1mes")

    assert "range(start: -720h)" in seen["flux"]
    assert "aggregateWindow(every: 1h" in seen["flux"]
    assert 'r["olt_name"] == "OLT-1"' in seen["flux"]
    assert 'r["onu_serial"] == "SERIAL-A"' in seen["flux"]
    assert out["range"] == {"key": "1mes", "hours": 720, "every": "1h"}
    assert out["points"] == [
        {"time": "2026-11-05T00:00:00Z", "rx": -19.3, "tx": 2.3}
    ]


def test_escapa_comillas_y_backslash(monkeypatch):
    seen = {}

    def fake_query(flux):
        seen["flux"] = flux
        return []

    monkeypatch.setattr(ih, "_query", fake_query)
    ih.get_onu_optical_history_range('OLT"1', 'SER\\AL', "1d")

    assert 'OLT\\"1' in seen["flux"]
    assert "SER\\\\AL" in seen["flux"]


def test_resumen_ignora_nulos(monkeypatch):
    monkeypatch.setattr(
        ih,
        "_query",
        lambda flux: [
            _row("t0", -20.0, None),
            _row("t1", -22.0, 2.0),
        ],
    )
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")

    assert out["count"] == 2
    assert out["summary"] == {
        "rx_mean": -21.0,
        "rx_min": -22.0,
        "rx_max": -20.0,
        "tx_mean": 2.0,
        "tx_min": 2.0,
        "tx_max": 2.0,
        "samples": 2,
    }


def test_omite_filas_sin_ningun_valor(monkeypatch):
    monkeypatch.setattr(
        ih,
        "_query",
        lambda flux: [_row("t0", None, None), _row("t1", -20.0, 2.0)],
    )
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")
    assert out["points"] == [{"time": "t1", "rx": -20.0, "tx": 2.0}]


def test_sin_datos_devuelve_resumen_nulo(monkeypatch):
    monkeypatch.setattr(ih, "_query", lambda flux: [])
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")

    assert out["count"] == 0
    assert out["points"] == []
    assert out["summary"] == {
        "rx_mean": None,
        "rx_min": None,
        "rx_max": None,
        "tx_mean": None,
        "tx_min": None,
        "tx_max": None,
        "samples": 0,
    }


def test_tope_conserva_los_mas_recientes(monkeypatch):
    rows = [_row(f"t{i}", float(i), None) for i in range(1300)]
    monkeypatch.setattr(ih, "_query", lambda flux: rows)
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")

    assert len(out["points"]) == ih.OPTICAL_HISTORY_MAX_POINTS
    assert out["points"][0]["time"] == "t100"
    assert out["points"][-1]["time"] == "t1299"
    assert out["summary"]["samples"] == ih.OPTICAL_HISTORY_MAX_POINTS
