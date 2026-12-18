# tests/test_clientes_api.py
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import clientes as clientes_route
from src.api.routes.clientes import router

_ROW = {
    "documento": "12345678",
    "usuario_pppoe": "ab123456cd",
    "serial_onu": "OEMT-001",
    "mac": "aa:bb:cc:dd:ee:01",
    "nombre": "Juan Perez",
    "direccion": "Calle 1",
    "olt": "OLT-1",
    "nodo": "N1",
    "nap": "NAP-1",
    "zona": "Centro",
    "estado_onu": 3,
    "coincidencia": "serial",
    "ubicacion_descuadrada": "false",
    "telefono": "5551234",
    "time": "2026-09-09T10:00:00Z",
    "pon_port": "GPON0/5",
    "pendiente": "false",
    "estado_servicio": "Activo",
    "pppoe_status": "up",
}

_PEND_ROW = {
    "documento": "9999",
    "usuario_pppoe": "cc999999",
    "serial_onu": "OEMT-999",
    "mac": "",
    "nombre": "Yulimar Rojas",
    "direccion": "",
    "olt": "",
    "nodo": "",
    "nap": "NAP-9",
    "zona": "Norte",
    "estado_onu": -1,
    "coincidencia": "",
    "ubicacion_descuadrada": "false",
    "telefono": "",
    "time": "2026-09-09T09:00:00Z",
    "pon_port": "",
    "pendiente": "true",
    "causa": "sin_olt",
    "estado_servicio": "",
    "pppoe_status": "",
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(clientes_route, "search_clientes",
                        lambda **kw: [dict(_ROW)])
    monkeypatch.setattr(clientes_route, "get_enriched_clients",
                        lambda **kw: [dict(_ROW)])
    monkeypatch.setattr(clientes_route, "get_pending_clients",
                        lambda **kw: [dict(_PEND_ROW)])
    monkeypatch.setattr(clientes_route, "get_pending_filtered",
                        lambda **kw: [])
    monkeypatch.setattr(clientes_route, "_get_store",
                        lambda: _FakeStore([]))
    monkeypatch.setattr(clientes_route, "get_pending_by_documento",
                        lambda doc, **kw: dict(_PEND_ROW) if doc == "9999" else {})
    monkeypatch.setattr(clientes_route, "get_clientes_stats",
                        lambda **kw: {"enriquecidos": 1, "descuadrados": 0,
                                      "pendientes": 1})
    monkeypatch.setattr(clientes_route, "get_client_by_documento",
                        lambda doc, **kw: dict(_ROW) if doc == "12345678" else {})
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        yield c


def test_buscar(client):
    resp = client.get("/api/clientes/buscar", params={"q": "perez"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    # pppoe enmascarado para todos los roles (10 chars -> 6 asteriscos)
    assert data[0]["usuario_pppoe"] == "ab******cd"
    assert data[0]["pon_port"] == "GPON0/5"
    assert data[0]["pendiente"] is False
    assert data[0]["estado_servicio"] == "Activo"


def test_buscar_incluye_pendientes(monkeypatch):
    monkeypatch.setattr(clientes_route, "search_clientes",
                        lambda **kw: [dict(_ROW), dict(_PEND_ROW)])
    monkeypatch.setattr(clientes_route, "_get_store",
                        lambda: _FakeStore([]))
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.get("/api/clientes/buscar", params={"q": "rojas"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        pend = [d for d in data if d["pendiente"]]
        assert len(pend) == 1
        assert pend[0]["documento"] == "9999"
        assert pend[0]["estado_onu"] == -1
        assert pend[0]["usuario_pppoe"] == "cc****99"


def test_buscar_requiere_q(client):
    resp = client.get("/api/clientes/buscar", params={"q": ""})
    assert resp.status_code == 422


def test_ficha_encontrado(client):
    resp = client.get("/api/clientes/12345678")
    assert resp.status_code == 200
    data = resp.json()
    assert data["documento"] == "12345678"
    assert data["usuario_pppoe"] == "ab******cd"
    assert data["pon_port"] == "GPON0/5"
    assert data.get("pendiente") is False


def test_ficha_pendiente_fallback(client):
    resp = client.get("/api/clientes/9999")
    assert resp.status_code == 200
    data = resp.json()
    assert data["documento"] == "9999"
    assert data["pendiente"] is True
    assert data["estado_onu"] == -1
    assert data["causa"] == "sin_olt"


def test_ficha_no_encontrado(client):
    resp = client.get("/api/clientes/00000000")
    assert resp.status_code == 404


def test_stats(client):
    resp = client.get("/api/clientes/stats")
    assert resp.status_code == 200
    assert resp.json() == {"enriquecidos": 1, "descuadrados": 0, "pendientes": 1}


def test_pendientes(client):
    resp = client.get("/api/clientes/pendientes")
    assert resp.status_code == 200
    data = resp.json()
    assert data[0]["cause"] == "sin_olt"
    assert data[0]["documento"] == "9999"


def test_listar_filtros(client):
    resp = client.get("/api/clientes", params={"nap": "NAP-1"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_buscar_primero_redis(monkeypatch):
    """buscar sirve desde el ClientStore sin tocar Influx."""
    store = _FakeStore([dict(_ROW), dict(_ROW, documento="555",
                                         nombre="Ana Lopez", nap="NAP-9")])
    monkeypatch.setattr(clientes_route, "_get_store", lambda: store)
    monkeypatch.setattr(clientes_route, "search_clientes",
                        lambda **kw: (_ for _ in ()).throw(
                            AssertionError("no debe caer a Influx")))
    monkeypatch.setattr(clientes_route, "get_pending_filtered",
                        lambda **kw: [])
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.get("/api/clientes/buscar", params={"q": "perez"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["documento"] == "12345678"
    assert data[0]["nombre"] == "Juan Perez"


def test_buscar_store_agrega_pendientes(monkeypatch):
    store = _FakeStore([dict(_ROW)])
    pend = dict(_PEND_ROW)
    monkeypatch.setattr(clientes_route, "_get_store", lambda: store)
    monkeypatch.setattr(clientes_route, "search_clientes",
                        lambda **kw: (_ for _ in ()).throw(
                            AssertionError("no debe caer a Influx")))
    monkeypatch.setattr(clientes_route, "get_pending_filtered",
                        lambda **kw: [dict(pend)])
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.get("/api/clientes/buscar", params={"q": "e"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert [d["documento"] for d in data] == ["12345678", "9999"]
    assert data[1]["pendiente"] is True


def test_buscar_redis_cae_a_influx_si_redis_caido(monkeypatch):
    def _down():
        raise ConnectionError("redis caido")
    monkeypatch.setattr(clientes_route, "_get_store", _down)
    monkeypatch.setattr(clientes_route, "search_clientes",
                        lambda **kw: [dict(_ROW)])
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.get("/api/clientes/buscar", params={"q": "perez"})
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_listar_primero_redis(monkeypatch):
    store = _FakeStore([
        dict(_ROW, documento="12345678"),
        dict(_ROW, documento="555", nombre="Ana Lopez",
             olt="OLT-2", nap="NAP-2"),
    ])
    monkeypatch.setattr(clientes_route, "_get_store", lambda: store)
    monkeypatch.setattr(clientes_route, "get_enriched_clients",
                        lambda **kw: (_ for _ in ()).throw(
                            AssertionError("no debe caer a Influx")))
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.get("/api/clientes")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert [d["olt"] for d in data] == ["OLT-1", "OLT-2"]


def test_mask_pppoe_short():
    assert clientes_route._mask_pppoe("ab") == "ab"
    assert clientes_route._mask_pppoe("abcdef") == "ab**ef"


def test_mask_keep_2():
    assert clientes_route._mask("5551234") == "*****34"
    assert clientes_route._mask("") == ""
    assert clientes_route._mask("12") == "**"


def test_viewer_oculta_documento_telefono(monkeypatch):
    rows = [dict(_ROW)]
    monkeypatch.setattr(clientes_route, "get_enriched_clients", lambda **kw: rows)
    app = FastAPI()

    class FakeRequest:
        state = type("S", (), {"role": "viewer"})()

    app.include_router(router)

    # Simular request con rol viewer a traves del state de la aplicacion
    from src.api.auth import AuthMiddleware

    app.add_middleware(AuthMiddleware)
    with TestClient(app) as c:
        # middleware resetea role a admin (sin API_KEY) -> probar _apply_masking directo
        pass
    out = clientes_route._apply_masking(dict(_ROW), "viewer")
    assert out["documento"] == "******78"
    assert out["telefono"] == "*****34"
    admin_out = clientes_route._apply_masking(dict(_ROW), "admin")
    assert admin_out["documento"] == "12345678"
    assert admin_out["telefono"] == "5551234"


def test_admin_ve_pppoe_completo_y_clave():
    row = dict(_ROW)
    row["clave_pppoe"] = "mipass123"
    out = clientes_route._apply_masking(row, "admin")
    assert out["usuario_pppoe"] == "ab123456cd"
    assert out["clave_pppoe"] == "mipass123"


def test_viewer_ve_pppoe_enmascarado_sin_clave():
    row = dict(_ROW)
    row["clave_pppoe"] = "mipass123"
    out = clientes_route._apply_masking(row, "viewer")
    assert out["usuario_pppoe"] == "ab******cd"
    assert out["clave_pppoe"] == ""


def test_operator_ve_pppoe_enmascarado_sin_clave():
    row = dict(_ROW)
    row["clave_pppoe"] = "mipass123"
    out = clientes_route._apply_masking(row, "operator")
    assert out["usuario_pppoe"] == "ab******cd"
    assert out["clave_pppoe"] == ""


# === Fase 1.5: endpoints vitales (WISP+Influx vía ClientSearchService) ===

_FICHA_VITAL = {
    "documento": "V-5384589",
    "nombre": "MARIA GRACIELA GASTELLO DE HERNANDEZ",
    "direccion": "Sector El Toco casa nro 84-A",
    "telefono": "0412-1234567",
    "usuario_pppoe": "MARIAGG",
    "serial_onu": "GPON00F58B52",
    "mac": "aa:bb:cc:dd:ee:01",
    "nap": "I01313",
    "zona": "Guacara",
    "estado_onu": 3,
    "rx_power": -18.5,
}

_GRUPO_RES = {
    "scope": "OLT OLT-SISAL-2 · PON GPON0/2",
    "total": 2,
    "afectados": [
        {"serial_onu": "GPON00A1", "nombre": "Cliente Uno",
         "direccion": "Calle 1", "telefono": "0411", "documento": "V-1",
         "estado_onu": 1, "rx_power": -30.0},
    ],
    "offline": 1, "loss": 1, "low_power": 1,
    "distribucion_estados": {"estado_1": 1, "estado_3": 1},
    "fichas": [], "truncado": False,
}


class _FakeClientSearch:
    def find(self, **kw):
        if kw.get("serial") == "GPON00F58B52":
            return {"found": True, "ficha": dict(_FICHA_VITAL)}
        if kw.get("nombre") == "MARIA":
            return {"found": True, "ficha": dict(_FICHA_VITAL)}
        return {"found": False, "ficha": None}

    def group_analysis(self, **kw):
        return {k: (list(v) if isinstance(v, list) else v)
                for k, v in _GRUPO_RES.items()}


def _app_con_vital(monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearch())
    app = FastAPI()
    app.include_router(router)
    return app


def test_vital_por_serial(monkeypatch):
    app = _app_con_vital(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital",
                      json={"serial": "GPON00F58B52"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["found"] is True
        assert data["ficha"]["nombre"] == "MARIA GRACIELA GASTELLO DE HERNANDEZ"
        assert data["ficha"]["usuario_pppoe"] == "MA***GG"


def test_vital_por_nombre(monkeypatch):
    app = _app_con_vital(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital", json={"nombre": "MARIA"})
        assert resp.status_code == 200
        assert resp.json()["ficha"]["serial_onu"] == "GPON00F58B52"


def test_vital_no_encontrado(monkeypatch):
    app = _app_con_vital(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital", json={"serial": "NOEXISTE1"})
        assert resp.status_code == 404


class _FakeClientSearchMacAmbigua(_FakeClientSearch):
    def find(self, **kw):
        if kw.get("mac"):
            return {"found": False, "ficha": None,
                    "motivo": "mac_ambigua", "candidatos": 746}
        return super().find(**kw)


class _FakeClientSearchMacDegradada(_FakeClientSearch):
    def find(self, **kw):
        if kw.get("mac"):
            return {"found": True, "ficha": dict(_FICHA_VITAL),
                    "advertencia": "sin_credencial"}
        return super().find(**kw)


def test_vital_mac_ambigua_devuelve_motivo(monkeypatch):
    """Una MAC de la FDB no puede resolverse a un cliente arbitrario."""
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearchMacAmbigua())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital",
                      json={"mac": "94:FF:61:4B:4E:45"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["found"] is False
        assert data["motivo"] == "mac_ambigua"
        assert data["candidatos"] == 746


def test_vital_mac_fdb_marca_sin_credencial(monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearchMacDegradada())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital",
                      json={"mac": "94:FF:61:4B:4E:45"})
        assert resp.status_code == 200
        assert resp.json()["advertencia"] == "sin_credencial"


class FakeServiceConFichaRich:
    def get(self, **kw):
        return {
            "found": True,
            "ficha": {
                "documento": "13044862",
                "nombre": "SUGEINE COROMOTO COLMENARES LINAREZ",
                "usuario_pppoe": "sugeinec",
                "_procedencia": {"nombre": "historico"},
            },
            "fuentes": {"wisp": "sin_datos", "historico": "ok"},
        }


def test_vital_devuelve_ficha_historica_cuando_wisp_cae(client, monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearch())
    monkeypatch.setattr(clientes_route, "_get_ficha_service",
                        lambda: FakeServiceConFichaRich())

    r = client.post("/api/clientes/vital", json={"serial": "HWTCcc9638ba"})

    assert r.status_code == 200
    assert r.json()["ficha"]["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"


# === Búsqueda multi-cliente (find_many) ===

_BATCH_RES = {
    "results": [
        {"query": "GPON00F58B52", "found": True,
         "ficha": dict(_FICHA_VITAL),
         "historico_30d": {"dias_ventana": 30, "muestras_offline": 2,
                           "dias_offline": 1, "ultimo_down": "2026-09-22T18:00"},
         "infraestructura": [{"name": "OLT-SISAL-2", "ip": "10.0.0.2",
                               "type": "olt", "estado_ping": "up",
                               "ultima_medicion": "2026-09-22T12:00"}]},
        {"query": "NOEXISTE1", "found": False, "ficha": None,
         "historico_30d": {}, "infraestructura": []},
    ],
    "total": 2, "found": 1, "truncated": False,
}


class _FakeBatchSearch(_FakeClientSearch):
    def find_many(self, queries, include_history=True, include_infra=True):
        res = {k: (list(v) if isinstance(v, list) else v)
               for k, v in _BATCH_RES.items()}
        res["results"] = [dict(r) for r in _BATCH_RES["results"]]
        return res


def _app_con_batch(monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeBatchSearch())
    app = FastAPI()
    app.include_router(router)
    return app


def _app_con_viewer():
    """Simula el rol viewer sin API key: el middleware ya no distingue claves."""
    from starlette.middleware.base import BaseHTTPMiddleware

    class ViewerRoleMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            request.state.role = "viewer"
            return await call_next(request)

    app = FastAPI()
    app.include_router(router)
    app.add_middleware(ViewerRoleMiddleware)
    return app


def test_vital_batch_devuelve_multiples(monkeypatch):
    app = _app_con_batch(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["GPON00F58B52", "NOEXISTE1"]})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert data["found"] == 1
        assert data["results"][0]["ficha"]["serial_onu"] == "GPON00F58B52"
        assert data["results"][0]["ficha"]["estado_olt"] == "Online (3)"
        assert data["results"][0]["historico_30d"]["muestras_offline"] == 2
        assert data["results"][0]["infraestructura"][0]["name"] == "OLT-SISAL-2"
        assert data["results"][1]["found"] is False


class _SinReconciliacion:
    def reconcile(self, q):
        return None


def test_vital_batch_expone_estado_olt_sin_sobrescribir_estado_servicio(monkeypatch):
    """El estado OLT se publica junto al estado administrativo de WISP."""
    search = _FakeBatchSearch()
    search.find_many = lambda queries, **kw: {
        "results": [{"query": "GPON00F58B52", "found": True,
                     "ficha": dict(_FICHA_VITAL, estado_onu=6,
                                   estado_servicio="activo")}],
        "total": 1, "found": 1, "truncated": False,
    }
    monkeypatch.setattr(clientes_route, "_get_client_search", lambda: search)
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _SinReconciliacion())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["GPON00F58B52"]})

    ficha = resp.json()["results"][0]["ficha"]
    assert ficha["estado_olt"] == "Offline (6)"
    assert ficha["estado_servicio"] == "activo"


def test_vital_batch_calcula_estado_olt_sobre_la_ficha_reconciliada(monkeypatch):
    """Si el reconciliador sustituye la ficha, manda el estado de la final."""
    class _ReconciliaConOtroEstado:
        def reconcile(self, q):
            return {"found": True,
                    "ficha": dict(_FICHA_VITAL, estado_onu=4,
                                  estado_servicio="activo")}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeBatchSearch())
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _ReconciliaConOtroEstado())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["GPON00F58B52"]})

    ficha = resp.json()["results"][0]["ficha"]
    assert ficha["estado_onu"] == 4
    assert ficha["estado_olt"] == "DyingGasp (4)"


def test_vital_sin_codigo_olt_no_publica_estado_olt(monkeypatch):
    """estado_onu = -1 significa ausencia de dato, no un estado OLT."""
    class _BuscaSinEstadoOlt(_FakeClientSearch):
        def find(self, **kw):
            return {"found": True,
                    "ficha": dict(_FICHA_VITAL, estado_onu=-1,
                                  estado_servicio="activo")}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _BuscaSinEstadoOlt())
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _SinReconciliacion())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital",
                      json={"serial": "GPON00F58B52"})

    ficha = resp.json()["ficha"]
    assert "estado_olt" not in ficha
    assert ficha["estado_servicio"] == "activo"


def test_vital_expone_estado_olt_y_conserva_estado_servicio(monkeypatch):
    """La ruta individual publica el mismo dato que el batch."""
    class _BuscaConEstadoOlt(_FakeClientSearch):
        def find(self, **kw):
            return {"found": True,
                    "ficha": dict(_FICHA_VITAL, estado_onu=4,
                                  estado_servicio="activo")}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _BuscaConEstadoOlt())
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _SinReconciliacion())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital",
                      json={"serial": "GPON00F58B52"})

    ficha = resp.json()["ficha"]
    assert ficha["estado_olt"] == "DyingGasp (4)"
    assert ficha["estado_servicio"] == "activo"


def test_vital_batch_enriquece_ficha_sin_nombre_sin_canonico(monkeypatch):
    """Una ficha OLT-only también se enmascara y recibe su estado OLT."""
    class _BuscaSinIdentidad:
        def find_many(self, queries, **kw):
            return {"results": [
                {"query": "GPON00F58B52", "found": True,
                 "ficha": {k: v for k, v in _FICHA_VITAL.items()
                           if k != "nombre"} | {"estado_onu": 4,
                                                "estado_servicio": "activo"}},
            ], "total": 1, "found": 1, "truncated": False}

    class _LectorSinFicha:
        def get(self, **kw):
            return {"found": False, "ficha": None}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _BuscaSinIdentidad())
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _SinReconciliacion())
    monkeypatch.setattr(clientes_route, "_get_ficha_service",
                        lambda: _LectorSinFicha())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["GPON00F58B52"]})

    ficha = resp.json()["results"][0]["ficha"]
    assert ficha["estado_olt"] == "DyingGasp (4)"
    assert ficha["estado_servicio"] == "activo"
    assert ficha["usuario_pppoe"] == "MA***GG"


