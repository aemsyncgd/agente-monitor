"""Pruebas de la ingesta de syslog al pipeline de incidencias."""
import importlib.util
import json
from pathlib import Path

import fakeredis


def _modulo():
    ruta = Path(__file__).resolve().parents[1] / "scripts" / "log_monitor.py"
    spec = importlib.util.spec_from_file_location("log_monitor_ingest", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_flush_lote_archiva_y_alimenta_casos(tmp_path, monkeypatch):
    mod = _modulo()
    monkeypatch.setattr(mod, "EVENTOS_DIR", tmp_path)
    monkeypatch.setattr(mod, "EVENTOS_FILE", tmp_path / "incidents_events.jsonl")
    monkeypatch.setattr(mod, "_ARCHIVO_MES", None)
    monkeypatch.setattr(mod, "llm_habilitado", lambda: False)
    redis_client = fakeredis.FakeRedis()
    lote = [{
        "json": json.dumps({"tag": "link down", "device_name": "OLT-1",
                            "puerto": "GPON0/5"}),
        "ts": 1000.0 + i,
        "ip": "10.0.0.1",
    } for i in range(5)]

    mod.flush_lote(redis_client, lote)

    lineas = (tmp_path / "incidents_events.jsonl").read_text().splitlines()
    assert len(lineas) == 5
    assert json.loads(lineas[0])["raw"]

    from src.incidents.store import IncidentStore
    casos = IncidentStore(redis_client).list_all(10)
    assert len(casos) == 1
    assert len(casos[0].evidencia) == 5
    assert casos[0].fuentes.get("syslog") is True
