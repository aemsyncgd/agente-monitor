"""Pruebas de la política de retención declarada de incidencias (spec §6.4).

30 días en caliente (Redis); el archivo JSONL conserva 12 meses. Los casos
abiertos o reconocidos nunca se podan.
"""
import importlib.util
import json
from pathlib import Path

import fakeredis

from src.incidents.store import Incident, IncidentStore

_RAIZ = Path(__file__).resolve().parents[1]
_DIA = 86400
_AHORA = 1_800_000_000  # epoch fija y suficientemente futura para el Corte


def _modulo():
    ruta = _RAIZ / "scripts" / "incidents_retention.py"
    spec = importlib.util.spec_from_file_location("incidents_retention", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _store():
    return IncidentStore(fakeredis.FakeRedis())


def _caso(caso_id, estado="resolved", inicio=0, **kw):
    datos = {"id": caso_id, "estado": estado, "inicio": inicio,
             "olt": "OLT-1", "fuentes": {"olt": True}}
    datos.update(kw)
    return Incident(**datos)


def test_poda_archivia_resueltos_viejos_y_deja_abiertos(tmp_path):
    archivo = tmp_path / "incidents_archive.jsonl"
    store = _store()
    store.save(_caso("vieja", "resolved", _AHORA - 40 * _DIA))
    store.save(_caso("abierta", "open", _AHORA - 40 * _DIA))
    store.save(_caso("caliente", "resolved", _AHORA - 5 * _DIA))

    out = _modulo().poda(store, ahora=_AHORA, archivo=str(archivo))

    assert out["archivados"] == 1
    ids = {i.id for i in store.list_all(10)}
    assert ids == {"abierta", "caliente"}
    lineas = archivo.read_text().splitlines()
    assert len(lineas) == 1
    assert json.loads(lineas[0])["id"] == "vieja"


def test_poda_no_toca_reconocidos(tmp_path):
    archivo = tmp_path / "incidents_archive.jsonl"
    store = _store()
    store.save(_caso("reconocida", "resolved", _AHORA - 90 * _DIA,
                     reconocida=True))

    out = _modulo().poda(store, ahora=_AHORA, archivo=str(archivo))

    assert out["archivados"] == 0
    assert store.get("reconocida") is not None


def test_poda_purga_archivo_mas_allá_de_12_meses(tmp_path):
    archivo = tmp_path / "incidents_archive.jsonl"
    archivo.write_text(
        json.dumps({"id": "antigua", "inicio": _AHORA - 400 * _DIA}) + "\n" +
        json.dumps({"id": "reciente", "inicio": _AHORA - 10 * _DIA}) + "\n",
        encoding="utf-8",
    )
    store = _store()

    out = _modulo().poda(store, ahora=_AHORA, archivo=str(archivo))

    assert out["purgados_archivo"] == 1
    lineas = [json.loads(l) for l in archivo.read_text().splitlines()]
    assert [f["id"] for f in lineas] == ["reciente"]


def test_poda_devuelve_cortes_para_metricas(tmp_path):
    out = _modulo().poda(_store(), ahora=_AHORA,
                         archivo=str(tmp_path / "archivo.jsonl"))
    assert out["corte_caliente"] == _AHORA - 30 * _DIA
    assert out["corte_archivo"] == _AHORA - 365 * _DIA
    assert out["revisados"] == 0


def test_load_env_no_sobrescribe_variables_presentes(tmp_path, monkeypatch):
    import os
    from src.scheduler_cli import _load_env

    (tmp_path / ".env.ia").write_text("WISP_API_TOKEN=del-archivo\n",
                                      encoding="utf-8")
    monkeypatch.setenv("WISP_API_TOKEN", "del-entorno")
    _load_env(root=str(tmp_path))
    assert os.environ["WISP_API_TOKEN"] == "del-entorno"

    monkeypatch.delenv("WISP_API_TOKEN")
    _load_env(root=str(tmp_path))
    assert os.environ["WISP_API_TOKEN"] == "del-archivo"
