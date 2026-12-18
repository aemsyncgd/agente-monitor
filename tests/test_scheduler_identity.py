# tests/test_scheduler_identity.py
"""Refresco de identidad: job each 5 min, sóLO seriales con cambio reciente."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import src.redis_store as redis_store_module
import src.scheduler as scheduler_module
from src.scheduler import WispScheduler


class _StubJobScheduler:
    def __init__(self):
        self.jobs = {}

    def add_job(self, func, trigger, id=None, replace_existing=False, **kwargs):
        self.jobs[id] = SimpleNamespace(id=id, trigger=trigger, func=func)

    def get_jobs(self):
        return list(self.jobs.values())


class _FakeInflux:
    bucket = "monitoreo"

    def __init__(self, seriales=()):
        self.seriales = list(seriales)
        self.queries = []

    def query(self, flux):
        self.queries.append(flux)
        return [{"serial_onu": s} for s in self.seriales]


class _FakeReconciler:
    def __init__(self, cambios_por_serial=None):
        self.influx = _FakeInflux(cambios_por_serial or {})
        self.calls = []
        self.cambios_por_serial = cambios_por_serial or {}

    def reconcile(self, serial):
        self.calls.append(serial)
        cambios = self.cambios_por_serial.get(serial, [])
        return {"ficha": None, "found": bool(cambios),
                "cambios": cambios, "avisos": []}


class _FakeStore:
    def __init__(self):
        self.rebuilds = []

    def rebuild_from_influx(self, influx):
        self.rebuilds.append(influx)


def _scheduler(tmp_path, monkeypatch, cambios=None):
    cambios = cambios or {}
    rec = _FakeReconciler(cambios)
    rec.influx.seriales = list(cambios)
    store = _FakeStore()
    monkeypatch.setattr(scheduler_module, "_IDENTITY_REFRESH_STATE",
                        tmp_path / "identity_refresh_state.json")
    monkeypatch.setattr(redis_store_module, "get_client_store", lambda: store)
    sch = WispScheduler(reconciler=rec)
    sch.scheduler = _StubJobScheduler()
    return sch, rec, store


def test_identity_refresh_job_se_registra_y_procesa_solo_cambios(
        tmp_path, monkeypatch):
    cambio = {"documento": "27355479", "serial_antes": "VIEJO",
              "serial_despues": "VSOL00A645BD"}
    sch, rec, store = _scheduler(
        tmp_path, monkeypatch, {"VSOL00A645BD": [cambio]})
    cfg = SimpleNamespace(
        scheduler=MagicMock(),
        enrichment=SimpleNamespace(refresh_interval_minutes=5,
                                   interval_minutes=15),
        fault_detection=SimpleNamespace(interval_minutes=15),
    )
    for nombre in ("_add_daily_report", "_add_report_schedule_sync",
                   "_add_weekly_report", "_add_monthly_report",
                   "_add_health_check", "_add_rag_reindex",
                   "_add_memory_cleanup", "_add_enrichment",
                   "_add_fault_detection"):
        monkeypatch.setattr(sch, nombre, lambda *a, **kw: None)
    sch.config = cfg

    sch.configure()

    ids = [j.id for j in sch.scheduler.get_jobs()]
    assert "identity_refresh" in ids
    job = sch.scheduler.get_jobs()[ids.index("identity_refresh")]
    assert job.trigger.interval.total_seconds() == 300

    sch._run_identity_refresh()
    assert rec.calls == ["VSOL00A645BD"]
    assert len(store.rebuilds) == 1


def test_identity_refresh_no_reconstruye_sin_cambios(tmp_path, monkeypatch):
    sch, rec, store = _scheduler(tmp_path, monkeypatch,
                                 {"VSOL00A645BD": []})
    sch._run_identity_refresh()
    assert rec.calls == ["VSOL00A645BD"]
    assert store.rebuilds == []
