# Histórico de potencia Rx/Tx Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Exponer el histórico de potencia Rx/Tx por ONU y mostrarlo en la ficha del cliente y en el modal de tráfico de la OLT, con selector de rango 24 h → 1 año.

**Architecture:** Nuevo helper de Influx que agrega `optical_power` por rango (`1d`/`1sem`/`1mes`/`3m`/`9m`/`1año`), expuesto por `GET /api/v1/metrics/optical/history`. En frontend, un componente reutilizable `OpticalPowerHistory.svelte` consume ese endpoint y se inserta en `ClientSearch.svelte` y dentro de `InterfaceTrafficModal.svelte`.

**Tech Stack:** Python 3.13 + FastAPI + InfluxDB 2.7 + pytest; SvelteKit 2 + Svelte 5 (sintaxis heredada) + TypeScript + LayerChart `TrendChart`.

**Spec:** `docs/superpowers/specs/2026-12-04-historico-potencia-rx-tx-design.md`

## Global Constraints

- No cambiar la retención de InfluxDB ni crear tareas de downsampling/borrado.
- No modificar `predict_failures`, el autoencoder ni los colectores.
- No agregar dependencias nuevas (ni Python ni npm).
- Svelte 5 con sintaxis heredada (`export let`, `$:`), igual que el resto del proyecto.
- Rangos exactos: `1d=24h/5m`, `1sem=168h/30m`, `1mes=720h/1h`, `3m=2160h/6h`, `9m=6480h/12h`, `1año=8760h/1d`.
- Tope duro de `1200` puntos; si se excede, conservar los más recientes.
- `range_key` inválido → `400`; `olt_name` o `onu_serial` vacíos → `400`; faltantes → `422` (default de FastAPI).
- Tiempos en `points[].time` son ISO-8601 UTC; el frontend los convierte a segundos (`Date.parse(...) / 1000`) porque `TrendChart`/`chartDate` esperan segundos.
- **No hacer `git add .` ni commits automáticos:** el working tree ya tiene cambios ajenos sin commitear (`src/api/influx_helper.py`, `frontend/package.json`, etc.). Al terminar, dejar los archivos modificados y reportarlos.
- No tocar `/api/v1/metrics/optical` ni la tarjeta global “Potencia óptica”; son deuda fuera de alcance.

## Review Focus