def test_vital_batch_enriquece_ficha_del_lector_canonico(monkeypatch):
    """Un ciclo OLT-only sin ficha previa toma la del lector y su estado."""
    class _BuscaVacia:
        def find_many(self, queries, **kw):
            return {"results": [
                {"query": "GPON00F58B52", "found": True, "ficha": None},
            ], "total": 1, "found": 1, "truncated": False}

    class _LectorConFicha:
        def get(self, **kw):
            return {"found": True,
                    "ficha": dict(_FICHA_VITAL, estado_onu=3)}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _BuscaVacia())
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _SinReconciliacion())
    monkeypatch.setattr(clientes_route, "_get_ficha_service",
                        lambda: _LectorConFicha())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["GPON00F58B52"]})

    ficha = resp.json()["results"][0]["ficha"]
    assert ficha["nombre"] == "MARIA GRACIELA GASTELLO DE HERNANDEZ"
    assert ficha["estado_olt"] == "Online (3)"


def test_vital_batch_cada_resultado_tiene_su_propio_estado_olt(monkeypatch):
    """En una búsqueda múltiple no se comparte el estado entre clientes."""
    class _BuscaDosEstados:
        def find_many(self, queries, **kw):
            return {"results": [
                {"query": "A", "found": True,
                 "ficha": dict(_FICHA_VITAL, estado_onu=3, nombre="Cliente A")},
                {"query": "B", "found": True,
                 "ficha": dict(_FICHA_VITAL, estado_onu=1, nombre="Cliente B",
                               serial_onu="GPON00F58B53")},
            ], "total": 2, "found": 2, "truncated": False}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _BuscaDosEstados())
    monkeypatch.setattr(clientes_route, "_get_reconciler",
                        lambda: _SinReconciliacion())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["A", "B"]})

    fichas = [r["ficha"] for r in resp.json()["results"]]
    assert [f["estado_olt"] for f in fichas] == ["Online (3)", "LOS (1)"]


