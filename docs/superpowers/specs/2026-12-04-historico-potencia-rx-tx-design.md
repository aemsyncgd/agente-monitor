# Histórico de potencia Rx/Tx por cliente y ONU

- **Fecha:** 2026-12-04
- **Estado:** propuesto, pendiente de aprobación
- **Alcance:** dashboard SPA + API. No toca colectores ni esquema de InfluxDB.

## 1. Contexto y problema

La potencia óptica **sí se captura y se conserva**. El colector escribe la
medición `optical_power` con `status`, `rx_power` y `tx_power`, etiquetada por
`olt_name`, `onu_serial`, `pon_port`, `onu_index`, `onu_model` y `nodo`
(`src/collectors/olt_collector.py`). El bucket `monitoreo` tiene retención
`infinite`, sin tareas de borrado ni downsampling: hoy hay ~5 meses
(primer dato 2026-07-14), 1.03 M muestras Rx/Tx por semana y ~3.447 seriales
distintos en 30 días.

El problema está en la **capa de lectura y en la UI**:

| Superficie | Hoy | Efecto |
|---|---|---|
| Ficha de cliente → “Histórico 30 días” | `src/client_search.py` consulta solo `_field == "status"` | Solo muestra conteos de caídas. Nunca lee Rx/Tx. |
| Modal `Tráfico · GPON0xONUx` | `InterfaceTrafficModal.svelte` lee `olt_traffic_history`/`interface_traffic` (bps) | Muestra tráfico, no potencia óptica; `openTraffic()` ni siquiera recibe el serial. |
| `/api/v1/anomalies/history` | Devuelve Rx/Tx a 30 min, ventana fija por `hours` | Existe, pero la SPA nueva no lo llama y no está pensado para rangos largos. |
| `/api/v1/metrics/optical` | `hours` se ignora; hace `last()` sobre 30 min | Solo valor actual. |

Resultado: el dato histórico está disponible, pero el operador no puede ver la
tendencia de potencia de un cliente durante días o meses.

## 2. Objetivo

Que un técnico pueda abrir **la ficha de un cliente** o **una ONU desde la OLT**
y ver la potencia **Rx y Tx en el tiempo**, con selector de rango (24 h → 1 año),
para analizar degradación y anticipar fallas. Se conservan los conteos de
caídas/offline que ya existen.

## 3. No objetivos

- No se cambia la retención, ni se agregan tareas de downsampling.
- No se modifica `predict_failures` ni el autoencoder.
- No se arregla en este cambio la tarjeta global “Potencia óptica” ni el
  parámetro `hours` de `/api/v1/metrics/optical` (queda anotado como deuda).
- No se agrega un runner de tests unitarios al frontend.

## 4. Restricciones

- SvelteKit 2 + Svelte 5 con sintaxis heredada (`export let`, `$:`) para no
  mezclar runes con el resto del proyecto.
- `TrendChart` (LayerChart) ya es el componente de series temporal y espera
  `SeriesInfo[]` con puntos `{ time, value }` en milisegundos.
- Las respuestas de métricas siguen el patrón `{ count, data }` o contratos
  explícitos; no hay que romper los existentes.
- Las consultas deben acotarse por `olt_name` + `onu_serial`; nunca escanear
  todas las ONUs para una gráfica individual (la query global satura).
- Los nombres reales en la ficha del cliente son `ficha.olt` y
  `ficha.serial_onu` (no `olt_name`/`-onu_serial`).

## 5. Enfoques evaluados

| Enfoque | Trade-off | Resultado |
|---|---|---|
| A. Extender `/api/v1/anomalies/history` | Reutiliza endpoint, pero acopla histórico óptico al módulo de anomalías y su query está pensada para 24 h/30 min | Descartado |
| **B. Endpoint dedicado `GET /api/v1/metrics/optical/history` + componente reutilizable** | Un endpoint y un componente nuevos, pero limpio, testeable y reusable por ambas superficies | **Elegido** |
| C. Incluir la potencia en `/api/clientes/vital/batch` | Ahorra una petición, pero engorda la búsqueda, mezcla responsabilidades y el modal de OLT no pasa por ahí | Descartado |

