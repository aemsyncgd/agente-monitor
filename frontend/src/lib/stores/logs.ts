import { browser } from '$app/environment';
import { writable } from 'svelte/store';
import { envConfig } from '$lib/config/env';
import { fetchLogs } from '$lib/api/endpoints';
import { friendly } from './config';
import type { AlertInfo, ClientLogEvent, DataSource, EquipmentLogEvent } from '$lib/types';

export interface LogsState {
  minutes: number;
  equipment: EquipmentLogEvent[];
  clientsSyslog: ClientLogEvent[];
  clientsOptical: AlertInfo[];
  loading: boolean;
  error: string | null;
  lastUpdate: string | null;
  source: DataSource;
  warnings: string[];
  scanned: number;
  truncated: boolean;
}

const REFRESH_MS = 30_000;

export const logsState = writable<LogsState>({
  // 24 h por defecto: una falla de equipo (p. ej. netwatch down) puede seguir
  // activa mucho después de la última línea y no debe desaparecer a la hora.
  minutes: 1440,
  equipment: [],
  clientsSyslog: [],
  clientsOptical: [],
  loading: false,
  error: null,
  lastUpdate: null,
  source: envConfig.demoMode ? 'demo' : 'real',
  warnings: [],
  scanned: 0,
  truncated: false
});

let active = false;
let subscribers = 0;
let timer: ReturnType<typeof setInterval> | null = null;
let inFlight: AbortController | null = null;

function schedule(): void {
  if (timer) clearInterval(timer);
  timer = null;
  if (!active) return;
  timer = setInterval(() => void refreshLogs(), REFRESH_MS);
}

function onVisibilityChange(): void {
  if (document.visibilityState === 'visible') void refreshLogs();
}

export async function refreshLogs(force = false): Promise<void> {
  if (!browser) return;
  if (!force && document.visibilityState !== 'visible') return;
  inFlight?.abort();
  const controller = new AbortController();
  inFlight = controller;

  let minutes = 60;
  logsState.update((state) => {
    minutes = state.minutes;
    return { ...state, loading: true };
  });

  try {
    const result = await fetchLogs(minutes, controller.signal);
    if (controller.signal.aborted) return;
    logsState.update((state) => ({
      ...state,
      equipment: result.data.equipment,
      clientsSyslog: result.data.clientsSyslog,
      clientsOptical: result.data.clientsOptical,
      warnings: result.data.warnings,
      scanned: result.data.scanned,
      truncated: result.data.truncated,
      error: null,
      lastUpdate: new Date().toISOString(),
      source: result.source
    }));
  } catch (error) {
    if (controller.signal.aborted) return;
    logsState.update((state) => ({ ...state, error: friendly(error) }));
  } finally {
    if (!controller.signal.aborted) logsState.update((state) => ({ ...state, loading: false }));
  }
}

export function setLogsWindow(minutes: number): Promise<void> {
  logsState.update((state) => ({ ...state, minutes }));
  return refreshLogs(true);
}

export function startLogsPolling(): void {
  if (!browser) return;
  subscribers += 1;
  if (subscribers > 1) return;
  active = true;
  document.addEventListener('visibilitychange', onVisibilityChange);
  schedule();
  void refreshLogs(true);
}

export function stopLogsPolling(): void {
  if (!browser) return;
  subscribers = Math.max(0, subscribers - 1);
  if (subscribers > 0) return;
  active = false;
  if (timer) clearInterval(timer);
  timer = null;
  inFlight?.abort();
  inFlight = null;
  document.removeEventListener('visibilitychange', onVisibilityChange);
}