- Ficha u ONU sin `olt`/`serial_onu` → no se dispara request y no se renderiza el bloque (función `hasOpticalTarget`).
- ONU sin muestras en la ventana → `200` con `points: []`, estado “Sin muestras”, sin excepción.
- Un campo nulo y el otro con dato → cada serie se dibuja por separado; hueco `null`, nunca `0` inventado.
- Cambio rápido de rango o cierre del modal → la respuesta vieja se descarta con `AbortController`; no se mezclan rangos.
- `range_key` inválido o identificadores con `"`/`\` → `400` o escape correcto; nunca Flux roto ni inyección.

---

### Task 1: Helper de histórico por rango

**Files:**
- Modify: `src/api/influx_helper.py` (agregar constantes y función cerca de `get_onu_optical_history`, línea ~1481)
- Test: `tests/test_optical_history.py` (crear)

**Interfaces:**
- Consumes: `_query(flux: str) -> List[Dict[str, Any]]` (ya existe; cada fila trae `time` ISO y las columnas del `pivot`).
- Produces:
  - `OPTICAL_HISTORY_RANGES: Dict[str, Dict[str, Any]]` con `{"hours": int, "every": str}`.
  - `OPTICAL_HISTORY_MAX_POINTS: int = 1200`.
  - `get_onu_optical_history_range(olt_name: str, onu_serial: str, range_key: str = "1d") -> Dict[str, Any]` que devuelve `{olt_name, onu_serial, range_key, range, count, points, summary}`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_optical_history.py
import pytest

from src.api import influx_helper as ih


def _row(time, rx=None, tx=None):
    return {"time": time, "rx_power": rx, "tx_power": tx}


def test_rango_invalido_falla():
    with pytest.raises(ValueError):
        ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "2a")


def test_1mes_usa_ventana_downsampling_y_filtros(monkeypatch):
    seen = {}

    def fake_query(flux):
        seen["flux"] = flux
        return [_row("2026-11-05T00:00:00Z", -19.3, 2.3)]

    monkeypatch.setattr(ih, "_query", fake_query)
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1mes")

    assert "range(start: -720h)" in seen["flux"]
    assert "aggregateWindow(every: 1h" in seen["flux"]
    assert 'r["olt_name"] == "OLT-1"' in seen["flux"]
    assert 'r["onu_serial"] == "SERIAL-A"' in seen["flux"]
    assert out["range"] == {"key": "1mes", "hours": 720, "every": "1h"}
    assert out["points"] == [
        {"time": "2026-11-05T00:00:00Z", "rx": -19.3, "tx": 2.3}
    ]


def test_escapa_comillas_y_backslash(monkeypatch):
    seen = {}

    def fake_query(flux):
        seen["flux"] = flux
        return []

    monkeypatch.setattr(ih, "_query", fake_query)
    ih.get_onu_optical_history_range('OLT"1', 'SER\\AL', "1d")

    assert 'OLT\\"1' in seen["flux"]
    assert "SER\\\\AL" in seen["flux"]


def test_resumen_ignora_nulos(monkeypatch):
    monkeypatch.setattr(
        ih,
        "_query",
        lambda flux: [
            _row("t0", -20.0, None),
            _row("t1", -22.0, 2.0),
        ],
    )
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")

    assert out["count"] == 2
    assert out["summary"] == {
        "rx_mean": -21.0,
        "rx_min": -22.0,
        "rx_max": -20.0,
        "tx_mean": 2.0,
        "tx_min": 2.0,
        "tx_max": 2.0,
        "samples": 2,
    }


def test_omite_filas_sin_ningun_valor(monkeypatch):
    monkeypatch.setattr(
        ih,
        "_query",
        lambda flux: [_row("t0", None, None), _row("t1", -20.0, 2.0)],
    )
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")
    assert out["points"] == [{"time": "t1", "rx": -20.0, "tx": 2.0}]


def test_sin_datos_devuelve_resumen_nulo(monkeypatch):
    monkeypatch.setattr(ih, "_query", lambda flux: [])
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")

    assert out["count"] == 0
    assert out["points"] == []
    assert out["summary"] == {
        "rx_mean": None,
        "rx_min": None,
        "rx_max": None,
        "tx_mean": None,
        "tx_min": None,
        "tx_max": None,
        "samples": 0,
    }


def test_tope_conserva_los_mas_recientes(monkeypatch):
    rows = [_row(f"t{i}", float(i), None) for i in range(1300)]
    monkeypatch.setattr(ih, "_query", lambda flux: rows)
    out = ih.get_onu_optical_history_range("OLT-1", "SERIAL-A", "1d")

    assert len(out["points"]) == ih.OPTICAL_HISTORY_MAX_POINTS
    assert out["points"][0]["time"] == "t100"
    assert out["points"][-1]["time"] == "t1299"
    assert out["summary"]["samples"] == ih.OPTICAL_HISTORY_MAX_POINTS
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `venv/bin/python -m pytest tests/test_optical_history.py -q`

Expected: FAIL with `AttributeError: module 'src.api.influx_helper' has no attribute 'get_onu_optical_history_range'`.

- [ ] **Step 3: Implement the ranges and helper in `src/api/influx_helper.py`**

Agregar junto a `get_onu_optical_history`:

```python
OPTICAL_HISTORY_RANGES: Dict[str, Dict[str, Any]] = {
    "1d": {"hours": 24, "every": "5m"},
    "1sem": {"hours": 168, "every": "30m"},
    "1mes": {"hours": 720, "every": "1h"},
    "3m": {"hours": 2160, "every": "6h"},
    "9m": {"hours": 6480, "every": "12h"},
    "1año": {"hours": 8760, "every": "1d"},
}
OPTICAL_HISTORY_MAX_POINTS = 1200


def _power_stats(values: List[Any]) -> Dict[str, Any]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return {"mean": None, "min": None, "max": None}
    return {
        "mean": round(sum(vals) / len(vals), 3),
        "min": round(min(vals), 3),
        "max": round(max(vals), 3),
    }


def get_onu_optical_history_range(
    olt_name: str, onu_serial: str, range_key: str = "1d"
) -> Dict[str, Any]:
    """Serie agregada de rx/tx para una ONU en la ventana pedida."""
    if range_key not in OPTICAL_HISTORY_RANGES:
        raise ValueError(f"range_key inválido: {range_key}")
    cfg = OPTICAL_HISTORY_RANGES[range_key]
    esc_olt = str(olt_name).replace("\\", "\\\\").replace('"', '\\"')
    esc_serial = str(onu_serial).replace("\\", "\\\\").replace('"', '\\"')
    flux = f'''
from(bucket: "{INFLUX_BUCKET}")
    |> range(start: -{cfg["hours"]}h)
    |> filter(fn: (r) => r["_measurement"] == "optical_power")
    |> filter(fn: (r) => r["_field"] == "rx_power" or r["_field"] == "tx_power")
    |> filter(fn: (r) => r["olt_name"] == "{esc_olt}")
    |> filter(fn: (r) => r["onu_serial"] == "{esc_serial}")
    |> aggregateWindow(every: {cfg["every"]}, fn: mean, createEmpty: false)
    |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
    |> sort(columns: ["_time"])
    |> yield(name: "history")
'''
    points: List[Dict[str, Any]] = []
    for row in _query(flux):
        rx = row.get("rx_power")
        tx = row.get("tx_power")
        if rx is None and tx is None:
            continue
        points.append({"time": row.get("time"), "rx": rx, "tx": tx})

    if len(points) > OPTICAL_HISTORY_MAX_POINTS:
        points = points[-OPTICAL_HISTORY_MAX_POINTS:]

    rx = _power_stats([p["rx"] for p in points])
    tx = _power_stats([p["tx"] for p in points])
    return {
        "olt_name": olt_name,
        "onu_serial": onu_serial,
        "range_key": range_key,
        "range": {"key": range_key, **cfg},
        "count": len(points),
        "points": points,
        "summary": {
            "rx_mean": rx["mean"],
            "rx_min": rx["min"],
            "rx_max": rx["max"],
            "tx_mean": tx["mean"],
            "tx_min": tx["min"],
            "tx_max": tx["max"],
            "samples": len(points),
        },
    }
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `venv/bin/python -m pytest tests/test_optical_history.py -q`

