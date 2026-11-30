# tests/test_influx_client_delete.py
from src.storage.influx_client import InfluxClient


def test_delete_points_construye_predicado_y_autorizacion(monkeypatch):
    captured = {}

    class Resp:
        status_code = 204

    def fake_post(url, json=None, headers=None, timeout=None):
        captured.update(url=url, json=json, headers=headers, timeout=timeout)
        return Resp()

    import requests
    monkeypatch.setattr(requests, "post", fake_post)

    c = InfluxClient("http://influx:8086", "TOKEN", "vidanet", "monitoreo")
    assert c.delete_points(
        "clientes_enriquecidos",
        'serial_onu="VIEJO" and documento="27355479"',
    ) is True
    assert captured["url"] == "http://influx:8086/api/v2/delete"
    assert captured["json"]["org"] == "vidanet"
    assert captured["json"]["bucket"] == "monitoreo"
    assert captured["json"]["predicate"] == (
        '_measurement="clientes_enriquecidos" and '
        'serial_onu="VIEJO" and documento="27355479"'
    )
