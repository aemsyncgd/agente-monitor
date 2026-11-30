# tests/test_influx_client_delete.py
from src.storage.influx_client import InfluxClient


def test_delete_points_construye_predicado_y_autorizacion(monkeypatch):
    captured = {}

    class Resp:
        status_code = 204

    def fake_post(url, params=None, json=None, headers=None, timeout=None):
        captured.update(url=url, params=params, json=json, headers=headers,
                        timeout=timeout)
        return Resp()

    import requests
    monkeypatch.setattr(requests, "post", fake_post)

    c = InfluxClient("http://influx:8086", "TOKEN", "vidanet", "monitoreo")
    assert c.delete_points(
        "clientes_enriquecidos",
        'serial_onu="VIEJO" and documento="27355479"',
    ) is True
    assert captured["url"] == "http://influx:8086/api/v2/delete"
    # InfluxDB v2 lee org/bucket de la query string: en el body los ignora
    # y responde 400 "Please provide either orgID or org".
    assert captured["params"] == {"org": "vidanet", "bucket": "monitoreo"}
    assert "org" not in captured["json"]
    assert "bucket" not in captured["json"]
    assert captured["json"]["predicate"] == (
        '_measurement="clientes_enriquecidos" and '
        'serial_onu="VIEJO" and documento="27355479"'
    )
