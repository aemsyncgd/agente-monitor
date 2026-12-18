# tests/test_redis_store.py
from datetime import datetime, timezone

import fakeredis
import pytest

from src.redis_store import ClientStore

_LOS_VALUES = [1, 4, 6]


def _parse_ts(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp()


def _row(doc, **kw):
    base = {
        "documento": doc,
        "usuario_pppoe": f"user{doc}",
        "serial_onu": f"SER{doc}",
        "mac": f"aa:bb:cc:dd:{int(doc) % 100:02d}:01" if doc else "aa:bb:cc:dd:00:01",
        "nombre": f"Cliente {doc}",
        "direccion": f"Calle {doc}",
        "olt": "OLT-1",
        "nodo": "N1",
        "nap": f"NAP-{doc}",
        "zona": f"Zona-{doc}",
        "estado_onu": 3,
        "coincidencia": "serial",
        "ubicacion_descuadrada": "false",
        "telefono": f"555{doc}",
        "time": "2026-09-12T10:00:00Z",
        "pon_port": "GPON0/1",
        "pendiente": "false",
        "estado_servicio": "Activo",
        "pppoe_status": "up",
        "plan": "",
        "ip_servicio": "",
    }
    base.update(kw)
    return base


@pytest.fixture
def store():
    r = fakeredis.FakeRedis(decode_responses=True)
    return ClientStore(r)


def test_get_ficha_roundtrip(store):
    store.rebuild([_row("1", estado_onu=3)])
    ficha = store.get_ficha("1")
    assert ficha is not None
    assert ficha["documento"] == "1"
    assert ficha["nombre"] == "Cliente 1"
    assert ficha["estado_onu"] == 3
    assert store.get_ficha("noexiste") is None


def test_rebuild_resetea_fichas_viejas(store):
    store.rebuild([_row("1"), _row("2")])
    store.rebuild([_row("1")])
    assert store.get_ficha("1") is not None
    assert store.get_ficha("2") is None
    assert store.count() == 1


def test_indices_serial_mac_user(store):
    store.rebuild([_row("1"), _row("2")])
    assert store.by_serial("ser1") == ["1"]
    assert store.by_serial("SER1") == ["1"]
    assert store.by_mac("aa:bb:cc:dd:01:01") == ["1"]
    assert store.by_user("user2") == ["2"]


def test_search_por_nombre_case_insensitive(store):
    store.rebuild([_row("1", nombre="Juan Perez"), _row("2", nombre="Maria Gomez")])
    assert store.search("juan") == ["1"]
    assert store.search("PEREZ") == ["1"]
    assert store.search("gomez") == ["2"]
    assert store.search("nadie") == []


def test_search_por_documento_exacto_y_serial(store):
    store.rebuild([_row("12345678", serial_onu="OEMT-ABC"), _row("2")])
    assert store.search("12345678") == ["12345678"]
    assert store.search("oemt-abc") == ["12345678"]


def test_search_respeta_limit_y_filtros(store):
    store.rebuild([_row("1", zona="Centro"), _row("2", zona="Centro"),
                   _row("3", zona="Norte")])
    assert store.search("Cliente", limit=1) == ["1"]
    assert set(store.search("Cliente", zona="Centro")) == {"1", "2"}
    assert set(store.search("Cliente", nap="NAP-3")) == {"3"}


def test_los_filtra_estados_down(store):
    store.rebuild([_row("1", estado_onu=1), _row("2", estado_onu=3),
                   _row("3", estado_onu=4), _row("4", estado_onu=-1)])
    docs = store.los(_LOS_VALUES)
    assert sorted(docs) == ["1", "3"]


def test_group_los_por_zona(store):
    store.rebuild([_row("1", zona="A", estado_onu=1), _row("2", zona="A", estado_onu=3),
                   _row("3", zona="B", estado_onu=4)])
    grupos = store.group_los(_LOS_VALUES, by="zona")
    g = {x["clave"]: x for x in grupos}
    assert g["A"]["total"] == 2
    assert g["A"]["los"] == 1
    assert g["B"]["total"] == 1
    assert g["B"]["los"] == 1


def test_meta_reporta_construccion(store):
    antes = datetime.now(timezone.utc).timestamp() - 5
    store.rebuild([_row("1")])
    meta = store.meta()
    assert meta["count"] == 1
    assert meta["built_at"]
    assert antes <= _parse_ts(meta["built_at"]) <= datetime.now(timezone.utc).timestamp() + 5


class _FakeInflux:
    bucket = "monitoreo"

    def __init__(self, rows):
        self._rows = rows
        self.ultima_query = ""

    def query(self, flux):
        self.ultima_query = flux
        assert 'clientes_enriquecidos' in flux
        return [dict(r) for r in self._rows]


def test_rebuild_from_influx_pivota_y_almacena(store):
    fila = dict(_row("10", estado_onu=1))
    fila["time"] = "2026-09-12T10:00:00Z"
    influx = _FakeInflux([fila])
    n = store.rebuild_from_influx(influx)
    assert n == 1
    ficha = store.get_ficha("10")
    assert ficha["estado_onu"] == 1
    assert ficha["nombre"] == "Cliente 10"


def test_rebuild_sin_ventana_incluye_fila_antigua(store):
    fila = _row("13044862", serial_onu="HWTCCC9638BA",
                nombre="SUGEINE COROMOTO COLMENARES LINAREZ",
                time="2026-11-05T07:21:05Z")
    influx = _FakeInflux([fila])
    store.rebuild_from_influx(influx, hours=None)

    assert "1970-01-01T00:00:00Z" in influx.ultima_query
    ficha = store.get_ficha("13044862")
    assert ficha["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"


def test_rebuild_almacena_fichas_sin_documento_por_serial(store):
    fila = dict(_row("", serial_onu="SER-SOLO", estado_onu=1,
                     zona="Zeta", nap="NAP-Z"))
    del fila["documento"]
    del fila["usuario_pppoe"]
    del fila["mac"]
    influx = _FakeInflux([fila])
    n = store.rebuild_from_influx(influx)
    assert n == 1
    assert store.los() == ["SER-SOLO"]
    assert store.by_serial("ser-solo") == ["SER-SOLO"]
    grupos = {g["clave"]: g for g in store.group_los([1, 4, 6], by="zona")}
    assert grupos["Zeta"]["total"] == 1
    assert grupos["Zeta"]["los"] == 1

def test_rebuild_colapsa_variantes_del_mismo_serial(store):
    """Mismo serial con fila 'solo OLT' (sin doc) y fila con PII: gana la PII
    y la vacia no se escribe como ficha duplicada."""
    rico = _row("55", serial_onu="GPON001", nombre="Cliente Rico",
                coincidencia="serial")
    solo_olt = _row("", serial_onu="GPON001", nombre="",
                    coincidencia="olt_only", plan="50Mbps")
    for k in ("documento", "usuario_pppoe", "mac"):
        del solo_olt[k]
    n = store.rebuild([rico, solo_olt])
    assert n == 1
    ficha = store.get_ficha("55")
    assert ficha["nombre"] == "Cliente Rico"
    # el plan solo lo traia la variante olt-only: se rellena en la ganadora
    assert ficha["plan"] == "50Mbps"
    # sin clave serial duplicada, pero el indice la encuentra
    assert store.get_ficha("GPON001") is None
    assert store.by_serial("GPON001") == ["55"]
    assert store.search("GPON001") == ["55"]


def test_rebuild_mantiene_solo_olt_si_no_hay_pii(store):
    """Sin variante con PII, la fila serial-keyed sigue existiendo."""
    solo_olt = _row("", serial_onu="GPON002", nombre="",
                    coincidencia="olt_only")
    for k in ("documento", "usuario_pppoe", "mac"):
        del solo_olt[k]
    n = store.rebuild([solo_olt])
    assert n == 1
    assert store.get_ficha("GPON002") is not None
    assert store.by_serial("GPON002") == ["GPON002"]


def test_search_and_por_tokens_no_contiguos(store):
    """'PEREZ JUAN' encuentra 'Juan Perez Diaz' aunque no sean contiguos."""
    store.rebuild([_row("77", nombre="Juan Perez Diaz")])
    assert store.search("PEREZ JUAN") == ["77"]
    assert store.search("perez juan") == ["77"]
    assert store.search("PEREZ GOMEZ") == []


def test_collapse_no_resucita_mac_de_variante_vieja(store):
    """La MAC de una variante mas vieja no rellena la ficha ganadora.

    Escenario real: la serie con la MAC de infraestructura (40:ae:...)
    escrita antes del fix convive 168h con la serie nueva sin MAC; el
    colapso no debe devolver la MAC vieja.
    """
    infra = "40:ae:30:5e:d1:56"
    vieja = dict(_row("88", serial_onu="GPON00D450A0", mac=infra,
                      nombre="Elieser"))
    vieja["_ts"] = 1000.0
    nueva = dict(_row("88", serial_onu="GPON00D450A0", mac="",
                      nombre="Elieser"))
    nueva["_ts"] = 2000.0
    n = store.rebuild([vieja, nueva])
    assert n == 1
    ficha = store.get_ficha("88")
    assert ficha["mac"] == ""
    assert store.by_mac(infra) == []


# ---------------------------------------------------------------------------
# Recuperación histórica (script)
# ---------------------------------------------------------------------------

def _modulo_recuperacion():
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parents[1] / "scripts" / "recover_client_history.py"
    spec = importlib.util.spec_from_file_location("recover_client_history", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class _InfluxHistorico:
    bucket = "monitoreo"

    def __init__(self, filas):
        self.filas = filas
        self.ultima_query = ""

    def query(self, flux):
        self.ultima_query = flux
        return [dict(f) for f in self.filas]


def test_recover_rellena_ficha_existente_sin_borrar_datos(store):
    store.rebuild([_row("13044862", serial_onu="HWTCCC9638BA",
                        nombre="SUGEINE COROMOTO COLMENARES LINAREZ",
                        telefono="", usuario_pppoe="")])
    historico = {
        "documento": "13044862", "serial_onu": "HWTCCC9638BA",
        "nombre": "SUGEINE COROMOTO COLMENARES LINAREZ",
        "usuario_pppoe": "sugeinec", "telefono": "584244084349",
        "direccion": "Sector Ojo de Agua",
        "time": "2026-11-05T07:21:05Z",
    }
    modulo = _modulo_recuperacion()
    influx = _InfluxHistorico([historico])

    salida = modulo.recover("HWTCcc9638ba", influx=influx, store=store)

    assert "1970-01-01T00:00:00Z" in influx.ultima_query
    assert salida["usuario_pppoe"] == "sugeinec"
    ficha = store.get_ficha("13044862")
    assert ficha["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
    assert ficha["telefono"] == "584244084349"
    assert ficha["direccion"] == "Sector Ojo de Agua"
    # Idempotente: una segunda pasada no duplica fichas ni índices.
    modulo.recover("HWTCcc9638ba", influx=influx, store=store)
    assert store.count() == 1


def test_recover_carga_entorno_e_inicializa_config_manager(tmp_path, monkeypatch):
    """El script en vivo debe cargar .env.ia y levantar ConfigManager.

    Los tests anteriores inyectan influx/store falsos y no ejercitan este
    camino: en producción `get_config_manager()` lanza RuntimeError si nadie
    llamó a `init_config_manager()`, y sin `.env.ia` la credencial es vieja.
    """
    import os

    modulo = _modulo_recuperacion()

    (tmp_path / ".env.ia").write_text("WISP_API_TOKEN=del-archivo\n",
                                      encoding="utf-8")
    monkeypatch.setenv("WISP_API_TOKEN", "del-entorno")
    modulo._load_env(root=str(tmp_path))
    assert os.environ["WISP_API_TOKEN"] == "del-entorno"
    monkeypatch.delenv("WISP_API_TOKEN")
    modulo._load_env(root=str(tmp_path))
    assert os.environ["WISP_API_TOKEN"] == "del-archivo"

    import src.config_manager as cm

    anterior = cm._config_manager
    monkeypatch.setattr(cm, "_config_manager", None)
    try:
        cfg = modulo._config_manager()
        assert cfg is not None
        assert cm.get_config_manager() is cfg
    finally:
        monkeypatch.setattr(cm, "_config_manager", anterior)