def test_busqueda_vital_reconsulta_y_devuelve_serial_actual(monkeypatch):
    from src.identity_reconciler import IdentityReconciler

    viejo, nuevo = "VSOL00A6971D", "VSOL00A645BD"
    batch = {
        "results": [{
            "query": viejo, "found": True,
            "ficha": dict(_FICHA_VITAL, serial_onu=viejo),
            "historico_30d": {"dias_ventana": 30, "muestras_offline": 2},
            "infraestructura": [],
        }],
        "total": 1, "found": 1, "truncated": False,
    }

    class _FakeBatchSearch(_FakeClientSearch):
        def find_many(self, queries, **kw):
            return {"results": [dict(r) for r in batch["results"]],
                    "total": 1, "found": 1, "truncated": False}

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeBatchSearch())
    monkeypatch.setattr(IdentityReconciler, "reconcile", lambda self, q: {
        "ficha": dict(_FICHA_VITAL, serial_onu=nuevo),
        "found": True, "cambios": [], "avisos": [],
    })
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch", json={"queries": [viejo]})
    assert resp.status_code == 200
    data = resp.json()
    assert data["results"][0]["ficha"]["serial_onu"] == nuevo
    assert data["results"][0]["historico_30d"]["muestras_offline"] == 2


def test_vital_batch_conserva_mac_al_reconciliar(monkeypatch):
    """El reconciliador sólo resuelve identidad: no debe borrar la MAC que
    client_search calculó desde la FDB de la OLT."""
    from src.identity_reconciler import IdentityReconciler

    serial = "VSOL00C7C698"

    class _Batch(_FakeClientSearch):
        def find_many(self, queries, **kw):
            return {
                "results": [{
                    "query": serial, "found": True,
                    "ficha": dict(_FICHA_VITAL, serial_onu=serial,
                                  mac="1c:ef:03:c7:c6:99"),
                    "historico_30d": {}, "infraestructura": [],
                }],
                "total": 1, "found": 1, "truncated": False,
            }

    sin_mac = {k: v for k, v in _FICHA_VITAL.items() if k != "mac"}
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _Batch())
    monkeypatch.setattr(IdentityReconciler, "reconcile", lambda self, q: {
        "ficha": dict(sin_mac, serial_onu=serial),
        "found": True, "cambios": [], "avisos": [],
    })
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        data = c.post("/api/clientes/vital/batch",
                      json={"queries": [serial]}).json()
    assert data["results"][0]["ficha"]["mac"] == "1c:ef:03:c7:c6:99"


