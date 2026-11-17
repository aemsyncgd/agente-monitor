"""Pruebas de las rutas de incidencias: conteo real de casos y detalle."""
import fakeredis
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import incidents as routes
from src.incidents.store import Incident, IncidentStore


@pytest.fixture
def store():
    return IncidentStore(fakeredis.FakeRedis())


@pytest.fixture
def client(store):
    app = FastAPI()
    app.include_router(routes.router, prefix="/api/v1/incidents")
    app.dependency_overrides[routes.get_incident_store] = lambda: store
    with TestClient(app) as c:
        yield c


def _caso(caso_id, inicio, **kw):
    datos = {"id": caso_id, "inicio": float(inicio), "olt": "OLT-1",
             "fuentes": {"olt": True}}
    datos.update(kw)
    return Incident(**datos)


def test_stats_cuenta_casos_no_eventos(client, store):
    for i in range(3):
        store.save(_caso(f"INC-T{i}", 1000 + i))

    r = client.get("/api/v1/incidents/stats")

    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 3
    assert data["por_estado"]["open"] == 3
    assert data["ventana"]["desde"] <= 1000


def test_events_devuelve_la_copia_del_evento(client, store):
    store.save(_caso("INC-E1", 2000, evidencia=[{
        "tipo": "bip8", "ts": 1000.0,
        "evento": {"tipo": "bip8", "equipo": "OLT-1", "ts": 1000.0},
    }]))

    r = client.get("/api/v1/incidents/INC-E1/events")

    assert r.status_code == 200
    assert r.json()["eventos"][0]["tipo"] == "bip8"


def test_events_marca_evento_archivado_sin_copia(client, store):
    store.save(_caso("INC-E2", 3000, evidencia=[{
        "tipo": "syslog", "ts": 900.0, "ref": {"fuente": "syslog"},
    }]))

    r = client.get("/api/v1/incidents/INC-E2/events")

    assert r.status_code == 200
    assert r.json()["eventos"][0]["archivado"] is True


def test_silence_es_alias_de_mute(client, store):
    store.save(_caso("INC-S1", 4000))

    r = client.post("/api/v1/incidents/INC-S1/silence?hours=2")

    assert r.status_code == 200
    assert store.get("INC-S1").silenciada_hasta is not None
