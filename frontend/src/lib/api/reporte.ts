/**
 * Cliente de la configuración del reporte diario por Telegram.
 *
 * El backend ya expone estos endpoints; este módulo solo los traduce a los
 * tipos canónicos y normaliza respuestas antiguas o incompletas para que la
 * tarjeta de configuración nunca quede en blanco.
 */
import { apiFetch } from './client';
import type {
  ReporteConfig,
  ReporteDiscovered,
  ReporteInterfaceConfig,
  ReporteStatus
} from '$lib/types';

const DEFAULT_SCHEDULES = ['08:00', '12:30', '16:50', '20:45'];
const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/;

const row = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};

const text = (value: unknown, fallback = ''): string =>
  typeof value === 'string' && value.trim() ? value.trim() : fallback;

const schedulesOf = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];

const stringsOf = (value: unknown): string[] =>
  Array.isArray(value)
    ? value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
    : [];

function normalizeInterfaces(value: unknown): ReporteInterfaceConfig[] {
  if (!Array.isArray(value)) return [];
  const out: ReporteInterfaceConfig[] = [];
  for (const item of value) {
    if (typeof item === 'string') {
      if (item.trim()) out.push({ name: item.trim(), analyze: false });
      continue;
    }
    const iface = row(item);
    const name = text(iface.name);
    if (name) out.push({ name, analyze: Boolean(iface.analyze) });
  }
  return out;
}

/** Acepta configs nuevas y las antiguas donde las interfaces eran strings. */
export function normalizeReporteConfig(raw: unknown): ReporteConfig {
  const cfg = row(raw);
  const mikrotiks = Array.isArray(cfg.mikrotiks)
    ? cfg.mikrotiks
        .map((item) => {
          const host = row(item);
          return { name: text(host.name), interfaces: normalizeInterfaces(host.interfaces) };
        })
        .filter((host) => host.name.length > 0)
    : [];
  const olts = Array.isArray(cfg.olts)
    ? cfg.olts
        .map((item) => {
          const host = row(item);
          return {
            name: text(host.name),
            ge_interfaces: normalizeInterfaces(host.ge_interfaces),
            pon_monitoring: host.pon_monitoring === undefined ? true : Boolean(host.pon_monitoring)
          };
        })
        .filter((host) => host.name.length > 0)
    : [];
  return {
    enabled: cfg.enabled === undefined ? true : Boolean(cfg.enabled),
    schedules: Array.isArray(cfg.schedules)
      ? schedulesOf(cfg.schedules).filter((slot) => TIME_RE.test(slot))
      : [...DEFAULT_SCHEDULES],
    mikrotiks,
    olts
  };
}

export function normalizeReporteStatus(raw: unknown): ReporteStatus {
  const status = row(raw);
  return {
    enabled: status.enabled === undefined ? true : Boolean(status.enabled),
    status: status.status === 'paused' ? 'paused' : 'active',
    mikrotiks_configured: Math.max(0, Number(status.mikrotiks_configured) || 0),
    olts_configured: Math.max(0, Number(status.olts_configured) || 0),
    schedules: Array.isArray(status.schedules)
      ? schedulesOf(status.schedules)
      : [...DEFAULT_SCHEDULES],
    analyzed_interfaces: Math.max(0, Number(status.analyzed_interfaces) || 0)
  };
}

export function normalizeReporteDiscover(raw: unknown): ReporteDiscovered {
  const discovered = row(raw);
  const mikrotiks = Array.isArray(discovered.mikrotiks)
    ? discovered.mikrotiks
        .map((item) => {
          const host = row(item);
          return { name: text(host.name), interfaces: stringsOf(host.interfaces) };
        })
        .filter((host) => host.name.length > 0)
    : [];
  const olts = Array.isArray(discovered.olts)
    ? discovered.olts
        .map((item) => {
          const host = row(item);
          return { name: text(host.name), ge_interfaces: stringsOf(host.ge_interfaces) };
        })
        .filter((host) => host.name.length > 0)
    : [];
  return {
    mikrotiks,
    olts,
    ...(typeof discovered.error === 'string' ? { error: discovered.error } : {})
  };
}

export async function fetchReporteConfig(): Promise<ReporteConfig> {
  return normalizeReporteConfig(await apiFetch<unknown>('/api/reporte/config'));
}

export async function saveReporteConfig(config: ReporteConfig): Promise<ReporteConfig> {
  const response = await apiFetch<{ status?: string; config?: unknown }>('/api/reporte/config', {
    method: 'PUT',
    body: normalizeReporteConfig(config)
  });
  return normalizeReporteConfig(response?.config ?? config);
}

export async function fetchReporteStatus(): Promise<ReporteStatus> {
  return normalizeReporteStatus(await apiFetch<unknown>('/api/reporte/status'));
}

export async function fetchReporteDiscover(): Promise<ReporteDiscovered> {
  return normalizeReporteDiscover(await apiFetch<unknown>('/api/reporte/discover', { timeoutMs: 20_000 }));
}

/** Genera y envía el reporte ahora, guardando antes la configuración vigente. */
export async function generateReporteNow(): Promise<string> {
  const response = await apiFetch<{ message?: string }>('/api/reporte/generate', {
    method: 'POST',
    timeoutMs: 360_000
  });
  return response?.message ?? 'Reporte enviado a Telegram';
}

export async function triggerReporteAlerts(): Promise<string> {
  const response = await apiFetch<{ message?: string }>('/api/reporte/trigger-alerts', {
    method: 'POST',
    timeoutMs: 60_000
  });
  return response?.message ?? 'Revisión de alertas ejecutada';
}
