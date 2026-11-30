# tests/test_identity_reconciler.py
import json
import time

from src.identity_reconciler import IdentityReconciler


VIEJO = "VSOL00A6971D"
NUEVO = "VSOL00A645BD"
DOC = "27355479"


def _n(v):
    return str(v or "").strip().upper()


class FakeWisp:
    def __init__(self):
        self._serial_cache = {}
        actual = {
            "documento": DOC,
            "serial_onu": NUEVO,
            "usuario_pppoe": "josehs",
            "nombre": "JOSE MIGUEL HERNANDEZ SANDOVAL",
            "estado": "activo",
        }
        self.seriales = {NUEVO: actual}
        self.docs = {DOC: actual}
        self.serial_calls = []

    def fetch_by_serial_ex(self, serial, force=False):
        serial = _n(serial)
        self.serial_calls.append((serial, force))
        return self.seriales.get(serial), True

    def fetch_by_document_ex(self, documento):
        return self.docs.get(str(documento or "").strip()), True

    def clear_serial_cache(self):
        self._serial_cache.clear()


class FakeInflux:
    def __init__(self, falla=False):
        self.bucket = "monitoreo"
        self.falla = falla
        self.last_error = "fallo simulado" if falla else None
        self.deletes = []
        self.writes = []

    def delete_points(self, measurement, predicate, **kw):
        self.deletes.append((measurement, predicate))
        return not self.falla

    def write_points(self, points, **kw):
        self.writes.extend(points)
        return 0 if self.falla else len(points)


class FakeStore:
    def __init__(self):
        self.docs = {
            DOC: {
                "documento": DOC,
                "serial_onu": VIEJO,
                "olt": "OLT-NARANJILLOS-2",
                "nodo": "NARANJILLOS",
                "pon_port": "GPON0/3",
                "nombre": "JOSE MIGUEL HERNANDEZ SANDOVAL",
                "estado_onu": 3,
            }
        }
        self.escrituras = []
        self._indices()

    def _indices(self):
        self.serial_idx = {}
        for doc, ficha in self.docs.items():
            serial = _n(ficha.get("serial_onu"))
            if serial:
                self.serial_idx.setdefault(serial, []).append(doc)

    def get_ficha(self, doc):
        ficha = self.docs.get(str(doc or "").strip())
        return dict(ficha) if ficha else None

    def by_serial(self, serial):
        return list(self.serial_idx.get(_n(serial), []))

    def upsert(self, row, permitir_vaciar=()):
        self.escrituras.append(dict(row))
        doc = str(row.get("documento") or "").strip()
        if not doc:
            return None
        fusionada = dict(self.docs.get(doc, {}))
        for k, v in row.items():
            if v in (None, "") and k not in permitir_vaciar:
                continue
            fusionada[k] = v
        self.docs[doc] = fusionada
        self._indices()
        return dict(fusionada)


class FakeClientSearch:
    def _optical_by_serial(self, serial):
        return {
            "onu_serial": NUEVO,
            "olt_name": "OLT-NARANJILLOS-2",
            "nodo": "NARANJILLOS",
            "pon_port": "GPON0/1",
            "onu_index": "1_8",
            "status": 3,
            "rx_power": -25.088,
            "time": "2026-11-30T16:13:35+00:00",
        }


def _reconciler(tmp_path, influx_falla=False, sin_titular=False):
    state = tmp_path / "enrichment_state.json"
    state.write_text(json.dumps({
        "wisp_serial_lookups": {
            VIEJO: {"ts": time.time(), "found": True},
            NUEVO: {"ts": time.time(), "found": False},
        },
        "wisp_doc_lookups": {
            DOC: {"ts": time.time(), "found": True},
        },
    }), encoding="utf-8")
    influx = FakeInflux(falla=influx_falla)
    wisp = FakeWisp()
    if sin_titular:
        wisp.seriales.clear()
        wisp.docs.clear()
    store = FakeStore()
    r = IdentityReconciler(
        wisp=wisp,
        influx=influx,
        client_search=FakeClientSearch(),
        store=store,
        state_path=str(state),
        audit_path=str(tmp_path / "audit.jsonl"),
        lock_dir=str(tmp_path),
    )
    return r, influx, store, state


def test_reconcile_borra_serie_vieja_y_reindexa(tmp_path):
    r, influx, store, state = _reconciler(tmp_path)
    res = r.reconcile(VIEJO)
    assert res["cambios"][0]["serial_antes"] == VIEJO
    assert res["cambios"][0]["serial_despues"] == NUEVO
    assert ("clientes_enriquecidos",
            f'serial_onu="{VIEJO}" and documento="{DOC}"') in influx.deletes
    assert ("wisp_clients",
            f'serial_onu="{VIEJO}" and documento="{DOC}"') in influx.deletes
    assert store.by_serial(VIEJO) == []
    assert store.by_serial(NUEVO) == [DOC]
    estado = json.loads(state.read_text(encoding="utf-8"))
    assert VIEJO not in estado["wisp_serial_lookups"]
    assert NUEVO not in estado["wisp_serial_lookups"]
    assert DOC not in estado["wisp_doc_lookups"]
    audit = json.loads((tmp_path / "audit.jsonl").read_text().splitlines()[-1])
    assert audit["action"] == "corregir_identidad_fisica"
    assert audit["parameters"]["serial_despues"] == NUEVO


def test_search_serial_404_no_devuelve_cliente_viejo(tmp_path):
    r, _, _, _ = _reconciler(tmp_path, sin_titular=True)
    res = r.reconcile(VIEJO)
    assert res["found"] is False
    assert res["ficha"]["serial_onu"] == ""
    assert res["ficha"]["olt"] == "OLT-NARANJILLOS-2"


def test_reconcile_sin_influx_no_destructivo(tmp_path):
    r, influx, store, _ = _reconciler(tmp_path, influx_falla=True)
    res = r.reconcile(DOC)
    assert res["cambios"] == []
    assert "fuentes_degradadas" in res["avisos"]
    assert influx.deletes == [] and store.escrituras == []
