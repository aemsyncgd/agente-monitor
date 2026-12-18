# src/api/routes/tv_screens.py
"""Persistencia de pantallas TV del diseñador (config/tv_screens.json)."""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import List, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()


def screens_file() -> Path:
    return Path("config/tv_screens.json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _title(item: str) -> str:
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", item).replace("_", " ")
    return words.capitalize()


class TvWidgetLayoutModel(BaseModel):
    x: int = Field(default=0, ge=0)
    y: int = Field(default=0, ge=0)
    w: int = Field(default=1, ge=1)
    h: int = Field(default=1, ge=1)


class TvBindingModel(BaseModel):
    source: Literal["summary", "device", "interface", "series", "alerts", "table", "text"]
    item: str
    deviceId: Optional[str] = None
    interfaceName: Optional[str] = None


class TvWidgetParamsModel(BaseModel):
    unit: Optional[str] = None
    decimals: Optional[int] = None
    warn: Optional[float] = None
    critical: Optional[float] = None
    range: Optional[str] = None
    columns: Optional[List[str]] = None
    text: Optional[str] = None
    color: Optional[str] = None


class TvWidgetModel(BaseModel):
    id: str
    kind: Literal["kpi", "series", "table", "health-ring", "status", "sparkline", "text"]
    title: str
    layout: TvWidgetLayoutModel
    binding: TvBindingModel
    params: TvWidgetParamsModel = Field(default_factory=TvWidgetParamsModel)


class TvScreenModel(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    builtin: bool = False
    columns: int = 12
    refreshSeconds: Optional[int] = None
    widgets: List[TvWidgetModel] = Field(default_factory=list)
    createdAt: str = Field(default_factory=_now)
    updatedAt: str = Field(default_factory=_now)


class TvScreensPayload(BaseModel):
    version: int = 1
    screens: List[TvScreenModel] = Field(default_factory=list)
    updatedAt: str = Field(default_factory=_now)


# Tuplas exactas (kind, source, item, x, y, w, h) sembradas en cada plantilla.
_SEED_WIDGETS = {
    "backbone": [
        ("health-ring", "summary", "health", 0, 0, 3, 3),
        ("kpi", "summary", "avgLatencyMs", 3, 0, 3, 2),
        ("kpi", "summary", "throughputBps", 6, 0, 3, 2),
        ("kpi", "summary", "onlineDevices", 9, 0, 3, 2),
        ("table", "table", "links", 0, 3, 12, 4),
        ("table", "table", "devices", 0, 7, 12, 4),
    ],
    "olts": [
        ("health-ring", "summary", "health", 0, 0, 3, 3),
        ("kpi", "summary", "onlineOnus", 3, 0, 3, 2),
        ("kpi", "summary", "totalOnus", 6, 0, 3, 2),
        ("kpi", "summary", "opticalAlerts", 9, 0, 3, 2),
        ("table", "table", "onus", 0, 3, 12, 4),
        ("table", "table", "alerts", 0, 7, 12, 4),
    ],
}


def seed_screens() -> TvScreensPayload:
    screens = []
    for screen_id, widgets in _SEED_WIDGETS.items():
        screens.append(
            TvScreenModel(
                id=screen_id,
                name="Backbone" if screen_id == "backbone" else "OLTs",
                builtin=True,
                columns=12,
                widgets=[
                    TvWidgetModel(
                        id=f"{screen_id}-w{index}",
                        kind=kind,
                        title=_title(item),
                        layout=TvWidgetLayoutModel(x=x, y=y, w=w, h=h),
                        binding=TvBindingModel(source=source, item=item),
                    )
                    for index, (kind, source, item, x, y, w, h) in enumerate(
                        widgets, start=1
                    )
                ],
            )
        )
    return TvScreensPayload(screens=screens)


def save_screens(payload: TvScreensPayload) -> TvScreensPayload:
    path = screens_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    tmp_name = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".tv_screens-",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_name = tmp.name
            json.dump(data, tmp, indent=2, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return payload


def load_screens() -> TvScreensPayload:
    path = screens_file()
    if path.exists():
        try:
            return TvScreensPayload.model_validate(
                json.loads(path.read_text(encoding="utf-8"))
            )
        except Exception:
            pass
    payload = seed_screens()
    save_screens(payload)
    return payload


@router.get("/api/tv/screens")
async def get_screens():
    return load_screens()


@router.put("/api/tv/screens")
async def put_screens(payload: TvScreensPayload):
    return save_screens(payload)