Expected: `7 passed`.

- [ ] **Step 5: Run the neighboring regression tests**

Run: `venv/bin/python -m pytest tests/test_anomalies_backend.py tests/test_influx_helper.py -q`

Expected: all pass (el helper viejo `get_onu_optical_history` sigue intacto).

---

### Task 2: Ruta `GET /api/v1/metrics/optical/history`

**Files:**
- Modify: `src/api/routes/metrics.py` (imports y nueva ruta después de `/optical`)
- Test: `tests/test_optical_history_routes.py` (crear)

**Interfaces:**
- Consumes: `get_onu_optical_history_range`, `OPTICAL_HISTORY_RANGES`, `run_influx` desde `..influx_helper`.
- Produces: endpoint `GET /optical/history` montado por `main.py` bajo `/api/v1/metrics`; responde el dict del helper o `HTTPException(400)`.

- [ ] **Step 1: Write the failing route tests**

```python
# tests/test_optical_history_routes.py
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import metrics as metrics_route
from src.api.routes.metrics import router

FAKE_HISTORY = {
    "olt_name": "OLT-1",
    "onu_serial": "SERIAL-A",
    "range_key": "1mes",
    "range": {"key": "1mes", "hours": 720, "every": "1h"},
    "count": 1,
    "points": [{"time": "2026-11-05T00:00:00Z", "rx": -19.3, "tx": 2.3}],
    "summary": {
        "rx_mean": -19.3, "rx_min": -19.3, "rx_max": -19.3,
        "tx_mean": 2.3, "tx_min": 2.3, "tx_max": 2.3,
        "samples": 1,
    },
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        metrics_route,
        "get_onu_optical_history_range",
        lambda *a, **kw: dict(FAKE_HISTORY),
    )
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/metrics")
    with TestClient(app) as c:
        yield c


def test_history_ok(client):
    resp = client.get(
        "/api/v1/metrics/optical/history",
        params={
            "olt_name": "OLT-1",
            "onu_serial": "SERIAL-A",
            "range_key": "1mes",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    assert resp.json()["points"][0]["rx"] == -19.3


def test_history_range_invalido(client):
    resp = client.get(
        "/api/v1/metrics/optical/history",
        params={"olt_name": "OLT-1", "onu_serial": "SERIAL-A", "range_key": "2a"},
    )
    assert resp.status_code == 400


def test_history_parametros_vacios(client):
    resp = client.get(
        "/api/v1/metrics/optical/history",
        params={"olt_name": "   ", "onu_serial": "SERIAL-A"},
    )
    assert resp.status_code == 400


def test_history_parametros_faltantes_es_422(client):
    resp = client.get("/api/v1/metrics/optical/history")
    assert resp.status_code == 422
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `venv/bin/python -m pytest tests/test_optical_history_routes.py -q`

Expected: FAIL with `404` en `test_history_ok` (la ruta todavía no existe).

- [ ] **Step 3: Implement the route in `src/api/routes/metrics.py`**

Cambiar el import de FastAPI y agregar la ruta:

```python
from fastapi import APIRouter, HTTPException, Query

from ..influx_helper import (
    # ... imports existentes ...
    OPTICAL_HISTORY_RANGES,
    get_onu_optical_history_range,
)


