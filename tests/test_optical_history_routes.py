import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import metrics as metrics_route
from src.api.routes.metrics import router

FAKE_HISTORY = {
    "olt_name": "OLT-1",
    "onu_serial": "SERIAL-A",
    "range_key": "1mes",
    "range": {"key": "1mes", "hours": 720, "every": "1h"},
    "count": 1,
    "points": [{"time": "2026-11-05T00:00:00Z", "rx": -19.3, "tx": 2.3}],
    "summary": {
        "rx_mean": -19.3, "rx_min": -19.3, "rx_max": -19.3,
        "tx_mean": 2.3, "tx_min": 2.3, "tx_max": 2.3,
        "samples": 1,
    },
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        metrics_route,
        "get_onu_optical_history_range",
        lambda *a, **kw: dict(FAKE_HISTORY),
    )
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/metrics")
    with TestClient(app) as c:
        yield c


def test_history_ok(client):
    resp = client.get(
        "/api/v1/metrics/optical/history",
        params={
            "olt_name": "OLT-1",
            "onu_serial": "SERIAL-A",
            "range_key": "1mes",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    assert resp.json()["points"][0]["rx"] == -19.3


def test_history_range_invalido(client):
    resp = client.get(
        "/api/v1/metrics/optical/history",
        params={"olt_name": "OLT-1", "onu_serial": "SERIAL-A", "range_key": "2a"},
    )
    assert resp.status_code == 400


def test_history_parametros_vacios(client):
    resp = client.get(
        "/api/v1/metrics/optical/history",
        params={"olt_name": "   ", "onu_serial": "SERIAL-A"},
    )
    assert resp.status_code == 400


def test_history_parametros_faltantes_es_422(client):
    resp = client.get("/api/v1/metrics/optical/history")
    assert resp.status_code == 422
