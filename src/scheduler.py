# src/scheduler.py
"""
Scheduler de reportes y mantenimiento del agente WISP.

Usa APScheduler con AsyncIOScheduler:
- Reportes diarios en los horarios de config/reporte-config.json
  (fuente única; por defecto 08:00, 12:30, 16:50 y 20:45).
- Reporte semanal los lunes a las 07:00.
- Reporte mensual el día 1 a las 08:00.
- Health check del agente cada 5 min.
- Re-indexado RAG semanal.
- Limpieza de memoria de largo plazo (retención configurable).
"""
import os
import json
import time
import logging
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from pathlib import Path

# Higiene de scheduling: un disparo que cae dentro de una corrida larga se
# colapsa (coalesce) en vez de encolarse, y nunca corren dos instancias del
# mismo job a la vez. misfire_grace_time evita que APScheduler descarte
# disparos que se retrasaron menos de 1 minuto.
_JOB_KWARGS = {
    "coalesce": True,
    "max_instances": 1,
    "misfire_grace_time": 60,
}

# La config del reporte se edita desde el panel en caliente, mientras este
# proceso sigue corriendo. Este intervalo reconcilia los jobs con el archivo.
_REPORTE_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "reporte-config.json"
_SCHEDULE_SYNC_SECONDS = 10

# Estado del refresco de identidad: último timestamp revisado y seriales vistos.
_IDENTITY_REFRESH_STATE = (Path(__file__).resolve().parents[1] / "data"
                           / "identity_refresh_state.json")
_MAX_BATCH = 20


def _phase_start(offset_minutes: int) -> datetime:
    """Ancla de fase: hoy a las 00:{offset}, en el pasado.

    IntervalTrigger alinea sus disparos al start_date: con interval=15 y
    ancla 00:04, los jobs corren a las :04, :19, :34 y :49 — desfasados de
    los demás jobs y de la hora redonda en la que suelen reiniciarse los
    servicios tras un reboot.
    """
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(minutes=offset_minutes)

logger = logging.getLogger(__name__)

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    APSCHEDULER_AVAILABLE = True
except ImportError:
    APSCHEDULER_AVAILABLE = False


