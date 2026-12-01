# src/reporte/send_ledger.py
"""Registro persistente de reportes enviados.

El dedupe del agente IA vivía en memoria (`report_times_sent`), así que un
reinicio del servicio volvía a enviar el mismo turno. Este registro escribe en
disco qué turno ya salió, por día y por horario, para que un reinicio dentro de
la ventana de gracia de APScheduler no duplique el mensaje en Telegram.

El archivo se guarda en `data/report-sent.json` y se poda a 30 días.
"""
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
LEDGER_PATH = BASE_DIR / "data" / "report-sent.json"
DEFAULT_TZ = "America/Caracas"
RETENTION_DAYS = 30


def _zone(tz_name: str = DEFAULT_TZ):
    try:
        return ZoneInfo(tz_name)
    except Exception:
        logger.warning(f"Zona horaria '{tz_name}' inválida en el registro de envíos")
        return None


def today_key(tz_name: str = DEFAULT_TZ) -> str:
    return datetime.now(_zone(tz_name)).strftime("%Y-%m-%d")


def _load() -> Dict[str, Any]:
    try:
        return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        logger.warning(f"No se pudo leer {LEDGER_PATH}: {e}")
        return {}


def _save(data: Dict[str, Any]) -> None:
    try:
        LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = LEDGER_PATH.with_name(LEDGER_PATH.name + ".tmp")
        tmp.write_text(
            json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        os.replace(tmp, LEDGER_PATH)
    except Exception as e:
        logger.warning(f"No se pudo guardar {LEDGER_PATH}: {e}")


def _prune(data: Dict[str, Any]) -> Dict[str, Any]:
    days = sorted(data.keys())
    for day in days[:-RETENTION_DAYS]:
        data.pop(day, None)
    return data


def already_sent(slot: str, day: Optional[str] = None,
                 tz_name: str = DEFAULT_TZ) -> bool:
    """True si ese turno ya fue registrado hoy (enviado o en curso)."""
    day = day or today_key(tz_name)
    entry = _load().get(day, {}).get(slot)
    return bool(entry)


def mark_sent(slot: str, day: Optional[str] = None,
              tz_name: str = DEFAULT_TZ, result: str = "ok",
              detail: str = "") -> None:
    day = day or today_key(tz_name)
    data = _load()
    data.setdefault(day, {})[slot] = {
        "at": datetime.now(_zone(tz_name)).isoformat(timespec="seconds"),
        "result": result,
        "detail": detail[:200],
    }
    _save(_prune(data))


def update_result(slot: str, result: str, detail: str = "",
                  day: Optional[str] = None, tz_name: str = DEFAULT_TZ) -> None:
    """Actualiza el resultado de un turno ya marcado (no cambia la marca)."""
    day = day or today_key(tz_name)
    data = _load()
    entry = data.setdefault(day, {}).setdefault(slot, {})
    entry["result"] = result
    entry["detail"] = detail[:200]
    entry.setdefault("at", datetime.now(_zone(tz_name)).isoformat(timespec="seconds"))
    _save(_prune(data))
