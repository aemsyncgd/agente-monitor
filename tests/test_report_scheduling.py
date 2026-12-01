"""Programación y dedupe del reporte diario (emisor único: el scheduler)."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import src.scheduler as scheduler_module
from src.reporte import send_ledger
from src.reporte.reporter import DailyReporter
from src.scheduler import WispScheduler


class _StubJobScheduler:
    def __init__(self):
        self.jobs = []

    def add_job(self, func, trigger, args=None, id=None, **kwargs):
        self.jobs = [(job_id, job_args) for job_id, job_args in self.jobs if job_id != id]
        self.jobs.append((id, args))

    def get_jobs(self):
        return [SimpleNamespace(id=job_id) for job_id, _ in self.jobs]

    def remove_job(self, id):
        self.jobs = [(job_id, args) for job_id, args in self.jobs if job_id != id]


def test_report_schedules_come_from_single_source():
    reporter = MagicMock()
    reporter._get_schedules.return_value = ["08:00", "12:30", "16:50", "20:45"]

    scheduler = WispScheduler(reporter=reporter)

    assert scheduler._report_schedules() == [
        "08:00", "12:30", "16:50", "20:45"
    ]


def test_report_schedules_fall_back_to_config_file(tmp_path, monkeypatch):
    # Sin reporter se lee config/reporte-config.json (fuente única).
    config_path = tmp_path / "reporte-config.json"
    config_path.write_text(
        json.dumps({"schedules": ["08:00", "12:30", "16:50", "20:45"]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(scheduler_module, "_REPORTE_CONFIG_PATH", config_path)
    scheduler = WispScheduler()
    assert scheduler._report_schedules() == [
        "08:00", "12:30", "16:50", "20:45"
    ]


def test_add_daily_report_creates_one_job_per_slot():
    reporter = MagicMock()
    reporter._get_schedules.return_value = ["08:00", "12:30", "16:50", "20:45"]
    scheduler = WispScheduler(reporter=reporter)
    stub = _StubJobScheduler()
    scheduler.scheduler = stub

    scheduler._add_daily_report(MagicMock())

    assert [job_id for job_id, _ in stub.jobs] == [
        "daily_report_0800",
        "daily_report_1230",
        "daily_report_1650",
        "daily_report_2045",
    ]
    assert [args for _, args in stub.jobs] == [
        ["08:00"], ["12:30"], ["16:50"], ["20:45"]
    ]


def test_send_ledger_persists_between_instances(tmp_path, monkeypatch):
    monkeypatch.setattr(send_ledger, "LEDGER_PATH", tmp_path / "ledger.json")

    assert send_ledger.already_sent("08:00") is False
    send_ledger.mark_sent("08:00", result="sending")
    assert send_ledger.already_sent("08:00") is True

    send_ledger.update_result("08:00", "ok")
    # Una "nueva instancia" lee el mismo archivo.
    assert send_ledger.already_sent("08:00") is True


def test_daily_job_skips_slot_already_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(send_ledger, "LEDGER_PATH", tmp_path / "ledger.json")
    reporter = MagicMock()
    reporter.run.return_value = True
    scheduler = WispScheduler(reporter=reporter)
    scheduler._record_instruction_run = lambda result: None

    scheduler._run_daily_report("08:00")
    scheduler._run_daily_report("08:00")

    assert reporter.run.call_count == 1


def test_daily_job_records_failure_when_reporter_aborts(tmp_path, monkeypatch):
    monkeypatch.setattr(send_ledger, "LEDGER_PATH", tmp_path / "ledger.json")
    reporter = MagicMock()
    reporter.run.return_value = False
    scheduler = WispScheduler(reporter=reporter)
    scheduler._record_instruction_run = lambda result: None

    scheduler._run_daily_report("12:30")

    entry = send_ledger._load()[send_ledger.today_key()]["12:30"]
    assert entry["result"] == "error"


def test_run_aborts_when_no_real_device_data(monkeypatch):
    reporter = DailyReporter(influx=MagicMock(), bot_token="", chat_id="")
    monkeypatch.setattr(reporter, "_get_configured_olts", lambda: [])
    monkeypatch.setattr(reporter, "_get_configured_mikrotiks", lambda: [])
    monkeypatch.setattr(reporter, "_get_olt_names", lambda: ["OLT-X"])
    monkeypatch.setattr(reporter, "_olt_config_for", lambda name: {"name": name})
    monkeypatch.setattr(reporter, "_get_olt_system", lambda name: None)
    monkeypatch.setattr(reporter, "_get_olt_pons", lambda name: [])
    monkeypatch.setattr(reporter, "_olt_has_pon_monitoring", lambda name: False)
    monkeypatch.setattr(reporter, "_get_onu_counts_per_pon", lambda name: {})
    monkeypatch.setattr(reporter, "_get_mikrotik_names", lambda: [])
    monkeypatch.setattr(reporter, "_get_mikrotik_ping_status", lambda names: {})

    sent = []
    monkeypatch.setattr(
        reporter, "_send_message",
        lambda text, *args, **kwargs: sent.append(text) or True,
    )

    assert reporter.run() is False
    assert sent and "no generado" in sent[0].lower()


def test_daily_job_skips_when_reports_paused(tmp_path, monkeypatch):
    monkeypatch.setattr(send_ledger, "LEDGER_PATH", tmp_path / "ledger.json")
    reporter = MagicMock()
    reporter._is_report_enabled.return_value = False
    reporter.run.return_value = True
    scheduler = WispScheduler(reporter=reporter)
    scheduler._record_instruction_run = lambda result: None

    scheduler._run_daily_report("08:00")

    assert reporter.run.call_count == 0
    assert send_ledger.already_sent("08:00") is False


def test_runtime_schedule_add_is_registered_without_restart():
    reporter = MagicMock()
    reporter._get_schedules.return_value = ["08:00"]
    scheduler = WispScheduler(reporter=reporter)
    stub = _StubJobScheduler()
    scheduler.scheduler = stub
    scheduler._add_daily_report(MagicMock())

    # El panel agregó un horario mientras el proceso ya estaba corriendo.
    scheduler._configured_report_slots = lambda: ["08:00", "10:58"]
    scheduler._sync_daily_report_jobs()

    assert ("daily_report_1058", ["10:58"]) in stub.jobs
    assert ("daily_report_0800", ["08:00"]) in stub.jobs


def test_runtime_schedule_removal_drops_its_job():
    reporter = MagicMock()
    reporter._get_schedules.return_value = ["08:00", "10:58"]
    scheduler = WispScheduler(reporter=reporter)
    stub = _StubJobScheduler()
    scheduler.scheduler = stub
    scheduler._add_daily_report(MagicMock())

    scheduler._configured_report_slots = lambda: ["10:58"]
    scheduler._sync_daily_report_jobs()

    assert [job_id for job_id, _ in stub.jobs] == ["daily_report_1058"]


def test_unreadable_config_does_not_wipe_existing_jobs():
    reporter = MagicMock()
    reporter._get_schedules.return_value = ["08:00"]
    scheduler = WispScheduler(reporter=reporter)
    stub = _StubJobScheduler()
    scheduler.scheduler = stub
    scheduler._add_daily_report(MagicMock())

    scheduler._configured_report_slots = lambda: None
    scheduler._sync_daily_report_jobs()

    assert [job_id for job_id, _ in stub.jobs] == ["daily_report_0800"]
