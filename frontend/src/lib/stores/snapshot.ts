import { browser } from '$app/environment';
import { writable } from 'svelte/store';
import { envConfig } from '$lib/config/env';
import { demoSnapshot } from '$lib/api/demo';
import { fetchSnapshot } from '$lib/api/endpoints';
import type { DashboardSnapshot, DataSource } from '$lib/types';
import { appendDevices, dashboardConfig, friendly } from './config';

function emptySnapshot(): DashboardSnapshot {
  return {
    source: envConfig.demoMode ? 'demo' : 'real',
    fetchedAt: new Date().toISOString(),
    summary: {
      health: 'unknown',
      generatedAt: new Date().toISOString(),
      totalDevices: 0,
      onlineDevices: 0,
      offlineDevices: 0,
      totalOnus: 0,
      onlineOnus: 0,
      opticalAlerts: 0,
      criticalAlerts: 0,
      warningAlerts: 0
    },
    devices: [],
    mikrotiks: [],
    olts: [],
    links: [],
    ping: [],
    onus: [],
    alerts: [],
    series: [],
    warnings: []
  };
}

export const snapshot = writable<DashboardSnapshot>(envConfig.demoMode ? demoSnapshot() : emptySnapshot());

export interface PollingState {
  loading: boolean;
  error: string | null;
  lastUpdate: string | null;
  source: DataSource;
  ticks: number;
}

export const polling = writable<PollingState>({
  loading: false,
  error: null,
  lastUpdate: null,
  source: envConfig.demoMode ? 'demo' : 'real',
  ticks: 0
});

let active = false;
let timer: ReturnType<typeof setInterval> | null = null;
let inFlight: AbortController | null = null;
let unsubscribeConfig: (() => void) | null = null;
let intervalMs = Math.max(2, envConfig.refreshSeconds) * 1000;
let overrideMs: number | null = null;

function schedule(): void {
  if (timer) clearInterval(timer);
  timer = null;
  if (!active) return;
  timer = setInterval(() => void tick(), intervalMs);
}

/** Las vistas TV pueden imponer su propio intervalo desde /api/dashboard/config. */
export function setPollingOverride(seconds: number | null): void {
  overrideMs = seconds && seconds > 0 ? seconds * 1000 : null;
  intervalMs = overrideMs ?? Math.max(2, envConfig.refreshSeconds) * 1000;
  schedule();
}

function onVisibilityChange(): void {
  if (document.visibilityState === 'visible') void tick(true);
}

export function startPolling(): void {
  if (!browser || active) return;
  active = true;
  unsubscribeConfig = dashboardConfig.subscribe((config) => {
    if (overrideMs !== null) return;
    const next = Math.max(2, config.refreshSeconds) * 1000;
    if (next !== intervalMs) {
      intervalMs = next;
      schedule();
    }
  });
  document.addEventListener('visibilitychange', onVisibilityChange);
  schedule();
  void tick(true);
}

export function stopPolling(): void {
  active = false;
  if (timer) clearInterval(timer);
  timer = null;
  inFlight?.abort();
  inFlight = null;
  unsubscribeConfig?.();
  unsubscribeConfig = null;
  if (browser) document.removeEventListener('visibilitychange', onVisibilityChange);
}

export async function tick(force = false): Promise<void> {
  if (!browser) return;
  if (!force && document.visibilityState !== 'visible') return;
  inFlight?.abort();
  const controller = new AbortController();
  inFlight = controller;
  polling.update((state) => ({ ...state, loading: true }));

  try {
    const result = await fetchSnapshot(controller.signal);
    if (controller.signal.aborted) return;
    snapshot.set(result.data);
    appendDevices(result.data.devices);
    const partial = result.data.warnings?.filter((w) => w.startsWith('No se pudo actualizar')).length ?? 0;
    polling.update((state) => ({
      ...state,
      error: partial > 0 ? `Actualización parcial: ${partial} fuente(s) lenta(s), se mantiene dato anterior.` : null,
      lastUpdate: result.data.fetchedAt,
      source: result.source,
      ticks: state.ticks + 1
    }));
  } catch (error) {
    if (controller.signal.aborted) return;
    const msg = friendly(error);
    polling.update((state) => ({
      ...state,
      // No borrar los datos ya mostrados: se mantiene el último snapshot y se indica el reintento.
      error: state.lastUpdate ? `Reintentando: ${msg}` : msg
    }));
  } finally {
    if (!controller.signal.aborted) polling.update((state) => ({ ...state, loading: false }));
  }
}

export async function refreshNow(): Promise<void> {
  await tick(true);
}