def test_vital_conserva_mac_al_reconciliar(monkeypatch):
    """Misma garantía en la ficha individual (serial -> MAC de la FDB)."""
    from src.identity_reconciler import IdentityReconciler

    sin_mac = {k: v for k, v in _FICHA_VITAL.items() if k != "mac"}
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearch())
    monkeypatch.setattr(IdentityReconciler, "reconcile", lambda self, q: {
        "ficha": dict(sin_mac),
        "found": True, "cambios": [], "avisos": [],
    })
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        data = c.post("/api/clientes/vital",
                      json={"serial": "GPON00F58B52"}).json()
    assert data["ficha"]["mac"] == "aa:bb:cc:dd:ee:01"


def test_busqueda_vital_degradada_conserva_resultado_y_aviso(monkeypatch):
    from src.identity_reconciler import IdentityReconciler

    def _falla(self, q):
        raise RuntimeError("Influx caido")

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearch())
    monkeypatch.setattr(IdentityReconciler, "reconcile", _falla)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital", json={"serial": "GPON00F58B52"})
    assert resp.status_code == 200
    assert resp.json()["ficha"]["serial_onu"] == "GPON00F58B52"
    assert "fuentes_degradadas" in resp.json()["avisos"]


def test_vital_batch_completa_identidad_de_serial_vsol(monkeypatch):
    """Un serial VSOL sin identidad en find_many se completa por serial.

    Regresión 2026-11-17: `_kw_desde_query` no reconocía el prefijo VSOL y el
    lector canónico recibía `nombre=`, así que WISP/histórico nunca aportaban
    la identidad y el modal mostraba guiones pese a tener telemetría.
    """
    class _BatchTelemetria:
        def find_many(self, queries, include_history=True, include_infra=True):
            return {
                "results": [{
                    "query": "VSOL00BA2C86", "found": True,
                    "ficha": {
                        "serial_onu": "VSOL00BA2C86",
                        "olt": "CIUDAD-ALIANZA-1",
                        "pon_port": "GPON0/1",
                        "onu_model": "D501",
                        "estado_onu": 3,
                        "rx_power": -20.65,
                        "nombre": "", "documento": "",
                        "usuario_pppoe": "", "direccion": "",
                    },
                    "historico_30d": {"dias_ventana": 30},
                    "infraestructura": [],
                }],
                "total": 1, "found": 1, "truncated": False,
            }

    vistos = {}

    class _LectorPorSerial:
        def get(self, **kw):
            vistos.update(kw)
            if kw.get("serial") != "VSOL00BA2C86":
                return {"found": False, "ficha": {}}
            return {
                "found": True,
                "ficha": {
                    "serial_onu": "VSOL00BA2C86",
                    "nombre": "MACRINO ALEXANDER MARTINEZ SALAS",
                    "documento": "14887310",
                    "usuario_pppoe": "vn14887310-1",
                    "direccion": "Calle Falsa 123",
                },
                "fuentes": {"wisp": "ok"},
            }

    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _BatchTelemetria())
    monkeypatch.setattr(clientes_route, "_get_ficha_service",
                        lambda: _LectorPorSerial())
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["VSOL00BA2C86"]})

    assert resp.status_code == 200
    assert vistos.get("serial") == "VSOL00BA2C86"
    ficha = resp.json()["results"][0]["ficha"]
    assert ficha["nombre"] == "MACRINO ALEXANDER MARTINEZ SALAS"
    assert ficha["documento"] == "14887310"
    assert ficha["olt"] == "CIUDAD-ALIANZA-1"  # la telemetría se conserva


