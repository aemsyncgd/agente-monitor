/** Orquestación de endpoints: snapshot, configuración y administración. */
import { envConfig } from '$lib/config/env';
import { countOfflineDevices } from '$lib/devices/topology';
import { ApiError, apiFetch, apiWithDemo, isBackendDegraded, type RequestOptions } from './client';
import * as demo from './demo';
import {
  adaptAnomalies,
  adaptClientLogEventsFromSyslog,
  adaptInventory,
  adaptLegacyTvConfig,
  adaptMikrotikMetrics,
  adaptOltMetrics,
  adaptOptical,
  adaptPing,
  adaptPingDownEvents,
  adaptSeriesHistory,
  adaptSyslogEvents,
  appendDiscoveredDevices,
  mergeConfig,
  adaptNodes,
  normalizeScanning,
  toLegacyTvConfig,
  slug,
  trafficSeriesFromHistories,
  type Inventory,
  type TrafficGroup
} from './adapters';
import {
  TRAFFIC_CACHE_MS,
  TRAFFIC_RANGE_KEY,
  TRAFFIC_SOURCES
} from '$lib/config/traffic';
import type {
  AccessEntry,
  AlertInfo,
  ApiResult,
  DashboardConfig,
  DashboardSnapshot,
  DataSource,
  DeviceRef,
  LinkInfo,
  LogsPayload,
  MikrotikInfo,
  NodeInfo,
  PingTarget,
  SeriesInfo,
  SummaryInfo,
  TvTokenInfo
} from '$lib/types';
import type { TvScreensDoc } from '$lib/types/tv-screens';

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
  // Una config guardada antes de existir `scanning` debe seguir siendo válida.
  return normalizeScanning(localRead<DashboardConfig>(CONFIG_KEY, envConfig.demoMode ? demo.demoConfig() : demo.emptyConfig()));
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
  // Mismo criterio que la tabla/mapa de Dispositivos: caído = no online y sin ping.
  const offlineDevices = countOfflineDevices(devices, snapshot.ping);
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
    offlineDevices,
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

  const groups: TrafficGroup[] = [];
  const warnings: string[] = [];
  for (const source of TRAFFIC_SOURCES) {
    const device = inventory.mikrotiks.find(
      (item) => item.name === source.deviceName || item.ip === source.deviceName
    );
    if (!device?.ip) {
      warnings.push(`Tráfico: ${source.deviceName} no está en el inventario.`);
      continue;
    }
    for (const sourceInterface of source.interfaces) {
      const params = new URLSearchParams({
        device_type: 'mikrotik',
        device_ip: device.ip,
        device_name: device.name,
        interface_name: sourceInterface.name,
        range_key: TRAFFIC_RANGE_KEY
      });
      try {
        const payload = await apiFetch<{ points?: unknown[] }>(
          `/api/v1/traffic/history?${params.toString()}`,
          { signal, timeoutMs: 12_000 }
        );
        groups.push({
          label: sourceInterface.label,
          name: sourceInterface.name,
          rows: Array.isArray(payload.points) ? payload.points : []
        });
      } catch {
        warnings.push(`Serie de tráfico no disponible: ${sourceInterface.name}.`);
      }
    }
  }

  const series = trafficSeriesFromHistories(groups);
  if (series.length) trafficCache = { at: Date.now(), series };
  return { series, warnings };
}

/** Inventario de nodos real para la página /nodes. */
export async function fetchNodes(signal?: AbortSignal): Promise<NodeInfo[]> {
  const payload = await apiFetch<unknown>('/api/nodes/', { signal, timeoutMs: 12_000 });
  return adaptNodes(payload);
}

/** Una sola pasada de refresco para todas las vistas (bajo consumo en TV). */
let lastGoodSnapshot: DashboardSnapshot | null = null;

type SnapshotPart<T> = { data: T; source: DataSource; failed: boolean };
async function safePart<T>(
  label: string,
  fn: () => Promise<ApiResult<T>>,
  fallback: () => T
): Promise<SnapshotPart<T>> {
  try {
    const result = await fn();
    return { data: result.data, source: result.source, failed: false };
  } catch {
    return { data: fallback(), source: 'demo', failed: true };
  }
}

