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