## 6. Diseño elegido (B)

### 6.1 Contrato HTTP

```
GET /api/v1/metrics/optical/history
    ?olt_name=OLT-NARANJILLOS-1
    &onu_serial=VSOL00a32a6d
    &range_key=1mes
```

`range_key` es opcional (por defecto `1d`). Valores válidos y downsampling:

| `range_key` | Ventana | `every` | Puntos aprox. |
|---|---|---|---|
| `1d` | 24 h | 5 m | 288 |
| `1sem` | 7 d | 30 m | 336 |
| `1mes` | 30 d | 1 h | 720 |
| `3m` | 90 d | 6 h | 360 |
| `9m` | 270 d | 12 h | 540 |
| `1año` | 365 d | 1 d | 365 |

Tope duro de **1200 puntos** en el servidor (hoy ningún rango lo alcanza, pero
protege ante cambios futuros).

Respuesta `200`:

```json
{
  "olt_name": "OLT-NARANJILLOS-1",
  "onu_serial": "VSOL00a32a6d",
  "range_key": "1mes",
  "range": { "key": "1mes", "hours": 720, "every": "1h" },
  "count": 30,
  "points": [
    { "time": "2026-11-05T00:00:00Z", "rx": -19.35, "tx": 2.34 }
  ],
  "summary": {
    "rx_mean": -19.36, "rx_min": -20.2, "rx_max": -18.9,
    "tx_mean": 2.33, "tx_min": 2.2, "tx_max": 2.4,
    "samples": 30
  }
}
```

- Puntos sin dato en un campo mantienen `null` en ese campo; el frontend
  filtra cada serie por separado, así una caída de Tx no borra Rx.
- `olt_name` o `onu_serial` vacíos → `400`.
- `range_key` desconocido → `400` con la lista de claves válidas.
- Sin datos en la ventana → `200` con `points: []`, `count: 0` y `summary`
  con `null`s.

### 6.2 Backend

`src/api/influx_helper.py`:

- Nuevo `OPTICAL_HISTORY_RANGES: dict[str, dict]` con `hours` y `every`.
- Nuevo `get_onu_optical_history_range(olt_name, onu_serial, range_key)`
  que:
  1. Valida clave y calcula ventana.
  2. Escapa `\` y `"` en `olt_name`/`onu_serial` (mismo patrón que
     `get_onu_optical_history`).
  3. Consulta `optical_power` con `rx_power`/`tx_power`, `aggregateWindow`
     con `every`, `pivot` por `_field` y `sort` por `_time`.
  4. Construye `points` con `rx`/`tx` y calcula `summary` sobre valores no
     nulos.
  5. Aplica el tope de 1200 puntos (conserva los más recientes si se excede).
- Se conserva `get_onu_optical_history` para no romper
  `/api/v1/anomalies/history`.

`src/api/routes/metrics.py`:

- Nuevo `GET /optical/history` con `olt_name`, `onu_serial` y `range_key`.
- Errores de validación como `HTTPException(400)`.
- Sin caché: es una query acotada a un serial y con `aggregateWindow`; cachear
  por serial multiplicaría estados.

### 6.3 Frontend

- `frontend/src/lib/config/opticalRanges.ts`: claves y etiquetas
  (`1d`, `1sem`, `1mes`, `3m`, `9m`, `1año`) con el mismo estilo que
  `trafficRanges.ts`.
- `frontend/src/lib/types/optical.ts`: tipos `OpticalHistoryPoint`,
  `OpticalHistorySummary`, `OpticalHistoryResponse`.
- `frontend/src/lib/api/optical.ts`: `fetchOpticalHistory(olt, serial, rangeKey,
  signal)` con `apiFetch` y timeout de 20 s.