@router.get("/optical/history")
async def get_optical_history_endpoint(
    olt_name: str = Query(..., description="OLT name (tag olt_name)"),
    onu_serial: str = Query(..., description="ONU serial (tag onu_serial)"),
    range_key: str = Query("1d", description="1d|1sem|1mes|3m|9m|1año"),
):
    """Serie histórica de potencia Rx/Tx de una ONU."""
    olt_name = olt_name.strip()
    onu_serial = onu_serial.strip()
    if not olt_name or not onu_serial:
        raise HTTPException(
            status_code=400, detail="olt_name y onu_serial son obligatorios"
        )
    if range_key not in OPTICAL_HISTORY_RANGES:
        raise HTTPException(status_code=400, detail=f"range_key inválido: {range_key}")
    return await run_influx(get_onu_optical_history_range, olt_name, onu_serial, range_key)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `venv/bin/python -m pytest tests/test_optical_history_routes.py -q`

Expected: `4 passed`.

- [ ] **Step 5: Run the metrics + anomalies route regressions**

Run: `venv/bin/python -m pytest tests/test_optical_history.py tests/test_optical_history_routes.py tests/test_anomalies_routes.py -q`

Expected: all pass.

---

### Task 3: Utilidades puras y check de frontend

**Files:**
- Create: `frontend/src/lib/config/opticalRanges.ts`
- Create: `frontend/src/lib/types/optical.ts`
- Create: `frontend/src/lib/utils/optical.ts`
- Create: `frontend/scripts/check-optical-history.mjs`
- Modify: `frontend/package.json` (agregar `"check:optical"`)

**Interfaces:**
- Produces:
  - `OPTICAL_RANGES: Record<string, { hours: number; every: string; label: string }>`
  - `OPTICAL_RANGE_KEYS: string[]`
  - Tipos `OpticalHistoryPoint`, `OpticalHistorySummary`, `OpticalHistoryResponse`.
  - `hasOpticalTarget(oltName?: string | null, onuSerial?: string | null): boolean`
  - `opticalSeries(points: OpticalHistoryPoint[]): SeriesInfo[]`
  - `opticalSummaryStats(summary: OpticalHistorySummary | null): Array<{ label: string; value: string }>`

- [ ] **Step 1: Write the failing check script**

```js
// frontend/scripts/check-optical-history.mjs
/** Verifica el histórico de potencia Rx/Tx sin dependencias nuevas. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-optical-history.ts');

const checks = [
  "check('rangos completos', OPTICAL_RANGE_KEYS.join(',') === '1d,1sem,1mes,3m,9m,1año');",
  "check('1mes 720h/1h', OPTICAL_RANGES['1mes'].hours === 720 && OPTICAL_RANGES['1mes'].every === '1h');",
  "check('9m 6480h/12h', OPTICAL_RANGES['9m'].hours === 6480 && OPTICAL_RANGES['9m'].every === '12h');",
  "check('1año 8760h/1d', OPTICAL_RANGES['1año'].hours === 8760 && OPTICAL_RANGES['1año'].every === '1d');",
  "check('objetivo válido', hasOpticalTarget('OLT-1', 'SERIAL-A'));",
  "check('objetivo vacío', !hasOpticalTarget('  ', 'SERIAL-A') && !hasOpticalTarget('OLT-1', null));",
  'const series = opticalSeries([',
  "  { time: '2026-11-05T00:00:00Z', rx: -19.3, tx: 2.3 },",
  "  { time: '2026-11-06T00:00:00Z', rx: null, tx: 2.4 }",
  ']);',
  "const rx = series.find((s) => s.id === 'optical-rx');",
  "const tx = series.find((s) => s.id === 'optical-tx');",
  "check('dos series dBm', series.length === 2 && rx.unit === 'dBm' && tx.unit === 'dBm');",
  "check('rx omite nulos', rx.points.length === 1 && rx.points[0].value === -19.3);",
  "check('tx conserva ambos', tx.points.length === 2 && tx.points[1].value === 2.4);",
  "check('tiempo en segundos', rx.points[0].time === Date.parse('2026-11-05T00:00:00Z') / 1000);",
  "check('fecha inválida se descarta', opticalSeries([{ time: 'no-es-fecha', rx: -1, tx: null }]).every((s) => s.points.length === 0));",
  'const stats = opticalSummaryStats({',
  '  rx_mean: -19.36, rx_min: -20.2, rx_max: -18.9,',
  '  tx_mean: 2.33, tx_min: 2.2, tx_max: 2.4, samples: 30',
  '});',
  "check('stat rx media', stats[0].value === '-19.36 dBm');",
  "check('stat rx min/max', stats[1].value === '-20.20 / -18.90 dBm');",
  "check('stat tx media', stats[2].value === '2.33 dBm');",
  "check('stat muestras', stats[3].value === '30');",
  "check('stats nulos', opticalSummaryStats(null)[0].value === '—' && opticalSummaryStats(null)[3].value === '0');",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Histórico óptico OK');"
].join('\n');

const header = [
  'const failures: string[] = [];',
  "function check(name: string, ok: boolean) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }"
].join('\n');

const read = (relative) => readFileSync(new URL(relative, import.meta.url), 'utf8');
const stripTypeImports = (text) =>
  text.split('\n').filter((line) => !/^import type .* from '\$lib/.test(line)).join('\n');

const config = read('../src/lib/config/opticalRanges.ts');
const utils = stripTypeImports(read('../src/lib/utils/optical.ts'));

writeFileSync(target, `${header}\n${config}\n${utils}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
```

- [ ] **Step 2: Add the npm script and run the check to verify it fails**

Agregar en `frontend/package.json`:

```json
"check:optical": "node scripts/check-optical-history.mjs",
```

Run: `cd frontend && npm run check:optical`

Expected: FAIL (no existe `src/lib/config/opticalRanges.ts`).

- [ ] **Step 3: Implement config, types and utils**

`frontend/src/lib/config/opticalRanges.ts`:

```ts
/** Rangos del histórico de potencia óptica; `hours` y `every` deben coincidir con el backend. */
export const OPTICAL_RANGES: Record<string, { hours: number; every: string; label: string }> = {
  '1d': { hours: 24, every: '5m', label: '24 h' },
  '1sem': { hours: 168, every: '30m', label: '7 días' },
  '1mes': { hours: 720, every: '1h', label: '30 días' },
  '3m': { hours: 2160, every: '6h', label: '3 meses' },
  '9m': { hours: 6480, every: '12h', label: '9 meses' },
  '1año': { hours: 8760, every: '1d', label: '1 año' }
};

