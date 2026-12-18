"""Pruebas de reasignación de titular integrada en el ciclo de enriquecimiento.

El spec §7.7 exige confirmación en dos lecturas consecutivas: una sola señal
no basta (evita flapping por una MAC compartida). El test del brief se ajusta
a esa regla ejecutando `run()` dos veces.
"""
import json

import fakeredis
import pytest

from src.client_enricher import ClientEnricher
from src.config_ia import EnrichmentConfig
from src.redis_store import ClientStore

from .test_client_enricher import _FakeInflux, _WispCfg


SERIAL = "HWTCCC9638BA"
DOC_VIEJO = "13044862"
DOC_NUEVO = "99999999"
USER_VIEJO = "sugeinec"
USER_NUEVO = "otrouser"


class _Ficha:
    """FichaService mínimo: mapping histórico serial→usuario + store Redis."""

    def __init__(self, usuarios, store):
        self._usuarios = usuarios
        self.store = store

    def usuarios_por_serial(self):
        return dict(self._usuarios)


class _Wisp:
    """WISP que siempre devuelve el mismo cliente (el nuevo titular)."""

    def __init__(self, clientes):
        self._clientes = clientes
        self.config = _WispCfg()

    def list_clients(self):
        return list(self._clientes)


class _FakePipeline:
    def __init__(self):
        self.casos = []
        self.datos = []

    def registrar_cambio_titular(self, datos):
        self.datos.append(datos)

        class _Caso:
            causa = "cambio_titular"

        caso = _Caso()
        self.casos.append(caso)
        return caso


@pytest.fixture
def escenario(tmp_path):
    store = ClientStore(fakeredis.FakeRedis(decode_responses=True))
    store.upsert({
        "documento": DOC_VIEJO,
        "serial_onu": SERIAL,
        "usuario_pppoe": USER_VIEJO,
        "nombre": "SUGEINE COROMOTO COLMENARES LINAREZ",
        "mac": "AA:BB:CC:DD:EE:FF",
    })
    ficha = _Ficha({SERIAL: USER_VIEJO}, store)
    pipeline = _FakePipeline()
    wisp = _Wisp([{
        "documento": DOC_NUEVO,
        "serial_onu": SERIAL,
        "usuario_pppoe": USER_NUEVO,
        "nombre": "NUEVO TITULAR",
    }])
    config = EnrichmentConfig(
        enabled=True, lookback_hours=168,
        state_file=str(tmp_path / "enrichment_state.json"),
    )
    influx = _FakeInflux({})
    enr = ClientEnricher(influx, wisp, config, ficha=ficha,
                         pipeline=pipeline, store=store,
                         audit_file=str(tmp_path / "audit.jsonl"))
    return enr, store, pipeline, tmp_path


def _ciclo(enr):
    return enr.run()


def test_una_sola_lectura_no_reasigna(escenario):
    enr, store, pipeline, tmp_path = escenario

    _ciclo(enr)

    # La señal queda pendiente, pero ninguna ficha se toca todavía.
    assert store.get_ficha(DOC_VIEJO)["serial_onu"] == SERIAL
    assert store.get_ficha(DOC_NUEVO) is None
    assert pipeline.casos == []
    estado = json.loads((tmp_path / "enrichment_state.json").read_text())
    assert estado["reasignaciones_pendientes"][SERIAL]["a"] == DOC_NUEVO


def test_cambio_de_pppoe_desvincula_vieja_y_vincula_nueva(escenario):
    enr, store, pipeline, tmp_path = escenario

    _ciclo(enr)
    _ciclo(enr)

    fichas = {doc: store.get_ficha(doc) for doc in (DOC_VIEJO, DOC_NUEVO)}
    assert fichas[DOC_VIEJO]["serial_onu"] == ""
    assert fichas[DOC_VIEJO]["mac"] == ""
    assert fichas[DOC_VIEJO]["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
    assert fichas[DOC_NUEVO]["serial_onu"] == SERIAL
    assert fichas[DOC_NUEVO]["usuario_pppoe"] == USER_NUEVO
    # Un solo titular vigente para el serial: el índice ya no apunta a la vieja.
    assert store.by_serial(SERIAL) == [DOC_NUEVO]
    assert pipeline.casos[0].causa == "cambio_titular"
    assert pipeline.datos[0]["de"] == DOC_VIEJO
    assert pipeline.datos[0]["a"] == DOC_NUEVO


def test_auditoria_registra_antes_y_despues(escenario):
    enr, store, pipeline, tmp_path = escenario

    _ciclo(enr)
    _ciclo(enr)

    lineas = (tmp_path / "audit.jsonl").read_text().splitlines()
    assert len(lineas) == 1
    registro = json.loads(lineas[0])
    assert registro["serial"] == SERIAL
    assert registro["antes"]["documento"] == DOC_VIEJO
    assert registro["despues"]["documento"] == DOC_NUEVO
    assert registro["usuario_anterior"] == USER_VIEJO
    assert registro["usuario_nuevo"] == USER_NUEVO


def test_reasignacion_es_idempotente_en_ciclos_posteriores(escenario):
    enr, store, pipeline, tmp_path = escenario

    _ciclo(enr)
    _ciclo(enr)
    _ciclo(enr)

    assert len(pipeline.casos) == 1
    assert store.by_serial(SERIAL) == [DOC_NUEVO]


def test_sin_ficha_puede_reasignar(escenario):
    """Sin `ficha`/store no hay reasignación (modo legado, sin romper)."""
    config = EnrichmentConfig(enabled=True, lookback_hours=168)
    enr = ClientEnricher(_FakeInflux({}), _Wisp([]), config)

    enr.run()  # no debe lanzar