- `frontend/src/lib/components/optical/OpticalPowerHistory.svelte`:
  - Props: `oltName`, `onuSerial`, `compact?`, `title?`.
  - Selector de rango con `OPTICAL_RANGE_KEYS`.
  - `TrendChart` con dos series: `Rx` (dBm) y `Tx` (dBm), puntos
    `{ time, value }`.
  - Resumen compacto (media/min/max y nº de muestras).
  - Estados: cargando, sin datos, error con reintento; `AbortController` para
    cancelar al cambiar de rango o desmontar.
  - No renderiza nada si falta `oltName` u `onuSerial`.

### 6.4 Integración en las dos superficies

**Ficha de cliente** — `ClientSearch.svelte`:

- Dentro del bloque “Histórico”, debajo de los conteos de caídas actuales,
  agregar `<OpticalPowerHistory oltName={ficha.olt} onuSerial={ficha.serial_onu} />`.
- Los conteos actuales (`muestras_offline`, `dias_offline`, etc.) no se tocan.
- Si la ficha no trae `olt` o `serial_onu`, el componente se oculta solo.

**Modal OLT/ONU** — `OltDetailModal.svelte` + `InterfaceTrafficModal.svelte`:

- `openTraffic(interfaceName, interfaceIndex?, onuSerial?)` acepta el serial
  opcional.
- Las filas de ONU pasan `onu.serial`; las filas de PON/enlace no.
- `TrafficContext` gana `onuSerial?: string`.
- `InterfaceTrafficModal` renderiza el bloque de tráfico como hoy y, cuando
  `ctx.onuSerial`, agrega debajo `<OpticalPowerHistory ... compact />` con el
  título “Potencia óptica · <serial>”.
- No se abre un modal nuevo: se evita duplicar navegación y el técnico ve
  tráfico y potencia en el mismo contexto.

## 7. Datos, retención y operación

- No hay migración ni backfill: el histórico ya existe desde 2026-07-14.
- Retención `infinite` cubre el año; el rango `1año` funcionará completo cuando
  se acumulen 365 días. Hasta entonces mostrará lo disponible.
- Crecimiento de disco ~40 GB/año. Queda como deuda operativa evaluar
  downsampling (crudo 90 d + medias horarias 2 años) si el disco aprieta.
- El frontend requiere rebuild (`npm run build`) y reinicio de
  `agente-monitor-dashboard.service`.

## 8. Tests

Backend (pytest, sin red, `_query` mockeado):

- `range_key` inválido → error de validación.
- `1mes` genera `aggregateWindow(every: 1h)` y `range(start: -720h)`.
- Filtros por `olt_name` y `onu_serial` presentes y escapados.
- Construcción de `points` con `null` en un campo y valor en el otro.
- `summary` ignora `None` y devuelve `null` si no hay muestras.
- Tope de 1200 puntos conserva los más recientes.
- Ruta: 400 sin `onu_serial`, 400 con `range_key` inválido, 200 con payload
  correcto.

Frontend:

- `npm run check` (svelte-check) sin errores.
- Verificación manual: ficha con serial, ficha sin serial (bloque oculto),
  modal de ONU con potencia, modal de enlace sin potencia, cambio de rango y
  error de red.

## 9. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Query de `1año` lenta | `aggregateWindow(1d)` sobre un solo serial (~36 k muestras); tope de puntos y timeout de 20 s en el front |
| Serial reemplazado en la misma ONU | El histórico se filtra por `olt_name` + `onu_serial`; si cambia el serial, se muestra solo la etapa actual (esperado) |
| `ficha.olt` no coincide con el tag `olt_name` | Se valida en la implementación con una ficha real antes de cerrar |
| Modal de tráfico se ensancha demasiado | El bloque de potencia es `compact` y va debajo del gráfico de tráfico |
| Inyección en Flux | Se escapan `\` y `"`; los valores vienen de parámetros validados |

## 10. Decisiones cerradas

- El selector incluye `9m` además de `3m` y `1año` (aprobado por el usuario).
- El resumen numérico muestra media, mínima y máxima en una línea; es lo que
  usa el técnico para juzgar degradación.
- La potencia va debajo del gráfico de tráfico dentro del mismo modal, no en
  una pestaña nueva.
