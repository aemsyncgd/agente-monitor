/** Resolución de datos para pantallas TV (spec §8): convierte un `TvBinding`
 *  en valores, filas o series concretas del snapshot. Los campos ausentes o
 *  no numéricos se devuelven como `null`; la vista los muestra como `—`
 *  (nunca NaN/undefined). Reutilizado por el diseñador y por `/tv/s/<id>`. */
import type { DashboardConfig, DashboardSnapshot, SeriesInfo } from '$lib/types';
import type { TvBinding } from '$lib/types/tv-screens';
import { TV_CATALOG } from './tv-widgets';

export interface ResolvedValue {
  value: string | number | null;
  unit: string;
}

type Cell = string | number;
type Row = Record<string, Cell>;

/** Unidad declarada por la entrada de catálogo (las combinaciones duplicadas
 *  tipo 'CPU'/'CPU OLT' comparten unidad, así que la primera coincidencia vale). */
function catalogUnit(source: string, item: string): string {
  const entry = TV_CATALOG.find((candidate) => candidate.source === source && candidate.item === item);
  return entry?.unit ?? '';
}

function isMissing(raw: unknown): boolean {
  return raw === undefined || raw === null || (typeof raw === 'number' && !Number.isFinite(raw));
}

/** Valor puntual de un widget kpi/text: lee de `summary`, del equipo indicado
 *  por `deviceId` (mikrotiks y olts) o del texto libre. `config` queda
 *  reservado para formato futuro; la unidad viene del catálogo. */
export function resolveValue(
  binding: TvBinding,
  snapshot: DashboardSnapshot,
  config: DashboardConfig
): ResolvedValue {
  void config;
  const unit = catalogUnit(binding.source, binding.item);
  if (binding.source === 'text') return { value: binding.item, unit: '' };
  if (binding.source === 'summary') {
    const raw = (snapshot.summary as unknown as Record<string, unknown>)[binding.item];
    return { value: isMissing(raw) ? null : (raw as string | number), unit };
  }
  if (binding.source === 'device' || binding.source === 'interface') {
    const device = [...snapshot.mikrotiks, ...snapshot.olts].find((candidate) => candidate.id === binding.deviceId);
    if (!device) return { value: null, unit };
    const raw = (device as unknown as Record<string, unknown>)[binding.item];
    return { value: isMissing(raw) ? null : (raw as string | number), unit };
  }
  return { value: null, unit };
}

function num(raw: number | undefined, suffix = ''): Cell {
  if (raw === undefined || !Number.isFinite(raw)) return '—';
  return `${raw}${suffix}`;
}

function timeOf(iso: string): Cell {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleTimeString();
}

/** Filas de un widget `table` con columnas legibles en español. Las claves de
 *  cada fila son las etiquetas que se muestran (el editor de columnas del
 *  diseñador filtra sobre esas mismas etiquetas). */
export function resolveRows(binding: TvBinding, snapshot: DashboardSnapshot): Row[] {
  switch (binding.item) {
    case 'links':
      return snapshot.links.map((link) => ({
        Enlace: link.name,
        De: link.from,
        A: link.to,
        Estado: link.status,
        'Latencia (ms)': num(link.latencyMs),
        'Pérdida (%)': num(link.lossPct)
      }));
    case 'devices':
      return snapshot.mikrotiks.map((device) => ({
        Equipo: device.name,
        Estado: device.status,
        'CPU (%)': num(device.cpuPct),
        'Memoria (%)': num(device.memoryPct),
        'Temp (°C)': num(device.tempC),
        'Latencia (ms)': num(device.latencyMs)
      }));
    case 'olts':
      return snapshot.olts.map((olt) => ({
        OLT: olt.name,
        Estado: olt.status,
        'ONUs online': num(olt.onusOnline),
        'ONUs total': num(olt.onusTotal),
        'Avisos ópticos': num(olt.opticalWarnings),
        'CPU (%)': num(olt.cpuPct)
      }));
    case 'onus':
      return snapshot.onus.map((onu) => ({
        ONU: onu.customer || onu.serial,
        OLT: onu.oltName,
        PON: onu.ponPort,
        Estado: onu.status,
        'RX (dBm)': num(onu.rxPowerDbm),
        'TX (dBm)': num(onu.txPowerDbm),
        'Distancia (km)': num(onu.distanceKm)
      }));
    case 'alerts':
      return snapshot.alerts.map((alert) => ({
        Severidad: alert.severity,
        Origen: alert.source,
        Alerta: alert.title,
        Fecha: timeOf(alert.timestamp)
      }));
    default:
      return [];
  }
}

/** Series de tráfico cuyo `id` coincide con `binding.item` (p. ej. `rx`, `tx`);
 *  arreglo vacío si el snapshot no la trae. */
export function resolveSeries(binding: TvBinding, snapshot: DashboardSnapshot): SeriesInfo[] {
  if (binding.source !== 'series' && binding.source !== 'interface') return [];
  return snapshot.series.filter((series) => series.id === binding.item);
}