export async function fetchSnapshot(signal?: AbortSignal): Promise<ApiResult<DashboardSnapshot>> {
  const options: RequestOptions = { signal };
  const prev = lastGoodSnapshot;
  const [inventoryR, pingR, oltMetricsR, opticalR, mikrotikMetricsR, historyR, anomaliesR] = await Promise.all([
    safePart('/api/devices/all', () => apiWithDemo('/api/devices/all', demo.demoInventoryPayload, { ...options, timeoutMs: 25_000 }), () => (prev ? { mikrotiks: [], olts: [] } : demo.demoInventoryPayload())),
    safePart('/api/ping/status', () => apiWithDemo('/api/ping/status', demo.demoPing, { ...options, timeoutMs: 12_000 }), () => (prev ? { targets: [] } : demo.demoPing())),
    safePart('/api/v1/metrics/olt', () => apiWithDemo('/api/v1/metrics/olt?hours=24', demo.demoOlts, { ...options, timeoutMs: 20_000 }), () => (prev ? [] : demo.demoOlts())),
    safePart('/api/v1/metrics/optical', () => apiWithDemo('/api/v1/metrics/optical?hours=24', demo.demoOnus, { ...options, timeoutMs: 25_000 }), () => (prev ? [] : demo.demoOnus())),
    safePart('/api/v1/metrics/mikrotik', () => apiWithDemo('/api/v1/metrics/mikrotik?hours=24', demo.demoMikrotiks, { ...options, timeoutMs: 15_000 }), () => (prev ? [] : demo.demoMikrotiks())),
    safePart('/api/v1/metrics/mikrotik/interfaces/history', () => apiWithDemo('/api/v1/metrics/mikrotik/interfaces/history?device_name=VIDANET-BACKBONE&minutes=30&every=30s', demo.demoSeries, { ...options, timeoutMs: 15_000 }), () => (prev ? [] : demo.demoSeries())),
    safePart('/api/v1/anomalies/recent', () => apiWithDemo('/api/v1/anomalies/recent?limit=20', demo.demoAlerts, { ...options, timeoutMs: 15_000 }), () => (prev ? [] : demo.demoAlerts()))
  ]);

  const parts = [inventoryR, pingR, oltMetricsR, opticalR, mikrotikMetricsR, historyR, anomaliesR];
  const paths = [
    '/api/devices/all',
    '/api/ping/status',
    '/api/v1/metrics/olt',
    '/api/v1/metrics/optical',
    '/api/v1/metrics/mikrotik',
    '/api/v1/metrics/mikrotik/interfaces/history',
    '/api/v1/anomalies/recent'
  ];
  const warnings: string[] = [];
  parts.forEach((part, index) => {
    if (part.failed) warnings.push(`No se pudo actualizar ${paths[index]} (se mantiene dato anterior).`);
    else if (part.source === 'demo') warnings.push(`Datos simulados en ${paths[index]}`);
  });
  const source: DataSource = parts.some((part) => part.source === 'demo' && !part.failed) ? 'demo' : 'real';

  const adaptedInventory = inventoryR.failed && prev
    ? { mikrotiks: prev.mikrotiks, olts: prev.olts, devices: prev.devices }
    : adaptInventory(inventoryR.data);
  const traffic = await fetchTrafficSeries(adaptedInventory, signal);
  const olts = oltMetricsR.failed && prev ? prev.olts : adaptOltMetrics(oltMetricsR.data, adaptedInventory.olts);
  const mikrotiks = mikrotikMetricsR.failed && prev ? prev.mikrotiks : adaptMikrotikMetrics(mikrotikMetricsR.data, adaptedInventory.mikrotiks);
  const onus = opticalR.failed && prev ? prev.onus : adaptOptical(opticalR.data, source === 'demo' && !opticalR.failed ? demo.demoOnus() : []);
  const pingRows = pingR.failed && prev ? prev.ping : adaptPing(pingR.data);
  const alerts = anomaliesR.failed && prev ? prev.alerts : adaptAnomalies(anomaliesR.data);
  const series = historyR.failed && prev
    ? [...prev.series.filter((s) => !s.id.startsWith('traffic:')), ...traffic.series]
    : [...adaptSeriesHistory(historyR.data, source === 'demo' && !historyR.failed ? demo.demoSeries() : []), ...traffic.series];
  const devices: DeviceRef[] = adaptedInventory.devices.length
    ? adaptedInventory.devices
    : [...mikrotiks, ...olts];
  const links = source === 'demo' && !pingR.failed ? demo.demoLinks() : buildLinks(pingRows, mikrotiks);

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
  lastGoodSnapshot = snapshot;
  return { data: snapshot, source };
}

