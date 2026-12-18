/** Convierte series canónicas en filas alineadas por timestamp para LayerChart. */
import type { SeriesInfo } from '$lib/types';

export interface ChartSeries {
  key: string;
  label: string;
  color: string;
}

export interface SeriesRows {
  data: Array<Record<string, Date | number | null>>;
  chartSeries: ChartSeries[];
}

const palette = ['#60a5fa', '#34d399', '#fbbf24', '#a78bfa', '#f87171', '#22d3ee'];

/** Color estable por posición de serie, compartido con las leyendas personalizadas. */
export function chartColor(index: number): string {
  return palette[index % palette.length];
}

/** Acepta marcas en segundos (backend) o milisegundos (demo/legacy). */
const chartDate = (time: number): Date => new Date(Math.abs(time) > 1e12 ? time : time * 1000);

/**
 * Une los timestamps de todas las series activas. Un timestamp ausente en una
 * serie queda como `null` (hueco): rellenarlo con 0 inventaría telemetría.
 */
export function buildSeriesRows(series: SeriesInfo[]): SeriesRows {
  const active = series.filter((item) => item.points.length > 0).slice(0, 4);
  const maps = active.map((item) => {
    const map = new Map<number, number>();
    for (const point of item.points) {
      if (Number.isFinite(point.time) && Number.isFinite(point.value)) map.set(point.time, point.value);
    }
    return map;
  });
  const times = Array.from(new Set(maps.flatMap((map) => Array.from(map.keys())))).sort((a, b) => a - b);

  const data = times.map((time) => {
    const row: Record<string, Date | number | null> = { date: chartDate(time) };
    maps.forEach((map, index) => {
      row[`s${index}`] = map.has(time) ? map.get(time)! : null;
    });
    return row;
  });

  const chartSeries = active.map((item, index) => ({
    key: `s${index}`,
    label: item.label,
    color: chartColor(index)
  }));

  return { data, chartSeries };
}
