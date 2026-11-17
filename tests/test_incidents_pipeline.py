"""Pruebas del pipeline de incidencias persistentes."""
import fakeredis
import pytest

from src.incidents.pipeline import (
    IncidentPipeline,
    correlation_key,
    normalize_event,
)
from src.incidents.store import IncidentStore


@pytest.fixture
def store():
    return IncidentStore(fakeredis.FakeRedis())


def _evento(tipo="bip8", ts=1000.0, **extra):
    raw = {"tipo": tipo, "fuente": "olt", "equipo": "OLT-SISAL-2",
           "puerto": "GPON0/5", "ts": ts}
    raw.update(extra)
    return normalize_event(raw)


def test_veinte_eventos_misma_clave_son_un_caso(store):
    p = IncidentPipeline(store)
    evs = [_evento(ts=1000 + i) for i in range(20)]

    out = p.procesar(evs)

    assert out["casos_creados"] == 1
    casos = store.list_all(10)
    assert len(casos) == 1
    assert len(casos[0].evidencia) == 20
    assert casos[0].clave == correlation_key(evs[0])


def test_evidencia_lleva_copia_del_evento(store):
    p = IncidentPipeline(store)

    p.procesar([_evento()])
    caso = store.list_all(1)[0]

    assert caso.evidencia[0]["evento"]["tipo"] == "bip8"
    assert caso.evidencia[0]["ref"]["fuente"] == "olt"
    assert caso.evidencia[0]["ts"] == 1000.0


def test_eventos_fuera_de_ventana_abren_segundo_caso(store):
    p = IncidentPipeline(store, ventana_segundos=1800)

    out = p.procesar([_evento(ts=1000.0), _evento(ts=1000.0 + 7200)])

    assert out["casos_creados"] == 2
    assert len(store.list_all(10)) == 2


def test_registrar_cambio_titular_crea_caso_info(store):
    p = IncidentPipeline(store)

    caso = p.registrar_cambio_titular({
        "serial": "HWTCCC9638BA", "de": "13044862", "a": "99999999",
        "usuario_anterior": "sugeinec", "usuario_nuevo": "otrouser",
        "ts": 1000.0, "fuentes": {"wisp": True, "historico": True},
    })

    assert caso.causa == "cambio_titular"
    assert caso.severidad == "info"
    assert len(caso.evidencia) == 2
    assert {e["evento"]["tipo"] for e in caso.evidencia} == {"cambio_titular"}
    assert store.get(caso.id) is not None
