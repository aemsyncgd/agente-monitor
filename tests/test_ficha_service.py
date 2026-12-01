"""Pruebas del lector canónico de ficha de cliente."""
from src.ficha_service import FichaService
from src.source_health import SourceHealth


class FakeInflux:
    def __init__(self):
        self.ultima_query = ""

    def query(self, flux):
        self.ultima_query = flux
        assert "1970-01-01T00:00:00Z" in flux  # sin ventana de 168 h
        return [{
            "_field": "nombre",
            "_value": "SUGEINE COROMOTO COLMENARES LINAREZ",
            "serial_onu": "HWTCCC9638BA",
            "documento": "13044862",
            "usuario_pppoe": "sugeinec",
            "_time": "2026-11-05T07:21:05Z",
        }]


def test_historico_gana_cuando_wisp_falla():
    class WispFalla:
        health = SourceHealth("czwisp")

        def fetch_by_serial(self, s):
            return None

    svc = FichaService(FakeInflux(), WispFalla())
    r = svc.get(serial="HWTCcc9638ba")

    assert r["found"] is True
    assert r["ficha"]["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
    assert r["ficha"]["_procedencia"]["nombre"] == "historico"
    assert r["ficha"]["_actualizado"]["nombre"] > 0
    assert r["ficha"]["documento"] == "13044862"
    assert r["fuentes"]["wisp"] == "sin_datos"
    assert r["fuentes"]["historico"] == "ok"


def test_historico_y_usuarios_estan_acotados_con_last():
    """El historico sin ventana debe traer solo el ultimo valor por serie.

    Sin `|> last()`, un `range(start: 1970)` materializa millones de filas en
    Python (pico de 7 GB que OOM-killeo al scheduler). Es la misma acotacion
    que ya aplica `client_enricher._load_rows`.
    """
    influx = FakeInflux()

    class WispFalla:
        health = SourceHealth("czwisp")

        def fetch_by_serial(self, s):
            return None

    FichaService(influx, WispFalla()).get(serial="HWTCcc9638ba")
    assert "1970-01-01T00:00:00Z" in influx.ultima_query
    assert "|> last()" in influx.ultima_query

    influx.ultima_query = ""
    FichaService(influx, WispFalla()).usuarios_por_serial()
    assert "1970-01-01T00:00:00Z" in influx.ultima_query
    assert "|> last()" in influx.ultima_query


def test_estado_wisp_se_expone_como_estado_servicio():
    """WISP aporta `estado`; la UI lee `estado_servicio`. Sin el alias, el
    modal mostraba "—" aunque la fuente dijera "activo"."""

    class InfluxVacio:
        def query(self, flux):
            return []

    class WispActivo:
        health = SourceHealth("czwisp")

        def fetch_by_serial(self, s):
            return {"nombre": "Cliente", "documento": "1",
                    "serial_onu": s, "estado": "activo",
                    "usuario_pppoe": "cliente1"}

    f = FichaService(InfluxVacio(), WispActivo()).get(
        serial="VSOL00BA2C86")["ficha"]

    assert f["estado"] == "activo"
    assert f["estado_servicio"] == "activo"
    assert f["_procedencia"]["estado_servicio"] == "wisp"
