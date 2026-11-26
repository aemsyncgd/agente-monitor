/** Orquestación de endpoints: snapshot, configuración y administración. */
import { envConfig } from '$lib/config/env';
import { ApiError, apiFetch, apiWithDemo, isBackendDegraded, type RequestOptions } from './client';
import * as demo from './demo';
import {
  adaptAnomalies,
  adaptInventory,
  adaptLegacyTvConfig,
  adaptMikrotikMetrics,
  adaptOltMetrics,
  adaptOptical,
  adaptPing,
  adaptSeriesHistory,
  appendDiscoveredDevices,
  mergeConfig,
  slug,
  trafficSeriesFromHistories,
  type Inventory
} from './adapters';
import {
  TRAFFIC_CACHE_MS,
  TRAFFIC_RANGE_KEY,
  TRAFFIC_SOURCES
} from '$lib/config/traffic';
import type {
  AccessEntry,
  ApiResult,
  DashboardConfig,
  DashboardSnapshot,
  DataSource,
  DeviceRef,
  LinkInfo,
  MikrotikInfo,
  PingTarget,
  SeriesInfo,
  SummaryInfo,
  TvTokenInfo
} from '$lib/types';

const CONFIG_KEY = 'agente-monitor.config.v1';
const ACCESS_KEY = 'agente-monitor.access.v1';
const TOKENS_KEY = 'agente-monitor.tv-tokens.v1';

function localRead<T>(key: string, fallback: T): T {
  if (typeof localStorage === 'undefined') return fallback;
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function localWrite<T>(key: string, value: T): void {
  if (typeof localStorage === 'undefined') return;
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // ignored
  }
}

export function cachedConfig(): DashboardConfig {
  // En modo estricto NUNCA se siembra configuración demo (evita datos falsos).
  return localRead<DashboardConfig>(CONFIG_KEY, envConfig.demoMode ? demo.demoConfig() : demo.emptyConfig());
}

function buildLinks(ping: PingTarget[], mikrotiks: MikrotikInfo[]): LinkInfo[] {
  const routers = ping.filter((target) => target.type === 'mikrotik').slice(0, 10);
  if (!routers.length) return [];
  const core = mikrotiks[0]?.name ?? 'CORE';
  return routers.map((target, index) => ({
    id: `link:${target.id}`,
    name: `Enlace ${core} ↔ ${target.name}`,
    from: core,
    to: target.name,
    status: target.status,
    latencyMs: target.latencyMs,
    lossPct: target.lossPct,
    updatedAt: new Date().toISOString(),
    rxBps: index === 0 ? 0 : undefined
  }));
}