/**
 * Datos de la página Logs: eventos de equipos (syslog) y de clientes
 * (eventos ONU + anomalías ópticas). Cada endpoint falla por separado para
 * que un colector caído no deje la pantalla vacía.
 */
export async function fetchLogs(minutes: number, signal?: AbortSignal): Promise<ApiResult<LogsPayload>> {
  const options: RequestOptions = { signal };
  const limit = 2000; // máximo que acepta /api/v1/syslog/events
  const [syslog, anomalies, ping] = await Promise.allSettled([
    apiWithDemo<unknown>(
      `/api/v1/syslog/events?minutes=${minutes}&limit=${limit}`,
      () => ({ events: [] as unknown[] }),
      options
    ),
    apiWithDemo<unknown>('/api/v1/anomalies/recent?limit=100', demo.demoAlerts, options),
    apiWithDemo<unknown>('/api/ping/status', () => ({ targets: [] as unknown[] }), options)
  ]);

  const warnings: string[] = [];
  let equipment: LogsPayload['equipment'] = [];
  let clientsSyslog: LogsPayload['clientsSyslog'] = [];
  let scanned = 0;
  let truncated = false;
  let source: DataSource = 'real';

  if (syslog.status === 'fulfilled') {
    const raw = syslog.value.data as Record<string, unknown> | null;
    equipment = adaptSyslogEvents(raw);
    clientsSyslog = adaptClientLogEventsFromSyslog(raw);
    scanned = typeof raw?.scanned === 'number' ? raw.scanned : 0;
    const total = typeof raw?.events_total === 'number' ? raw.events_total : 0;
    truncated = Boolean(raw?.truncated) || total > limit;
    if (syslog.value.source === 'demo') {
      source = 'demo';
      warnings.push('Datos simulados en /api/v1/syslog/events');
    }
  } else {
    warnings.push('No se pudieron cargar los logs de equipos.');
  }

  // Las fallas activas de ping se suman a Equipos. Sin esto, una sede caída
  // que no alcanza a enviar syslog (SISAL) quedaría invisible en la página.
  if (ping.status === 'fulfilled') {
    equipment = [...equipment, ...adaptPingDownEvents(ping.value.data)];
    if (ping.value.source === 'demo') {
      source = 'demo';
      warnings.push('Datos simulados en /api/ping/status');
    }
  } else {
    warnings.push('No se pudo consultar el estado de ping de los equipos.');
  }

  let clientsOptical: AlertInfo[] = [];
  if (anomalies.status === 'fulfilled') {
    const adapted = adaptAnomalies(anomalies.value.data);
    // Separar alertas de infraestructura (PON/GE down) para mostrarlas también en Equipos.
    const infra = adapted.filter(
      (a) => a.id.includes(':interface_down:') || /PON caido|Uplink GE caido|DOWN \(ifOperStatus=2\)/i.test(a.title)
    );
    const infraIds = new Set(infra.map((a) => a.id));
    clientsOptical = adapted.filter((a) => !infraIds.has(a.id));
    if (infra.length) {
      const infraAsEquipment = infra.map((a) => ({
        id: a.id,
        severity: a.severity as any,
        device: a.source,
        deviceIp: undefined,
        type: 'link_down' as any,
        title: a.title,
        sample: a.detail || a.title,
        count: 1,
        firstSeen: a.timestamp,
        lastSeen: a.timestamp,
        group: 'olt' as any,
      }));
      equipment = [...infraAsEquipment, ...equipment];
    }
    if (anomalies.value.source === 'demo') {
      source = 'demo';
      warnings.push('Datos simulados en /api/v1/anomalies/recent');
    }
  } else {
    warnings.push('No se pudieron cargar las anomalías de clientes.');
  }

  return {
    data: { equipment, clientsSyslog, clientsOptical, warnings, windowMinutes: minutes, scanned, truncated },
    source
  };
}

