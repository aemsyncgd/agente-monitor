import type { Health, SummaryInfo } from '$lib/types';

export type TvTone = 'ok' | 'warn' | 'crit' | 'info';

export function toneOf(health: Health): TvTone {
  if (health === 'ok') return 'ok';
  if (health === 'warning') return 'warn';
  if (health === 'critical') return 'crit';
  return 'info';
}

export const toneColor: Record<TvTone, string> = {
  ok: '#34d399',
  warn: '#fbbf24',
  crit: '#f87171',
  info: '#60a5fa'
};

export const toneClass: Record<TvTone, string> = {
  ok: 'text-emerald-300',
  warn: 'text-amber-300',
  crit: 'text-rose-300',
  info: 'text-sky-300'
};

/** Salud agregada 0-100: combina disponibilidad, ONUs y severidad de alertas. */
export function healthScore(summary: SummaryInfo): number {
  if (!summary.totalDevices) return 0;
  const devicePct = (summary.onlineDevices / summary.totalDevices) * 100;
  const onuPct = summary.totalOnus ? (summary.onlineOnus / summary.totalOnus) * 100 : 100;
  const alertPenalty = Math.min(30, summary.criticalAlerts * 6 + summary.warningAlerts * 2);
  return Math.max(0, Math.min(100, Math.round(devicePct * 0.5 + onuPct * 0.5 - alertPenalty)));
}

export function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    ok: 'OK',
    online: 'Online',
    warning: 'Aviso',
    degraded: 'Degradada',
    critical: 'Crítico',
    offline: 'Offline',
    unknown: 'Sin dato'
  };
  return labels[status] ?? status;
}
