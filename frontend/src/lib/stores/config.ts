import { get, writable } from 'svelte/store';
import { cachedConfig, fetchConfig, saveConfig } from '$lib/api/endpoints';
import { appendDiscoveredDevices } from '$lib/api/adapters';
import type { DashboardConfig, DataSource, DeviceRef, LogFilters, Thresholds, TvVisualConfig, WidgetConfig } from '$lib/types';

export const dashboardConfig = writable<DashboardConfig>(cachedConfig());
export const configSource = writable<DataSource>('demo');
export const configState = writable<{ loading: boolean; saving: boolean; error: string | null }>({
  loading: false,
  saving: false,
  error: null
});

export async function initDashboardConfig(): Promise<void> {
  configState.update((state) => ({ ...state, loading: true, error: null }));
  try {
    const result = await fetchConfig();
    dashboardConfig.set(result.data);
    configSource.set(result.source);
  } catch (error) {
    configState.set({ loading: false, saving: false, error: friendly(error) });
    return;
  }
  configState.update((state) => ({ ...state, loading: false }));
}

/** Anexa automáticamente equipos nuevos con valores por defecto seguros. */
export function appendDevices(devices: DeviceRef[]): void {
  const before = get(dashboardConfig);
  const after = appendDiscoveredDevices(before, devices);
  if (after === before) return;
  dashboardConfig.set(after);
  void persistConfig();
}

let saveTimer: ReturnType<typeof setTimeout> | null = null;

export function schedulePersist(): void {
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    saveTimer = null;
    void persistConfig();
  }, 500);
}

export async function persistConfig(): Promise<void> {
  configState.update((state) => ({ ...state, saving: true, error: null }));
  try {
    const source = await saveConfig(get(dashboardConfig));
    configSource.set(source);
  } catch (error) {
    configState.update((state) => ({ ...state, error: friendly(error) }));
  } finally {
    configState.update((state) => ({ ...state, saving: false }));
  }
}

export function updateWidget(id: string, patch: Partial<WidgetConfig>): void {
  dashboardConfig.update((config) => ({
    ...config,
    updatedAt: new Date().toISOString(),
    widgets: config.widgets.map((widget) => (widget.id === id ? { ...widget, ...patch } : widget))
  }));
}

export function updateThreshold(key: keyof Thresholds, value: number): void {
  dashboardConfig.update((config) => ({
    ...config,
    updatedAt: new Date().toISOString(),
    thresholds: { ...config.thresholds, [key]: value }
  }));
}

export function updateTv(patch: Partial<TvVisualConfig>): void {
  dashboardConfig.update((config) => ({
    ...config,
    updatedAt: new Date().toISOString(),
    tv: { ...config.tv, ...patch }
  }));
}

export function updateLogFilters(patch: Partial<LogFilters>): void {
  dashboardConfig.update((config) => ({
    ...config,
    updatedAt: new Date().toISOString(),
    logFilters: {
      equipment: { ...config.logFilters.equipment, ...patch.equipment },
      clients: { ...config.logFilters.clients, ...patch.clients }
    }
  }));
}

export function friendly(error: unknown): string {
  return error instanceof Error ? error.message.slice(0, 180) : 'Error inesperado.';
}