class WispScheduler:
    """Programador de tareas del sistema WISP."""

    def __init__(self, agent=None, reporter=None, rag_store=None,
                 memory=None, config=None, audit=None,
                 client_enricher=None, fault_detector=None, reconciler=None):
        self.agent = agent
        self.reporter = reporter
        self.rag = rag_store
        self.memory = memory
        self.config = config
        self.audit = audit
        self.client_enricher = client_enricher
        self.fault_detector = fault_detector
        self.reconciler = reconciler

        self.scheduler = AsyncIOScheduler() if APSCHEDULER_AVAILABLE else None
        self._enabled = False

    def configure(self) -> None:
        if not APSCHEDULER_AVAILABLE:
            logger.warning("APScheduler not installed — scheduling disabled")
            return

        if not self.config:
            logger.warning("No config provided for scheduler")
            return

        sc = self.config.scheduler

        self._add_daily_report(sc)
        self._add_report_schedule_sync()
        self._add_weekly_report(sc)
        self._add_monthly_report(sc)
        self._add_health_check(sc)
        self._add_rag_reindex(sc)
        self._add_memory_cleanup(sc)
        self._add_enrichment(sc)
        self._add_fault_detection(sc)
        self._add_identity_refresh(sc)

        self._enabled = True
        logger.info("WispScheduler configured")

    def _report_schedules(self) -> List[str]:
        """Horarios del reporte diario, con `reporte-config.json` como fuente.

        El agente IA también enviaba reportes con sus propios horarios; ahora el
        scheduler es el único emisor y lee la misma configuración que usa el
        reporter. Si no se puede leer, se usan los horarios por defecto.
        """
        default = ["08:00", "12:30", "16:50", "20:45"]
        times: List[str] = []
        if self.reporter is not None:
            try:
                times = list(self.reporter._get_schedules() or [])
            except Exception as e:
                logger.warning(f"No se pudieron leer los horarios del reporter: {e}")
        if not times:
            try:
                data = json.loads(_REPORTE_CONFIG_PATH.read_text(encoding="utf-8"))
                times = list(data.get("schedules") or [])
            except Exception as e:
                logger.warning(f"No se pudo leer reporte-config.json: {e}")

        valid: List[str] = []
        for slot in times:
            try:
                hour, minute = self._parse_time(str(slot), "")
                valid.append(f"{hour:02d}:{minute:02d}")
            except (ValueError, IndexError, TypeError):
                logger.warning(f"Horario de reporte inválido: {slot!r}")
        return valid or default

    def _add_daily_report(self, sc) -> None:
        """Programa un job por cada horario de reporte (08:00, 12:30, ...)."""
        schedules = self._report_schedules()
        for slot in schedules:
            hour, minute = self._parse_time(slot, "08:00")
            job_id = f"daily_report_{hour:02d}{minute:02d}"
            try:
                self.scheduler.add_job(
                    self._run_daily_report,
                    CronTrigger(hour=hour, minute=minute),
                    args=[slot],
                    id=job_id,
                    replace_existing=True,
                    **_JOB_KWARGS,
                )
            except Exception as e:
                logger.error(f"Daily report scheduling failed for {slot}: {e}")
        logger.info(f"Reportes diarios programados: {', '.join(schedules)}")

    def _add_report_schedule_sync(self) -> None:
        """Vigila cambios de horarios hechos desde el panel sin reiniciar."""
        if not self.scheduler:
            return
        try:
            self.scheduler.add_job(
                self._sync_daily_report_jobs,
                IntervalTrigger(seconds=_SCHEDULE_SYNC_SECONDS, start_date=_phase_start(0)),
                id="sync_report_schedules",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(
                f"Sincronización de horarios de reporte cada {_SCHEDULE_SYNC_SECONDS}s"
            )
        except Exception as e:
            logger.error(f"No se pudo programar la sincronización de horarios: {e}")

    def _configured_report_slots(self) -> Optional[List[str]]:
        """Horarios vigentes del archivo; None si no se puede leer con seguridad."""
        try:
            data = json.loads(_REPORTE_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"No se pudo leer reporte-config.json: {e}")
            return None
        raw = data.get("schedules")
        if not isinstance(raw, list):
            return None
        slots: List[str] = []
        for slot in raw:
            try:
                hour, minute = self._parse_time(str(slot), "")
                slots.append(f"{hour:02d}:{minute:02d}")
            except (ValueError, IndexError, TypeError):
                logger.warning(f"Horario de reporte inválido: {slot!r}")
        return slots

    def _sync_daily_report_jobs(self) -> None:
        """Agrega/quita jobs `daily_report_*` según la config actual."""
        if not self.scheduler or getattr(self.scheduler, "running", True) is False:
            return
        desired = self._configured_report_slots()
        if desired is None:
            return

        desired_ids = set()
        current_ids = {job.id for job in self.scheduler.get_jobs()}
        for slot in desired:
            hour, minute = self._parse_time(slot, "08:00")
            job_id = f"daily_report_{hour:02d}{minute:02d}"
            desired_ids.add(job_id)
            if job_id in current_ids:
                continue
            try:
                self.scheduler.add_job(
                    self._run_daily_report,
                    CronTrigger(hour=hour, minute=minute),
                    args=[slot],
                    id=job_id,
                    replace_existing=True,
                    **_JOB_KWARGS,
                )
                logger.info(f"Horario de reporte agregado en caliente: {slot}")
            except Exception as e:
                logger.error(f"No se pudo agregar el horario {slot}: {e}")

        for job_id in current_ids - desired_ids:
            if not job_id or not job_id.startswith("daily_report_"):
                continue
            try:
                self.scheduler.remove_job(job_id)
                logger.info(f"Horario de reporte quitado en caliente: {job_id}")
            except Exception as e:
                logger.error(f"No se pudo quitar el job {job_id}: {e}")

    def _add_weekly_report(self, sc) -> None:
        hour, minute = self._parse_time(sc.weekly_report_hour, "07:00")
        day_map = {
            "monday": 0, "tuesday": 1, "wednesday": 2,
            "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
        }
        day = day_map.get(sc.weekly_report_day.lower(), 0)
        try:
            self.scheduler.add_job(
                self._run_weekly_report,
                CronTrigger(day_of_week=day, hour=hour, minute=minute),
                id="weekly_report",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"Weekly report scheduled for {sc.weekly_report_day} at {sc.weekly_report_hour}")
        except Exception as e:
            logger.error(f"Weekly report scheduling failed: {e}")

    def _add_monthly_report(self, sc) -> None:
        hour, minute = self._parse_time(sc.monthly_report_hour, "08:00")
        try:
            self.scheduler.add_job(
                self._run_monthly_report,
                CronTrigger(day=sc.monthly_report_day, hour=hour, minute=minute),
                id="monthly_report",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(
                f"Monthly report scheduled on day {sc.monthly_report_day} at "
                f"{sc.monthly_report_hour}"
            )
        except Exception as e:
            logger.error(f"Monthly report scheduling failed: {e}")

    def _add_health_check(self, sc) -> None:
        interval = max(1, sc.health_check_interval_minutes)
        try:
            self.scheduler.add_job(
                self._run_health_check,
                IntervalTrigger(minutes=interval, start_date=_phase_start(0)),
                id="health_check",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"Health check scheduled every {interval} minutes")
        except Exception as e:
            logger.error(f"Health check scheduling failed: {e}")

    def _add_rag_reindex(self, sc) -> None:
        interval_hours = sc.rag_reindex_interval_hours
        try:
            self.scheduler.add_job(
                self._run_rag_reindex,
                IntervalTrigger(hours=interval_hours, start_date=_phase_start(30)),
                id="rag_reindex",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"RAG reindex scheduled every {interval_hours} hours")
        except Exception as e:
            logger.error(f"RAG reindex scheduling failed: {e}")

    def _add_memory_cleanup(self, sc) -> None:
        interval_hours = sc.memory_cleanup_interval_hours
        try:
            self.scheduler.add_job(
                self._run_memory_cleanup,
                IntervalTrigger(hours=interval_hours, start_date=_phase_start(45)),
                id="memory_cleanup",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"Memory cleanup scheduled every {interval_hours} hours")
        except Exception as e:
            logger.error(f"Memory cleanup scheduling failed: {e}")

    # ---- Jobs ----

    def _add_enrichment(self, sc: Any) -> None:
        if not self.client_enricher:
            return
        interval = self.config.enrichment.interval_minutes
        try:
            self.scheduler.add_job(
                self._run_enrichment,
                IntervalTrigger(minutes=interval, start_date=_phase_start(4)),
                id="enrichment",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"Enrichment scheduled every {interval} minutes")
        except Exception as e:
            logger.error(f"Enrichment scheduling failed: {e}")

    def _add_fault_detection(self, sc: Any) -> None:
        if not self.fault_detector:
            return
        interval = self.config.fault_detection.interval_minutes
        try:
            self.scheduler.add_job(
                self._run_fault_detection,
                IntervalTrigger(minutes=interval, start_date=_phase_start(9)),
                id="fault_detection",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"Fault detection scheduled every {interval} minutes")
        except Exception as e:
            logger.error(f"Fault detection scheduling failed: {e}")
        # Chequeo rápido de infraestructura (PON/GE DOWN) cada 5 min.
        # Independiente de clientes_enriquecidos: detecta cortes de fibra/uplink rápido.
        try:
            self.scheduler.add_job(
                self._run_interface_down_fast,
                IntervalTrigger(minutes=5, start_date=_phase_start(2)),
                id="fault_interface_down_fast",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info("Fast interface-down detection scheduled every 5 minutes")
        except Exception as e:
            logger.error(f"Fast interface-down scheduling failed: {e}")

    def _get_identity_reconciler(self):
        """Reconciliador por defecto, construido desde el enriquecedor."""
        if self.reconciler is not None:
            return self.reconciler
        if not self.client_enricher:
            return None
        try:
            from .client_search import ClientSearchService
            from .identity_reconciler import IdentityReconciler
            from .redis_store import get_client_store
            from .wisp_client import WispClient

            influx = getattr(self.client_enricher, "influx", None)
            if influx is None:
                return None
            wisp = getattr(self.client_enricher, "wisp", None)
            if wisp is None and self.config:
                wisp = WispClient(self.config.wisp)
            if wisp is None:
                return None
            search = ClientSearchService(wisp=wisp, influx=influx)
            try:
                store = get_client_store()
            except Exception:
                store = None
            self.reconciler = IdentityReconciler(
                wisp=wisp, influx=influx, client_search=search, store=store,
                state_path=getattr(self.config.enrichment, "state_file",
                                   "data/enrichment_state.json")
                if self.config else "data/enrichment_state.json",
            )
            return self.reconciler
        except Exception as e:
            logger.warning(f"Identity reconciler unavailable: {e}")
            return None

    def _add_identity_refresh(self, sc: Any) -> None:
        if self._get_identity_reconciler() is None:
            return
        interval = getattr(
            getattr(self.config, "enrichment", None),
            "refresh_interval_minutes", 5) if self.config else 5
        try:
            self.scheduler.add_job(
                self._run_identity_refresh,
                IntervalTrigger(minutes=max(1, int(interval)),
                                start_date=_phase_start(2)),
                id="identity_refresh",
                replace_existing=True,
                **_JOB_KWARGS,
            )
            logger.info(f"Identity refresh scheduled every {interval} minutes")
        except Exception as e:
            logger.error(f"Identity refresh scheduling failed: {e}")

    def _run_daily_report(self, slot: Optional[str] = None) -> None:
        slot = slot or "manual"
        logger.info(f"Running daily report job (turno {slot})")
        if not self.reporter:
            logger.error("Reporte diario omitido: reporter no disponible")
            self._log_failure("daily_report", "reporter unavailable")
            return

        from .reporte import send_ledger

        try:
            if hasattr(self.reporter, "_is_report_enabled") and \
                    not self.reporter._is_report_enabled():
                logger.info(
                    f"Reporte del turno {slot} omitido: pausado en "
                    "config/reporte-config.json"
                )
                return
        except Exception as e:
            logger.warning(f"No se pudo comprobar si el reporte está activo: {e}")

        if slot != "manual" and send_ledger.already_sent(slot):
            logger.warning(
                f"Reporte del turno {slot} ya enviado hoy; se omite "
                "(dedupe persistente tras reinicio)"
            )
            return

        # Se marca antes de enviar: si el proceso muere a mitad del envío, el
        # reinicio no reenvía el mismo turno a Telegram.
        if slot != "manual":
            send_ledger.mark_sent(slot, result="sending")

        try:
            ok = self.reporter.run()
        except Exception as e:
            logger.error(f"Daily report failed: {e}", exc_info=True)
            if slot != "manual":
                send_ledger.update_result(slot, "error", str(e))
            self._log_failure("daily_report", str(e))
            return

        if ok is False:
            logger.error(
                "Reporte diario NO enviado: el reporter abortó "
                "(sin datos o error de InfluxDB)"
            )
            if slot != "manual":
                send_ledger.update_result(slot, "error", "reporter aborted")
            self._log_failure("daily_report", "reporter aborted (no data)")
            return

        if slot != "manual":
            send_ledger.update_result(slot, "ok")
        self._log_success("daily_report")
        self._record_instruction_run(f"sent at {slot} (scheduler)")

    def _record_instruction_run(self, result: str) -> None:
        """Refleja el envío en el panel de instrucciones del dashboard."""
        try:
            from .ai.instructions import record_run_atomic
            record_run_atomic("send_report", result)
        except Exception as e:
            logger.warning(f"No se pudo registrar la instrucción send_report: {e}")

    def _run_weekly_report(self) -> None:
        logger.info("Running weekly report job")
        if self.reporter:
            from .reporte import send_ledger
            if send_ledger.already_sent("weekly"):
                logger.warning("Reporte semanal ya enviado hoy; se omite")
                return
            send_ledger.mark_sent("weekly", result="sending")
            try:
                ok = self.reporter.run(period="weekly")
                if ok is False:
                    raise RuntimeError("reporter aborted (no data)")
                send_ledger.update_result("weekly", "ok")
                self._log_success("weekly_report")
            except Exception as e:
                logger.error(f"Weekly report failed: {e}")
                send_ledger.update_result("weekly", "error", str(e))
                self._log_failure("weekly_report", str(e))

    def _run_monthly_report(self) -> None:
        logger.info("Running monthly report job")
        if self.reporter:
            from .reporte import send_ledger
            if send_ledger.already_sent("monthly"):
                logger.warning("Reporte mensual ya enviado hoy; se omite")
                return
            send_ledger.mark_sent("monthly", result="sending")
            try:
                ok = self.reporter.run(period="monthly")
                if ok is False:
                    raise RuntimeError("reporter aborted (no data)")
                send_ledger.update_result("monthly", "ok")
                self._log_success("monthly_report")
            except Exception as e:
                logger.error(f"Monthly report failed: {e}")
                send_ledger.update_result("monthly", "error", str(e))
                self._log_failure("monthly_report", str(e))

    def _run_health_check(self) -> None:
        if not self.agent:
            return

        health = self.agent.get_health()
        logger.info(f"Health check: {health}")

        if health.get("status") == "degraded":
            logger.warning("Agent in degraded mode")

    def _run_rag_reindex(self) -> None:
        if not self.rag:
            return
        try:
            if self.rag.ready:
                logger.info("Running RAG reindex")
                docs_dir = self.config.rag.docs_directory if self.config else "docs/"
                self.rag.index_directory(docs_dir)
                self._log_success("rag_reindex")
        except Exception as e:
            logger.error(f"RAG reindex failed: {e}")
            self._log_failure("rag_reindex", str(e))

    def _run_memory_cleanup(self) -> None:
        if not self.memory:
            return
        try:
            removed = self.memory.cleanup(
                self.config.audit.retention_days if self.config else 90
            )
            logger.info(f"Memory cleanup: removed {removed} files")
            self._log_success("memory_cleanup")
        except Exception as e:
            logger.error(f"Memory cleanup failed: {e}")
            self._log_failure("memory_cleanup", str(e))

    def _run_enrichment(self) -> None:
        if not self.client_enricher:
            return
        try:
            stats = self.client_enricher.run()
            logger.info(
                f"Enrichment job: {stats.matched} enriquecidos, "
                f"{stats.pending} pendientes, {stats.mismatched} descuadrados"
            )
            self._rebuild_client_store()
            self._log_success("enrichment")
        except Exception as e:
            logger.error(f"Enrichment failed: {e}")
            self._log_failure("enrichment", str(e))

    def _rebuild_client_store(self) -> None:
        """Refresca el cache Redis de fichas (no debe romper el job si falla)."""
        try:
            from .redis_store import get_client_store
            influx = getattr(self.client_enricher, "influx", None)
            if influx is None:
                return
            get_client_store().rebuild_from_influx(influx)
        except Exception as e:
            logger.warning(f"ClientStore rebuild failed: {e}")

    def _run_fault_detection(self) -> None:
        if not self.fault_detector:
            return
        try:
            stats = self.fault_detector.run()
            logger.info(
                f"Fault detection job: {stats.clients} clientes, "
                f"{stats.nap_candidates} NAPs candidatas, "
                f"{stats.broadcast_olts} OLTs broadcast"
            )
            self._log_success("fault_detection")
        except Exception as e:
            logger.error(f"Fault detection failed: {e}")
            self._log_failure("fault_detection", str(e))

    def _run_interface_down_fast(self) -> None:
        """Detección rápida de PON/GE DOWN (sin depender de clientes_enriquecidos)."""
        if not self.fault_detector:
            return
        try:
            down, recovered = self.fault_detector.run_interface_only()
            if down or recovered:
                logger.info(f"Interface-down fast check: down={down} recovered={recovered}")
            self._log_success("fault_interface_down_fast")
        except Exception as e:
            logger.error(f"Interface-down fast check failed: {e}")
            self._log_failure("fault_interface_down_fast", str(e))

    def _identity_refresh_state(self) -> Dict[str, Any]:
        try:
            data = json.loads(Path(_IDENTITY_REFRESH_STATE).read_text(
                encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
        return {}

    @staticmethod
    def _save_identity_refresh_state(state: Dict[str, Any]) -> None:
        try:
            path = Path(_IDENTITY_REFRESH_STATE)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(state, ensure_ascii=False),
                            encoding="utf-8")
        except OSError as e:
            logger.warning(f"No se pudo guardar estado de identity_refresh: {e}")

    def _changed_serials(self, desde: str) -> List[str]:
        """Seriales con `onu_state` nuevo desde la última revisión."""
        influx = getattr(self.reconciler, "influx", None)
        if influx is None:
            return []
        flux = (
            f'from(bucket: "{influx.bucket}")\n'
            f"  |> range(start: {desde})\n"
            '  |> filter(fn: (r) => r["_measurement"] == "onu_state")\n'
            '  |> filter(fn: (r) => r["_field"] == "estado_onu")\n'
            '  |> keep(columns: ["serial_onu"])\n'
            "  |> group()\n"
            '  |> distinct(column: "serial_onu")\n'
        )
        seriales: List[str] = []
        for row in (influx.query(flux) or []):
            serial = str(row.get("serial_onu") or row.get("value") or "").strip()
            if serial and serial not in seriales:
                seriales.append(serial)
        return sorted(seriales)[:_MAX_BATCH]

    def _run_identity_refresh(self) -> None:
        """Reconcilia identidad de seriales que cambiaron y refresca Redis."""
        rec = self._get_identity_reconciler()
        if rec is None:
            return
        try:
            state = self._identity_refresh_state()
            desde = state.get("checked_at")
            if not desde:
                interval = getattr(
                    getattr(self.config, "enrichment", None),
                    "refresh_interval_minutes", 5) if self.config else 5
                minutos = max(10, 2 * int(interval or 5))
                desde = (datetime.now() - timedelta(minutes=minutos)).isoformat()

            ahora = datetime.now().isoformat()
            seriales = self._changed_serials(desde)
            cambios = 0
            vistos = dict(state.get("serials") or {})
            for serial in seriales:
                try:
                    resultado = rec.reconcile(serial) or {}
                except Exception as e:
                    logger.warning(f"Reconcile falló para {serial}: {e}")
                    continue
                detectados = resultado.get("cambios") or []
                cambios += len(detectados)
                if detectados:
                    vistos[serial] = ahora

            if cambios:
                try:
                    from .redis_store import get_client_store
                    get_client_store().rebuild_from_influx(
                        getattr(rec, "influx", None))
                except Exception as e:
                    logger.warning(f"Identity refresh Redis rebuild failed: {e}")

            # Acotar el historial para que el archivo no crezca sin límite.
            if len(vistos) > 500:
                vistos = dict(sorted(vistos.items(),
                                     key=lambda kv: kv[1])[-500:])
            self._save_identity_refresh_state(
                {"checked_at": ahora, "serials": vistos})
            logger.info(
                f"Identity refresh: {len(seriales)} seriales, {cambios} cambios"
            )
            self._log_success("identity_refresh")
        except Exception as e:
            logger.error(f"Identity refresh failed: {e}")
            self._log_failure("identity_refresh", str(e))

    # ---- Control ----

    def start(self) -> None:
        if self.scheduler and not self.scheduler.running:
            self.scheduler.start()
            logger.info("WispScheduler started")

    def stop(self) -> None:
        if self.scheduler and self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("WispScheduler stopped")

    def get_jobs(self) -> List[Dict]:
        if not self.scheduler:
            return []
        return [
            {
                "id": job.id,
                "name": job.name,
                "next_run": str(job.next_run_time) if getattr(job, "next_run_time", None) else None,
                "pending": job.pending,
            }
            for job in self.scheduler.get_jobs()
        ]

    def is_running(self) -> bool:
        return bool(self.scheduler and self.scheduler.running)

    # ---- Helpers ----

    def _log_success(self, job_name: str) -> None:
        if self.audit:
            self.audit.log(
                actor="scheduler", action=f"job:{job_name}",
                result="success",
            )

    def _log_failure(self, job_name: str, error: str) -> None:
        if self.audit:
            self.audit.log(
                actor="scheduler", action=f"job:{job_name}",
                result="error", details=error,
            )

    @staticmethod
    def _parse_time(time_str: str, default: str) -> tuple:
        try:
            parts = time_str.split(":")
            return int(parts[0]), int(parts[1])
        except (ValueError, IndexError):
            parts = default.split(":")
            return int(parts[0]), int(parts[1])