export const OPTICAL_RANGE_KEYS = Object.keys(OPTICAL_RANGES);
```

`frontend/src/lib/types/optical.ts`:

```ts
export interface OpticalHistoryPoint {
  time: string;
  rx: number | null;
  tx: number | null;
}

export interface OpticalHistorySummary {
  rx_mean: number | null;
  rx_min: number | null;
  rx_max: number | null;
  tx_mean: number | null;
  tx_min: number | null;
  tx_max: number | null;
  samples: number;
}

export interface OpticalHistoryResponse {
  olt_name: string;
  onu_serial: string;
  range_key: string;
  range: { key: string; hours: number; every: string };
  count: number;
  points: OpticalHistoryPoint[];
  summary: OpticalHistorySummary;
}
```

`frontend/src/lib/utils/optical.ts`:

```ts
import type { SeriesInfo } from '$lib/types';
import type { OpticalHistoryPoint, OpticalHistorySummary } from '$lib/types/optical';

export function hasOpticalTarget(
  oltName?: string | null,
  onuSerial?: string | null
): boolean {
  return Boolean((oltName ?? '').trim() && (onuSerial ?? '').trim());
}

function toSeconds(value: string): number {
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? Number.NaN : parsed / 1000;
}

export function opticalSeries(points: OpticalHistoryPoint[]): SeriesInfo[] {
  const rx = points
    .filter((point) => point.rx !== null)
    .map((point) => ({ time: toSeconds(point.time), value: Number(point.rx) }))
    .filter((point) => Number.isFinite(point.time) && Number.isFinite(point.value));
  const tx = points
    .filter((point) => point.tx !== null)
    .map((point) => ({ time: toSeconds(point.time), value: Number(point.tx) }))
    .filter((point) => Number.isFinite(point.time) && Number.isFinite(point.value));
  return [
    { id: 'optical-rx', label: 'Rx', unit: 'dBm', points: rx },
    { id: 'optical-tx', label: 'Tx', unit: 'dBm', points: tx }
  ];
}