export async function fetchConfig(signal?: AbortSignal): Promise<ApiResult<DashboardConfig>> {
  const base = cachedConfig();
  const configTimeout = envConfig.demoMode ? envConfig.demoTimeoutMs : 10_000;

  if (!isBackendDegraded()) {
    try {
      const legacy = await apiFetch<unknown>('/api/tv/config', { signal, timeoutMs: configTimeout });
      const merged = adaptLegacyTvConfig(legacy, base);
      localWrite(CONFIG_KEY, merged);
      return { data: merged, source: 'real' };
    } catch {
      // El contrato nuevo puede existir en otros despliegues: se intenta como respaldo.
    }
    try {
      const raw = await apiFetch<unknown>('/api/dashboard/config', { signal, timeoutMs: configTimeout });
      const merged = mergeConfig(base, raw);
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
    await apiFetch('/api/tv/config', { method: 'PUT', body: toLegacyTvConfig(config) });
    return 'real';
  } catch {
    // Respaldo: despliegues que ya exponen el contrato nuevo.
  }
  try {
    await apiFetch('/api/dashboard/config', { method: 'PUT', body: config });
    return 'real';
  } catch (error) {
    if (!envConfig.demoMode) throw error;
    return 'demo';
  }
}

// Hasta que exista el nuevo sistema de autenticación, accesos y tokens de sala
// se guardan solo en este navegador: no otorgan permisos reales en el backend.
export async function fetchAccessList(_signal?: AbortSignal): Promise<ApiResult<AccessEntry[]>> {
  return { data: localRead<AccessEntry[]>(ACCESS_KEY, demo.demoAccess()), source: 'demo' };
}

export async function fetchTvTokens(_signal?: AbortSignal): Promise<ApiResult<TvTokenInfo[]>> {
  return { data: localRead<TvTokenInfo[]>(TOKENS_KEY, demo.demoTvTokens()), source: 'demo' };
}

export async function putAccessEntry(entry: AccessEntry, remove = false): Promise<DataSource> {
  const current = localRead<AccessEntry[]>(ACCESS_KEY, demo.demoAccess());
  const next = remove
    ? current.filter((item) => item.email !== entry.email)
    : [...current.filter((item) => item.email !== entry.email), entry];
  localWrite(ACCESS_KEY, next);
  return 'demo';
}

/** Genera un prefijo local; el secreto real llegará con el nuevo sistema de autenticación. */
export async function generateTvToken(label: string, view: string): Promise<TvTokenInfo> {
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
  localWrite(TOKENS_KEY, next);
  return 'demo';
}

export function deviceIdFor(name: string, kind: 'olt' | 'mikrotik'): string {
  return `${kind}:${slug(name)}`;
}

/** Documento vacío para despliegues demo sin el endpoint de pantallas. */
function emptyTvScreens(): TvScreensDoc {
  return { version: 1, screens: [], updatedAt: new Date().toISOString() };
}

/** Lee las pantallas TV; en modo demo cae a un documento vacío si el backend falla. */
export async function fetchTvScreens(signal?: AbortSignal): Promise<TvScreensDoc> {
  if (envConfig.demoMode && isBackendDegraded()) return emptyTvScreens();
  try {
    return await apiFetch<TvScreensDoc>('/api/tv/screens', { signal });
  } catch (error) {
    if (!envConfig.demoMode) throw error;
    return emptyTvScreens();
  }
}

/** Guarda el documento completo de pantallas y devuelve el canónico del backend. */
export async function saveTvScreens(doc: TvScreensDoc): Promise<TvScreensDoc> {
  return apiFetch<TvScreensDoc>('/api/tv/screens', { method: 'PUT', body: doc });
}