def test_vital_batch_acepta_lista_plana(monkeypatch):
    app = _app_con_batch(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json=["GPON00F58B52", "NOEXISTE1"])
        assert resp.status_code == 200
        assert resp.json()["total"] == 2


def test_vital_batch_requiere_queries(monkeypatch):
    app = _app_con_batch(monkeypatch)
    with TestClient(app) as c:
        assert c.post("/api/clientes/vital/batch", json={}).status_code == 400
        assert c.post("/api/clientes/vital/batch",
                      json={"queries": []}).status_code == 400
        assert c.post("/api/clientes/vital/batch",
                      json={"queries": ["  "]}).status_code == 400


def test_vital_batch_enmascara_viewer(monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeBatchSearch())
    app = _app_con_viewer()
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital/batch",
                      json={"queries": ["GPON00F58B52", "NOEXISTE1"]})
        assert resp.status_code == 200
        ficha = resp.json()["results"][0]["ficha"]
        assert ficha["usuario_pppoe"] == "MA***GG"


def test_vital_requiere_parametro(monkeypatch):
    app = _app_con_vital(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/vital", json={})
        assert resp.status_code == 400


def test_grupo_analizar(monkeypatch):
    app = _app_con_vital(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/grupo/analizar",
                      json={"olt_name": "OLT-SISAL-2", "pon_port": "GPON0/2"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert data["loss"] == 1
        assert data["afectados"][0]["direccion"] == "Calle 1"


def test_grupo_analizar_enmascara_viewer(monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_client_search",
                        lambda: _FakeClientSearch())
    app = _app_con_viewer()
    with TestClient(app) as c:
        resp = c.post("/api/clientes/grupo/analizar",
                      json={"serials": ["GPON00A1"]})
        assert resp.status_code == 200
        af = resp.json()["afectados"][0]
        assert af["documento"] == "*-1"       # _mask keep=2
        assert af["telefono"] == "**11"       # _mask keep=2


def test_grupo_analizar_require_entrada(monkeypatch):
    app = _app_con_vital(monkeypatch)
    with TestClient(app) as c:
        resp = c.post("/api/clientes/grupo/analizar", json={})
        assert resp.status_code == 400


# === Fase 2: cache Redis (ClientStore) ===

class _FakeStore:
    def __init__(self, fichas):
        self._por_doc = {f["documento"]: dict(f) for f in fichas}

    def count(self):
        return len(self._por_doc)

    def search(self, q, limit=25, nap=None, zona=None, olt=None):
        needle = (q or "").strip().lower()
        out = []
        for f in self._por_doc.values():
            if nap and str(f.get("nap") or "").lower() != str(nap).lower():
                continue
            if zona and str(f.get("zona") or "").lower() != str(zona).lower():
                continue
            if olt and str(f.get("olt") or "").lower() != str(olt).lower():
                continue
            if needle:
                hay = " ".join(str(f.get(k) or "") for k in (
                    "nombre", "documento", "usuario_pppoe", "serial_onu",
                    "mac", "nap", "zona", "direccion")).lower()
                if needle not in hay:
                    continue
            out.append(f["documento"])
            if len(out) >= limit:
                break
        return out

    def get_ficha(self, doc):
        return self._por_doc.get(doc)

    def get_fichas(self, docs):
        return [self._por_doc[d] for d in docs if d in self._por_doc]

    def los(self, estados):
        return [d for d, f in self._por_doc.items()
                if f.get("estado_onu") in set(estados)]

    def group_los(self, estados, by="zona"):
        acc = {}
        for d, f in self._por_doc.items():
            k = f.get(by) or "(sin asignar)"
            g = acc.setdefault(k, {"clave": k, "total": 0, "los": 0})
            g["total"] += 1
            if f.get("estado_onu") in set(estados):
                g["los"] += 1
        return list(acc.values())


@pytest.fixture
def redis_client(monkeypatch):
    rows = [dict(_ROW, documento="12345678"),
            dict(_ROW, documento="555", nombre="Ana Los", estado_onu=1,
                 zona="Centro", nap="NAP-1")]
    store = _FakeStore(rows)
    monkeypatch.setattr(clientes_route, "_get_store", lambda: store)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        yield c


def test_ficha_usa_redis_primero(redis_client):
    resp = redis_client.get("/api/clientes/12345678")
    assert resp.status_code == 200
    assert resp.json()["documento"] == "12345678"


def test_ficha_cae_a_influx_si_redis_vacia(monkeypatch):
    monkeypatch.setattr(clientes_route, "_get_store",
                        lambda: _FakeStore([]))
    monkeypatch.setattr(clientes_route, "get_client_by_documento",
                        lambda doc, **kw: dict(_ROW) if doc == "12345678" else {})
    monkeypatch.setattr(clientes_route, "get_pending_by_documento",
                        lambda doc, **kw: {})
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        resp = c.get("/api/clientes/12345678")
    assert resp.status_code == 200
    assert resp.json()["documento"] == "12345678"


def test_los_lista_clientes_en_loss(redis_client):
    resp = redis_client.get("/api/clientes/los")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["documento"] == "555"
    assert data[0]["estado_onu"] == 1


def test_grupo_agrega_totales_y_los(redis_client):
    resp = redis_client.get("/api/clientes/grupo", params={"by": "zona"})
    assert resp.status_code == 200
    data = resp.json()
    grupo = [g for g in data if g["clave"] == "Centro"][0]
    assert grupo["total"] == 2
    assert grupo["los"] == 1


def test_bulk_devuelve_fichas(redis_client):
    resp = redis_client.post("/api/clientes/bulk",
                             json={"documentos": ["12345678", "555"]})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert {d["documento"] for d in data} == {"12345678", "555"}