function buildSummary(
  snapshot: Pick<DashboardSnapshot, 'devices' | 'onus' | 'alerts' | 'ping' | 'olts' | 'links'>
): SummaryInfo {
  const devices = snapshot.devices;
  const health: SummaryInfo['health'] = devices.some((device) => device.status === 'critical')
    ? 'critical'
    : devices.some((device) => device.status === 'warning')
      ? 'warning'
      : devices.length
        ? 'ok'
        : 'unknown';
  const onusTotal = snapshot.onus.length || snapshot.olts.reduce((sum, olt) => sum + (olt.onusTotal ?? 0), 0);
  const latencies = snapshot.ping.map((target) => target.latencyMs ?? 0).filter((value) => value > 0);
  const throughput = snapshot.links.reduce((sum, link) => sum + (link.rxBps ?? 0), 0);
  return {
    health,
    generatedAt: new Date().toISOString(),
    totalDevices: devices.length,
    onlineDevices: devices.filter((device) => device.status === 'ok').length,
    offlineDevices: devices.filter((device) => device.status === 'critical').length,
    totalOnus: onusTotal,
    onlineOnus: snapshot.onus.filter((onu) => onu.status === 'online').length,
    opticalAlerts: snapshot.onus.filter((onu) => onu.status !== 'online').length,
    avgLatencyMs: latencies.length ? Number((latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(1)) : undefined,
    throughputBps: throughput || undefined,
    criticalAlerts: snapshot.alerts.filter((alert) => alert.severity === 'critical').length,
    warningAlerts: snapshot.alerts.filter((alert) => alert.severity === 'warning').length
  };
}

let trafficCache: { at: number; series: SeriesInfo[] } | null = null;

/**
 * Series reales de tráfico del backbone. Se consultan por separado porque el
 * endpoint legacy `/mikrotik/interfaces/history` no entrega datos, y se cachean
 * 5 min para no repetir dos queries de 1 día en cada tick de 10 s.
 */
async function fetchTrafficSeries(
  inventory: Inventory,
  signal?: AbortSignal
): Promise<{ series: SeriesInfo[]; warnings: string[] }> {
  if (envConfig.demoMode) return { series: [], warnings: [] };
  if (trafficCache && Date.now() - trafficCache.at < TRAFFIC_CACHE_MS) {
    return { series: trafficCache.series, warnings: [] };
  }

  const groups: Array<{ label: string; rows: unknown[] }> = [];
  const warnings: string[] = [];
  for (const source of TRAFFIC_SOURCES) {
    const device = inventory.mikrotiks.find(
      (item) => item.name === source.deviceName || item.ip === source.deviceName
    );
    if (!device?.ip) {
      warnings.push(`Tráfico: ${source.deviceName} no está en el inventario.`);
      continue;
    }
    for (const interfaceName of source.interfaces) {
      const params = new URLSearchParams({
        device_type: 'mikrotik',
        device_ip: device.ip,
        device_name: device.name,
        interface_name: interfaceName,
        range_key: TRAFFIC_RANGE_KEY
      });
      try {
        const payload = await apiFetch<{ points?: unknown[] }>(
          `/api/v1/traffic/history?${params.toString()}`,
          { signal, timeoutMs: 12_000 }
        );
        groups.push({
          label: `${device.name} · ${interfaceName}`,
          rows: Array.isArray(payload.points) ? payload.points : []
        });
      } catch {
        warnings.push(`Serie de tráfico no disponible: ${interfaceName}.`);
      }
    }
  }

  const series = trafficSeriesFromHistories(groups);
  if (series.length) trafficCache = { at: Date.now(), series };
  return { series, warnings };
}

/** Una sola pasada de refresco para todas las vistas (bajo consumo en TV). */
export async function fetchSnapshot(signal?: AbortSignal): Promise<ApiResult<DashboardSnapshot>> {
  const options: RequestOptions = { signal };
  const [inventory, ping, oltMetrics, optical, mikrotikMetrics, history, anomalies] = await Promise.all([
    apiWithDemo('/api/devices/all', demo.demoInventoryPayload, options),
    apiWithDemo('/api/ping/status', demo.demoPing, options),
    apiWithDemo('/api/v1/metrics/olt?hours=24', demo.demoOlts, options),
    apiWithDemo('/api/v1/metrics/optical?hours=24', demo.demoOnus, options),
    apiWithDemo('/api/v1/metrics/mikrotik?hours=24', demo.demoMikrotiks, options),
    apiWithDemo('/api/v1/metrics/mikrotik/interfaces/history?device_name=VIDANET-BACKBONE&minutes=30&every=30s', demo.demoSeries, options),
    apiWithDemo('/api/v1/anomalies/recent?limit=20', demo.demoAlerts, options)
  ]);

  const parts = [inventory, ping, oltMetrics, optical, mikrotikMetrics, history, anomalies];
  const source: DataSource = parts.some((part) => part.source === 'demo') ? 'demo' : 'real';
  const paths = [
    '/api/devices/all',
    '/api/ping/status',
    '/api/v1/metrics/olt',
    '/api/v1/metrics/optical',
    '/api/v1/metrics/mikrotik',
    '/api/v1/metrics/mikrotik/interfaces/history',
    '/api/v1/anomalies/recent'
  ];
  const warnings = parts
    .map((part, index) => (part.source === 'demo' ? `Datos simulados en ${paths[index]}` : ''))
    .filter(Boolean);

  const adaptedInventory = adaptInventory(inventory.data);
  const traffic = await fetchTrafficSeries(adaptedInventory, signal);
  const olts = adaptOltMetrics(oltMetrics.data, adaptedInventory.olts);
  const mikrotiks = adaptMikrotikMetrics(mikrotikMetrics.data, adaptedInventory.mikrotiks);
  const onus = adaptOptical(optical.data, source === 'demo' ? demo.demoOnus() : []);
  const pingRows = adaptPing(ping.data);
  const alerts = adaptAnomalies(anomalies.data);
  const series = [
    ...adaptSeriesHistory(history.data, source === 'demo' ? demo.demoSeries() : []),
    ...traffic.series
  ];
  const devices: DeviceRef[] = adaptedInventory.devices.length
    ? adaptedInventory.devices
    : [...mikrotiks, ...olts];
  const links = source === 'demo' ? demo.demoLinks() : buildLinks(pingRows, mikrotiks);

  const snapshot: DashboardSnapshot = {
    source,
    fetchedAt: new Date().toISOString(),
    summary: buildSummary({ devices, onus, alerts, ping: pingRows, olts, links }),
    devices,
    mikrotiks,
    olts,
    links,
    ping: pingRows,
    onus,
    alerts,
    series,
    warnings: [...warnings, ...traffic.warnings]
  };
  return { data: snapshot, source };
}

export async function fetchConfig(signal?: AbortSignal): Promise<ApiResult<DashboardConfig>> {
  const base = cachedConfig();
  const tryBackend = !isBackendDegraded();

  if (tryBackend) {
    try {
      const raw = await apiFetch<unknown>('/api/dashboard/config', { signal, timeoutMs: envConfig.demoTimeoutMs });
      const merged = mergeConfig(base, raw);
      localWrite(CONFIG_KEY, merged);
      return { data: merged, source: 'real' };
    } catch {
      // El contrato nuevo aún no existe: se intenta el endpoint legacy.
    }
    try {
      const legacy = await apiFetch<unknown>('/api/tv/config', { signal, timeoutMs: envConfig.demoTimeoutMs });
      const merged = adaptLegacyTvConfig(legacy, base);
      localWrite(CONFIG_KEY, merged);
      return { data: merged, source: 'real' };
    } catch {
      if (!envConfig.demoMode) {
        throw new ApiError(0, 'network', 'No se pudo cargar la configuración del dashboard.');
      }
    }
  }
  return { data: base, source: 'demo' };
}

export async function saveConfig(config: DashboardConfig): Promise<DataSource> {
  localWrite(CONFIG_KEY, config);
  if (envConfig.demoMode && isBackendDegraded()) return 'demo';
  try {
    await apiFetch('/api/dashboard/config', { method: 'PUT', body: config });
    return 'real';
  } catch (error) {
    if (!envConfig.demoMode) throw error;
    return 'demo';
  }
}

export async function fetchAccessList(signal?: AbortSignal): Promise<ApiResult<AccessEntry[]>> {
  return apiWithDemo('/api/admin/access', () => localRead<AccessEntry[]>(ACCESS_KEY, demo.demoAccess()), { signal });
}

export async function fetchTvTokens(signal?: AbortSignal): Promise<ApiResult<TvTokenInfo[]>> {
  return apiWithDemo('/api/admin/tv-tokens', () => localRead<TvTokenInfo[]>(TOKENS_KEY, demo.demoTvTokens()), { signal });
}

export async function putAccessEntry(entry: AccessEntry, remove = false): Promise<DataSource> {
  const current = localRead<AccessEntry[]>(ACCESS_KEY, demo.demoAccess());
  const next = remove
    ? current.filter((item) => item.email !== entry.email)
    : [...current.filter((item) => item.email !== entry.email), entry];
  if (envConfig.demoMode) localWrite(ACCESS_KEY, next);
  if (envConfig.demoMode && isBackendDegraded()) return 'demo';
  try {
    await apiFetch(remove ? `/api/admin/access/${encodeURIComponent(entry.email)}` : '/api/admin/access', {
      method: remove ? 'DELETE' : 'PUT',
      body: remove ? undefined : entry
    });
    return 'real';
  } catch (error) {
    if (!envConfig.demoMode) throw error;
    return 'demo';
  }
}

/** En producción el backend genera el secreto; el front solo recibe el prefijo. */
export async function generateTvToken(label: string, view: 'backbone' | 'olts' | 'all'): Promise<TvTokenInfo> {
  if (!envConfig.demoMode || !isBackendDegraded()) {
    try {
      return await apiFetch<TvTokenInfo>('/api/admin/tv-tokens', {
        method: 'POST',
        body: { label, view }
      });
    } catch (error) {
      if (!envConfig.demoMode) throw error;
    }
  }
  const token: TvTokenInfo = {
    id: `tvtok-${Date.now()}`,
    label,
    tokenPrefix: `tv_demo_${Math.random().toString(36).slice(2, 6)}…`,
    view,
    revoked: false
  };
  await putTvToken(token);
  return token;
}

export async function putTvToken(token: TvTokenInfo, remove = false): Promise<DataSource> {
  const current = localRead<TvTokenInfo[]>(TOKENS_KEY, demo.demoTvTokens());
  const next = remove
    ? current.map((item) => (item.id === token.id ? { ...item, revoked: true } : item))
    : [...current.filter((item) => item.id !== token.id), token];
  if (envConfig.demoMode) localWrite(TOKENS_KEY, next);
  if (envConfig.demoMode && isBackendDegraded()) return 'demo';
  try {
    await apiFetch(remove ? `/api/admin/tv-tokens/${encodeURIComponent(token.id)}/revoke` : '/api/admin/tv-tokens', {
      method: remove ? 'POST' : 'PUT',
      body: remove ? undefined : token
    });
    return 'real';
  } catch (error) {
    if (!envConfig.demoMode) throw error;
    return 'demo';
  }
}

export function deviceIdFor(name: string, kind: 'olt' | 'mikrotik'): string {
  return `${kind}:${slug(name)}`;
}