function formatPower(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${value.toFixed(2)} dBm`;
}

export function opticalSummaryStats(
  summary: OpticalHistorySummary | null
): Array<{ label: string; value: string }> {
  return [
    { label: 'Rx media', value: formatPower(summary?.rx_mean) },
    {
      label: 'Rx mín/máx',
      value:
        summary?.rx_min === null || summary?.rx_min === undefined
          ? '—'
          : `${summary.rx_min.toFixed(2)} / ${formatPower(summary.rx_max)}`
    },
    { label: 'Tx media', value: formatPower(summary?.tx_mean) },
    { label: 'Muestras', value: String(summary?.samples ?? 0) }
  ];
}
```

- [ ] **Step 4: Run the check to verify it passes**

Run: `cd frontend && npm run check:optical`

Expected: `Histórico óptico OK`, exit 0.

- [ ] **Step 5: Run the TypeScript check**

Run: `cd frontend && npm run check`

Expected: exit 0, sin errores nuevos.

---

### Task 4: Cliente API y componente `OpticalPowerHistory.svelte`

**Files:**
- Create: `frontend/src/lib/api/optical.ts`
- Create: `frontend/src/lib/components/optical/OpticalPowerHistory.svelte`

**Interfaces:**
- Consumes: `apiFetch`, `OPTICAL_RANGES`, `OPTICAL_RANGE_KEYS`, `hasOpticalTarget`, `opticalSeries`, `opticalSummaryStats`, `TrendChart`, `OpticalHistoryResponse`.
- Produces:
  - `fetchOpticalHistory(oltName: string, onuSerial: string, rangeKey: string, signal?: AbortSignal): Promise<OpticalHistoryResponse>`
  - Componente con props `oltName: string`, `onuSerial: string`, `compact?: boolean`, `title?: string`, `defaultRange?: string`.

- [ ] **Step 1: Implement `frontend/src/lib/api/optical.ts`**

```ts
import { apiFetch } from './client';
import { OPTICAL_RANGES } from '$lib/config/opticalRanges';
import type { OpticalHistoryResponse } from '$lib/types/optical';

export async function fetchOpticalHistory(
  oltName: string,
  onuSerial: string,
  rangeKey: string,
  signal?: AbortSignal
): Promise<OpticalHistoryResponse> {
  const key = OPTICAL_RANGES[rangeKey] ? rangeKey : '1d';
  const params = new URLSearchParams({
    olt_name: oltName,
    onu_serial: onuSerial,
    range_key: key
  });
  return apiFetch<OpticalHistoryResponse>(
    `/api/v1/metrics/optical/history?${params.toString()}`,
    { signal, timeoutMs: 20_000 }
  );
}
```

- [ ] **Step 2: Implement the component**

Comportamiento obligatorio:
- `$: if (!hasOpticalTarget(oltName, onuSerial))` limpia datos y no renderiza el bloque.
- `$: if (hasOpticalTarget(...) && key !== lastKey)` dispara `load()`.
- `load()` aborta la petición anterior, asigna `series = opticalSeries(data.points)`, y descarta la respuesta si su `AbortController` ya no es el actual.
- `onDestroy(() => controller?.abort())`.
- Selector con `OPTICAL_RANGE_KEYS` y `OPTICAL_RANGES[key].label`.
- Si `error`, muestra un botón “Reintentar” que vuelve a llamar `load()`.
- Si no hay puntos en ninguna serie, muestra “Sin muestras en este rango.”
- Si hay datos, `<TrendChart {series} height={compact ? 180 : 240} compact={compact} />` y el grid de `opticalSummaryStats(data.summary)`.

Esqueleto de referencia (completar estilos con clases `surface-*`, `text-*` del proyecto):

```svelte
<script lang="ts">
  import { onDestroy } from 'svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import { fetchOpticalHistory } from '$lib/api/optical';
  import { OPTICAL_RANGE_KEYS, OPTICAL_RANGES } from '$lib/config/opticalRanges';
  import { hasOpticalTarget, opticalSeries, opticalSummaryStats } from '$lib/utils/optical';
  import type { SeriesInfo } from '$lib/types';
  import type { OpticalHistoryResponse } from '$lib/types/optical';

  export let oltName = '';
  export let onuSerial = '';
  export let compact = false;
  export let title = 'Potencia óptica';
  export let defaultRange = '1mes';

  let rangeKey = defaultRange;
  let data: OpticalHistoryResponse | null = null;
  let series: SeriesInfo[] = [];
  let loading = false;
  let error = '';
  let controller: AbortController | null = null;
  let lastKey = '';

  $: target = hasOpticalTarget(oltName, onuSerial);
  $: requestKey = `${oltName}|${onuSerial}|${rangeKey}`;
  $: if (!target) {
    controller?.abort();
    controller = null;
    data = null;
    series = [];
    error = '';
    loading = false;
  } else if (requestKey !== lastKey) {
    lastKey = requestKey;
    void load();
  }

  async function load(): Promise<void> {
    controller?.abort();
    const mine = new AbortController();
    controller = mine;
    loading = true;
    error = '';
    try {
      const result = await fetchOpticalHistory(oltName, onuSerial, rangeKey, mine.signal);
      if (mine.signal.aborted) return;
      data = result;
      series = opticalSeries(result.points);
    } catch {
      if (mine.signal.aborted) return;
      data = null;
      series = [];
      error = 'No se pudo cargar el histórico de potencia.';
    } finally {
      if (!mine.signal.aborted) loading = false;
    }
  }

  onDestroy(() => controller?.abort());
</script>

{#if target}
  <section class="...">
    <header class="...">
      <h4 class="label">{title}</h4>
      <div class="flex flex-wrap gap-1">
        {#each OPTICAL_RANGE_KEYS as key (key)}
          <button
            type="button"
            class="rounded border px-1.5 py-0.5 text-[10px] {key === rangeKey ? 'border-sky-400/40 bg-sky-400/10 text-sky-300' : 'border-white/10 text-surface-400 hover:bg-white/5'}"
            on:click={() => (rangeKey = key)}
          >{OPTICAL_RANGES[key].label}</button>
        {/each}
      </div>
    </header>

    {#if loading}
      <p class="py-4 text-center text-xs text-surface-500">Cargando histórico…</p>
    {:else if error}
      <p class="py-4 text-center text-xs text-amber-300">
        {error}
        <button type="button" class="ml-2 underline" on:click={load}>Reintentar</button>
      </p>
    {:else if !series.some((item) => item.points.length)}
      <p class="py-4 text-center text-xs text-surface-500">Sin muestras en este rango.</p>
    {:else}
      <TrendChart {series} height={compact ? 180 : 240} {compact} />
      <div class="mt-2 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
        {#each opticalSummaryStats(data?.summary ?? null) as stat}
          <div class="rounded-lg bg-surface-800 p-2">
            <p class="tabular text-xs font-semibold text-surface-200">{stat.value}</p>
            <p class="text-[10px] text-surface-500">{stat.label}</p>
          </div>
        {/each}
      </div>
    {/if}
  </section>
{/if}
```

- [ ] **Step 3: Run checks**

Run: `cd frontend && npm run check && npm run check:optical`

Expected: exit 0.

- [ ] **Step 4: Verify the abort behavior manually**

Abrir la app, cambiar de rango rápido en una ficha con datos y confirmar que no queda un gráfico de un rango anterior ni un “Cargando…” colgado. Si el modal se cierra durante la carga, no debe aparecer error en consola.

---

### Task 5: Insertar el histórico en la ficha del cliente

**Files:**
- Modify: `frontend/src/lib/components/clients/ClientSearch.svelte`

**Interfaces:**
- Consumes: `OpticalPowerHistory` y los campos `ficha.olt` / `ficha.serial_onu`.
- Produces: bloque de potencia dentro de la ficha, entre “Histórico 30 días” e “Infraestructura”.

- [ ] **Step 1: Import the component**

Agregar junto a los imports existentes:

```ts
import OpticalPowerHistory from '$lib/components/optical/OpticalPowerHistory.svelte';
```

- [ ] **Step 2: Insert the component after the history block**

Entre el cierre del bloque “Histórico 30 días” (línea ~378) y el bloque “Infraestructura” (línea ~380):

```svelte
    {#if ficha.olt && ficha.serial_onu}
      <div class="mt-4 border-t border-surface-700 pt-4">
        <OpticalPowerHistory
          oltName={String(ficha.olt)}
          onuSerial={String(ficha.serial_onu)}
          title="Potencia óptica del cliente"
        />
      </div>
    {/if}
```

- [ ] **Step 3: Run checks**

Run: `cd frontend && npm run check && npm run check:optical`

Expected: exit 0.

- [ ] **Step 4: Manual verification**

Buscar un cliente con serial real, abrir su ficha y confirmar:
- Se ven los conteos de caídas de siempre.
- Debajo aparece “Potencia óptica del cliente” con Rx/Tx.
- Un cliente sin serial o sin OLT no muestra el bloque y no genera request en la pestaña Network.

---

### Task 6: Potencia en el modal OLT/ONU

**Files:**
- Modify: `frontend/src/lib/api/deviceDetails.ts` (`TrafficContext`)
- Modify: `frontend/src/lib/components/nodes/OltDetailModal.svelte`
- Modify: `frontend/src/lib/components/nodes/InterfaceTrafficModal.svelte`

**Interfaces:**
- Consumes: `OpticalPowerHistory`.
- Produces:
  - `TrafficContext.onuSerial?: string`.
  - `openTraffic(interfaceName: string, interfaceIndex?: string, onuSerial?: string): void` incluye `onuSerial` en el contexto y en el evento `traffic`.
  - El modal de tráfico renderiza `<OpticalPowerHistory ... compact defaultRange="1sem" />` solo si `ctx.onuSerial`.

- [ ] **Step 1: Extend `TrafficContext`**

En `frontend/src/lib/api/deviceDetails.ts`:

```ts
export interface TrafficContext {
  deviceType: 'mikrotik' | 'olt';
  deviceIp: string;
  deviceName: string;
  interfaceName: string;
  interfaceIndex?: string;
  onuSerial?: string;
}
```

- [ ] **Step 2: Pass the serial from `OltDetailModal.svelte`**

Cambiar la firma y el contexto:

```ts
function openTraffic(interfaceName: string, interfaceIndex?: string, onuSerial?: string): void {
  if (!interfaceName) return;
  trafficCtx = {
    deviceType: 'olt',
    deviceIp: olt.ip ?? '',
    deviceName: olt.name,
    interfaceName,
    ...(interfaceIndex ? { interfaceIndex } : {}),
    ...(onuSerial ? { onuSerial } : {})
  };
  dispatch('traffic', {
    deviceType: 'olt',
    deviceIp: trafficCtx.deviceIp,
    deviceName: trafficCtx.deviceName,
    interfaceName: trafficCtx.interfaceName,
    ...(trafficCtx.interfaceIndex ? { interfaceIndex: trafficCtx.interfaceIndex } : {}),
    ...(trafficCtx.onuSerial ? { onuSerial: trafficCtx.onuSerial } : {})
  });
}
```

En la fila de ONU (línea ~212), pasar el serial:

```svelte
<button ... on:click={() => openTraffic(onu.interfaceName, undefined, onu.serial)}>Ver</button>
```

La fila de PON/enlace queda igual (`openTraffic(group.interfaceName, group.interfaceIndex)`).

- [ ] **Step 3: Render the component in `InterfaceTrafficModal.svelte`**

Importar:

```ts
import OpticalPowerHistory from '$lib/components/optical/OpticalPowerHistory.svelte';
```

Después del bloque del gráfico de tráfico (cierre `{/if}` de `loading/series`, línea ~162) y antes de “Consumo diario”:

```svelte
{#if ctx.onuSerial}
  <div class="mt-5 border-t border-white/10 pt-4">
    <OpticalPowerHistory
      oltName={ctx.deviceName}
      onuSerial={ctx.onuSerial}
      compact
      defaultRange="1sem"
      title={`Potencia óptica · ${ctx.onuSerial}`}
    />
  </div>
{/if}
```

- [ ] **Step 4: Run checks**

Run: `cd frontend && npm run check && npm run check:optical`

Expected: exit 0.

- [ ] **Step 5: Manual verification**

Abrir Nodos → OLT → expandir una PON → “Ver” en una ONU. Confirmar:
- El modal sigue mostrando tráfico y consumo diario.
- Debajo aparece “Potencia óptica · <serial>” con Rx/Tx y selector de rango.
- “Ver” en una PON/enlace no muestra el bloque de potencia.
- Cerrar el modal no deja peticiones ni errores en consola.

---

### Task 7: Verificación integral

**Files:**
- No new files.

- [ ] **Step 1: Run the backend suite for the touched modules**

Run:

```bash
venv/bin/python -m pytest \
  tests/test_optical_history.py \
  tests/test_optical_history_routes.py \
  tests/test_anomalies_backend.py \
  tests/test_anomalies_routes.py \
  tests/test_influx_helper.py \
  -q
```

Expected: all pass.

- [ ] **Step 2: Run all frontend checks**

Run:

```bash
cd frontend
npm run check
npm run check:optical
npm run check:traffic
npm run check:nodes
npm run build
```

Expected: exit 0 en todos; `build/` se regenera.

- [ ] **Step 3: Live data smoke (opcional, con Influx real)**

Run:

```bash
venv/bin/python - <<'PY'
from src.api.influx_helper import _query, get_onu_optical_history_range

serial = "VSOL00a32a6d"
rows = _query(f'''
from(bucket: "monitoreo")
    |> range(start: -24h)
    |> filter(fn: (r) => r["_measurement"] == "optical_power")
    |> filter(fn: (r) => r["onu_serial"] == "{serial}")
    |> keep(columns: ["olt_name"])
    |> last()
''')
olt = next((r.get("olt_name") for r in rows if r.get("olt_name")), None)
print("olt:", olt)
for key in ("1d", "1sem", "1mes", "3m", "9m", "1año"):
    out = get_onu_optical_history_range(olt, serial, key)
    print(key, out["count"], out["summary"]["rx_mean"], out["summary"]["tx_mean"])
PY
```

Expected: `olt` no nulo y conteos crecientes por rango (hasta el límite de datos disponibles), con `rx_mean` ≈ −19.3 y `tx_mean` ≈ +2.3 para ese serial.

- [ ] **Step 4: Deployment note**

Para verlo en `:5173`, reiniciar el servicio del dashboard tras el build:

```bash
systemctl --user restart agente-monitor-dashboard.service
```

(Verificar el nombre exacto del servicio en el host antes de ejecutarlo.)

---

## Self-Review Notes

- **Spec coverage:** contrato HTTP (Task 2), rangos/downsampling/tope (Task 1), helper (Task 1), componente reutilizable (Task 4), ficha del cliente (Task 5), modal OLT/ONU (Task 6), tests backend (Tasks 1-2), checks frontend (Tasks 3-4), retención intacta (Global Constraints).
- **Type consistency:** `OpticalHistoryResponse` se usa igual en API, utils y componente; `onuSerial` es el nombre en `TrafficContext` y en las props; `range_key`/`rangeKey` mantienen el casing de cada lado.
- **Working tree:** no se commitea nada; los cambios ajenos en `influx_helper.py` y `package.json` se conservan.
