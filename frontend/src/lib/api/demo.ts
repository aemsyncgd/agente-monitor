/**
 * Datos simulados deterministas para arranque inmediato y pruebas de UI.
 * Se usan SOLO cuando PUBLIC_DEMO_MODE=true y el backend no responde; el estado
 * source='demo' se propaga hasta el badge visible de la interfaz.
 */
import type {
  AccessEntry,
  AlertInfo,
  DashboardConfig,
  DashboardSnapshot,
  DeviceRef,
  LinkInfo,
  MikrotikInfo,
  OnuInfo,
  OltInfo,
  PingTarget,
  SeriesInfo,
  SummaryInfo,
  TvTokenInfo
} from '$lib/types';
import { DEFAULT_SCANNING, DEFAULT_LOG_FILTERS } from './adapters';
import { countOfflineDevices } from '$lib/devices/topology';

function mulberry32(seed: number): () => number {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const round = (value: number, digits = 1): number => Number(value.toFixed(digits));
const minuteBase = (): number => Math.floor(Date.now() / 60_000) * 60_000;
const slug = (value: string): string => value.toLowerCase().replace(/[^a-z0-9]+/g, '-');

const oltSeeds = [
  { name: 'OLT-NOC-01', ip: '10.10.0.5', node: 'NOC-CORE', model: 'V1600G2B', status: 'ok' as const, pon: 16 },
  { name: 'OLT-NORTE-02', ip: '10.10.4.5', node: 'NODO-NORTE', model: 'V1600G1', status: 'warning' as const, pon: 8 },
  { name: 'OLT-SUR-01', ip: '10.10.8.5', node: 'NODO-SUR', model: 'V1600G2B', status: 'ok' as const, pon: 16 },
  { name: 'OLT-OESTE-03', ip: '10.10.12.5', node: 'NODO-OESTE', model: 'V1600G0B', status: 'ok' as const, pon: 8 }
];

const mkSeeds = [
  { name: 'VIDANET-BACKBONE', ip: '10.10.0.1', node: 'NOC-CORE', role: 'principal', status: 'ok' as const },
  { name: 'MK-NORTE-CCR', ip: '10.10.4.1', node: 'NODO-NORTE', role: 'distribucion', status: 'ok' as const },
  { name: 'MK-SUR-CCR', ip: '10.10.8.1', node: 'NODO-SUR', role: 'distribucion', status: 'ok' as const },
  { name: 'MK-OESTE-RB', ip: '10.10.12.1', node: 'NODO-OESTE', role: 'secundario', status: 'warning' as const },
  { name: 'MK-EDGE-RESERVA', ip: '10.10.0.2', node: 'NOC-CORE', role: 'respaldo', status: 'ok' as const }
];

export function demoOlts(): OltInfo[] {
  const rng = mulberry32(20261126);
  return oltSeeds.map((seed, index) => ({
    id: `olt:${slug(seed.name)}`,
    kind: 'olt',
    name: seed.name,
    ip: seed.ip,
    node: seed.node,
    model: seed.model,
    status: seed.status,
    ponPorts: seed.pon,
    cpuPct: round(18 + rng() * 22),
    memoryPct: round(35 + rng() * 25),
    tempC: round(38 + rng() * 9),
    onusTotal: seed.pon * 12,
    onusOnline: seed.pon * 12 - (index === 1 ? 5 : index === 3 ? 1 : 0),
    opticalWarnings: index === 1 ? 3 : index === 0 ? 1 : 0,
    discoveredAt: new Date(minuteBase() - 86_400_000).toISOString(),
    source: 'demo'
  }));
}

export function demoMikrotiks(): MikrotikInfo[] {
  const rng = mulberry32(77123);
  return mkSeeds.map((seed, index) => ({
    id: `mk:${slug(seed.name)}`,
    kind: 'mikrotik',
    name: seed.name,
    ip: seed.ip,
    node: seed.node,
    role: seed.role,
    model: index === 0 ? 'CCR2004-1G-12S+2XS' : 'RB5009UG+S+IN',
    status: seed.status,
    cpuPct: round(12 + rng() * 30),
    memoryPct: round(28 + rng() * 28),
    tempC: round(41 + rng() * 12),
    uptime: `${12 + index * 7}d ${2 + index}h`,
    latencyMs: round(3 + rng() * (index === 3 ? 60 : 12)),
    lossPct: index === 3 ? 1.8 : round(rng() * 0.4, 2),
    rxBps: round((240 + rng() * 480) * 1_000_000, 0),
    txBps: round((90 + rng() * 210) * 1_000_000, 0),
    discoveredAt: new Date(minuteBase() - 172_800_000).toISOString(),
    source: 'demo'
  }));
}

export function demoDevices(): DeviceRef[] {
  return [...demoMikrotiks(), ...demoOlts()];
}

export function demoLinks(): LinkInfo[] {
  const now = new Date(minuteBase()).toISOString();
  const seeds = [
    ['Enlace NOC ↔ Norte', 'VIDANET-BACKBONE', 'MK-NORTE-CCR', 'ok', 8.4, 0.1],
    ['Enlace NOC ↔ Sur', 'VIDANET-BACKBONE', 'MK-SUR-CCR', 'ok', 6.1, 0.0],
    ['Enlace NOC ↔ Oeste', 'VIDANET-BACKBONE', 'MK-OESTE-RB', 'warning', 52.3, 1.8],
    ['Upstream WAN 1', 'VIDANET-BACKBONE', 'ISP-UPSTREAM-1', 'ok', 4.2, 0.0],
    ['Upstream WAN 2', 'VIDANET-BACKBONE', 'ISP-UPSTREAM-2', 'ok', 5.7, 0.2],
    ['Core ↔ OLT NOC', 'VIDANET-BACKBONE', 'OLT-NOC-01', 'ok', 2.1, 0.0]
  ] as const;
  return seeds.map(([name, from, to, status, latencyMs, lossPct], index) => ({
    id: `link:${slug(name)}`,
    name,
    from,
    to,
    status,
    latencyMs,
    lossPct,
    rxBps: round((300 + index * 74) * 1_000_000, 0),
    txBps: round((110 + index * 32) * 1_000_000, 0),
    updatedAt: now
  }));
}

export function demoPing(): PingTarget[] {
  const devices = demoDevices();
  const extra = [
    { name: '8.8.8.8', ip: '8.8.8.8', type: 'dns' },
    { name: '1.1.1.1', ip: '1.1.1.1', type: 'dns' }
  ];
  return [
    ...devices.map((device, index) => ({
      id: `ping:${device.id}`,
      name: device.name,
      ip: device.ip ?? '0.0.0.0',
      type: device.kind,
      enabled: true,
      status: device.status,
      latencyMs: round(3 + ((index * 7) % 18)),
      lossPct: device.status === 'warning' ? 1.8 : 0
    })),
    ...extra.map((target) => ({
      id: `ping:${slug(target.ip)}`,
      name: target.name,
      ip: target.ip,
      type: target.type,
      enabled: true,
      status: 'ok' as const,
      latencyMs: round(11 + (target.ip === '8.8.8.8' ? 3 : 5)),
      lossPct: 0
    }))
  ];
}

export function demoOnus(): OnuInfo[] {
  const rng = mulberry32(424242);
  const rows: OnuInfo[] = [];
  demoOlts().forEach((olt, oi) => {
    for (let i = 1; i <= 12; i += 1) {
      const degraded = (oi === 1 && (i === 3 || i === 7 || i === 11)) || (oi === 3 && i === 5);
      const offline = oi === 1 && i === 12;
      const rxPowerDbm = round(-20.5 - rng() * 5.2 - (degraded ? 3.1 : 0));
      rows.push({
        id: `onu:${olt.id}:${i}`,
        oltId: olt.id,
        oltName: olt.name,
        ponPort: `1/1/${oi + 1}`,
        serial: `VSOL${String(oi + 1).padStart(2, '0')}${String(i).padStart(3, '0')}A1`,
        mac: `00:1A:2B:${String(oi + 1).padStart(2, '0')}:${String(i).padStart(2, '0')}:${String(20 + i).toUpperCase()}`,
        customer: `Cliente ${String.fromCharCode(65 + oi)}${String(i).padStart(2, '0')}`,
        rxPowerDbm,
        txPowerDbm: round(1.5 + rng() * 2.2),
        distanceKm: round(0.8 + rng() * 8.4, 2),
        status: offline ? 'offline' : degraded ? 'degraded' : 'online',
        lastSeen: new Date(minuteBase() - (offline ? 180 * 60_000 : i * 60_000)).toISOString()
      });
    }
  });
  return rows;
}

export function demoAlerts(): AlertInfo[] {
  const base = minuteBase();
  const seeds: Array<[AlertInfo['severity'], string, string, string, number]> = [
    ['critical', 'OLT-NORTE-02', 'Potencia óptica crítica en ONU VSOL0200307A1', 'Rx -29.1 dBm por debajo del umbral (-27.0 dBm)', 3],
    ['warning', 'MK-OESTE-RB', 'Latencia elevada en enlace NOC ↔ Oeste', '52 ms sostenidos, pérdida 1.8%', 7],
    ['warning', 'OLT-NORTE-02', 'ONU desconectada en PON 1/1/2', 'Última señal hace 3 h', 14],
    ['warning', 'OLT-NOC-01', 'Anomalía óptica intermitente', 'Variación de 3.8 dBm en ventana de 15 min', 22],
    ['info', 'VIDANET-BACKBONE', 'Conmutación WAN verificada', 'WAN 2 activa tras prueba programada', 41],
    ['info', 'OLT-SUR-01', 'Alta nueva en PON 1/1/3', 'ONU registrada y autenticada', 58],
    ['info', 'MK-NORTE-CCR', 'Actualización de vecinos SNMP', 'Inventario sincronizado', 92]
  ];
  return seeds.map(([severity, device, title, detail, minutes], index) => ({
    id: `alert:demo:${index}`,
    severity,
    source: device,
    title,
    detail,
    deviceId: device,
    timestamp: new Date(base - minutes * 60_000).toISOString()
  }));
}

export function demoSeries(): SeriesInfo[] {
  const base = minuteBase();
  const rngLat = mulberry32(11);
  const rngOpt = mulberry32(22);
  const rngTraffic = mulberry32(33);
  const make = (
    id: string,
    label: string,
    unit: string,
    center: number,
    amplitude: number,
    rng: () => number
  ): SeriesInfo => ({
    id,
    label,
    unit,
    points: Array.from({ length: 60 }, (_, i) => ({
      time: base - (59 - i) * 300_000,
      value: round(center + Math.sin(i / 5) * amplitude + (rng() - 0.5) * amplitude * 0.8)
    }))
  });
  return [
    make('latency', 'Latencia backbone', 'ms', 14, 5, rngLat),
    make('optical', 'Potencia Rx OLT-NORTE-02', 'dBm', -21.4, 1.6, rngOpt),
    make('traffic', 'Tráfico agregado', 'bps', 820_000_000, 180_000_000, rngTraffic)
  ];
}

export function demoConfig(): DashboardConfig {
  const now = new Date(minuteBase()).toISOString();
  const devices = demoDevices();
  const widgets: DashboardConfig['widgets'] = [
    {
      id: 'w-health', key: 'summary.health', label: 'Estado general', type: 'status', color: '#34d399',
      visible: true, views: ['home', 'tv/backbone', 'tv/olts'], order: 1, enabled: true
    },
    {
      id: 'w-devices', key: 'summary.devices', label: 'Equipos en línea', type: 'metric', unit: 'equipos', color: '#60a5fa',
      visible: true, views: ['home', 'tv/backbone', 'tv/olts'], order: 2, enabled: true
    },
    {
      id: 'w-onus', key: 'summary.onus', label: 'ONUs en línea', type: 'metric', unit: 'ONUs', color: '#a78bfa',
      visible: true, views: ['home', 'tv/olts'], order: 3, enabled: true
    },
    {
      id: 'w-alerts', key: 'alerts.recent', label: 'Alertas recientes', type: 'table', color: '#fbbf24',
      visible: true, views: ['home', 'tv/backbone', 'tv/olts'], order: 4, enabled: true
    },
    {
      id: 'w-summary-latency', key: 'summary.latency', label: 'Latencia media', type: 'metric', unit: 'ms', color: '#60a5fa',
      visible: true, views: ['home', 'tv/backbone'], order: 5, enabled: true
    },
    {
      id: 'w-summary-traffic', key: 'summary.traffic', label: 'Tráfico backbone', type: 'metric', unit: 'bps', color: '#34d399',
      visible: true, views: ['home', 'tv/backbone'], order: 6, enabled: true
    },
    {
      id: 'w-summary-alerts', key: 'summary.alerts', label: 'Alertas activas', type: 'metric', color: '#fbbf24',
      visible: true, views: ['home', 'tv/backbone', 'tv/olts'], order: 7, enabled: true
    },
    {
      id: 'w-latency', key: 'series.latency', label: 'Latencia backbone', type: 'chart', unit: 'ms', color: '#60a5fa',
      visible: true, views: ['home', 'backbone', 'tv/backbone'], order: 8, enabled: true,
      deviceId: devices.find((d) => d.kind === 'mikrotik')?.id
    },
    {
      id: 'w-optical', key: 'series.optical', label: 'Potencia óptica', type: 'chart', unit: 'dBm', color: '#34d399',
      visible: true, views: ['olts', 'tv/olts'], order: 9, enabled: true,
      deviceId: devices.find((d) => d.kind === 'olt')?.id,
      thresholds: { opticalMinDbm: -27, opticalCriticalDbm: -29 }
    }
  ];
  return {
    version: 1,
    updatedAt: now,
    refreshSeconds: 10,
    thresholds: {
      opticalMinDbm: -27,
      opticalCriticalDbm: -29,
      latencyWarnMs: 40,
      latencyCriticalMs: 100,
      lossWarnPct: 2
    },
    notifications: { enabled: true, channel: 'telegram' },
    tv: {
      refreshSeconds: 10,
      theme: 'high-contrast',
      showClock: true,
      columns: 2,
      fontScale: 1,
      hideCursorMs: 8000
    },
    widgets,
    devices,
    scanning: { ...DEFAULT_SCANNING },
    logFilters: DEFAULT_LOG_FILTERS
  };
}

/** Config segura para modo estricto: sin equipos ni datos simulados. */
export function emptyConfig(): DashboardConfig {
  const base = demoConfig();
  return {
    ...base,
    updatedAt: new Date().toISOString(),
    devices: [],
    widgets: base.widgets.map((widget) => ({ ...widget, deviceId: undefined })),
    scanning: base.scanning
  };
}

export function demoAccess(): AccessEntry[] {
  return [
    { email: 'admin@vidanet.local', name: 'Administración', role: 'admin', enabled: true, createdAt: '2026-01-10T08:00:00.000Z' },
    { email: 'operaciones@vidanet.local', name: 'Operaciones', role: 'operator', enabled: true, createdAt: '2026-02-03T10:30:00.000Z' },
    { email: 'visor@vidanet.local', name: 'Visor de red', role: 'viewer', enabled: true, createdAt: '2026-03-15T12:00:00.000Z' },
    { email: 'inactivo@vidanet.local', name: 'Cuenta desactivada', role: 'viewer', enabled: false, createdAt: '2026-04-01T09:00:00.000Z' }
  ];
}

export function demoTvTokens(): TvTokenInfo[] {
  return [
    { id: 'tvtok-1', label: 'TV Sala de control', tokenPrefix: 'tv_live_8f2a…', view: 'all', revoked: false },
    { id: 'tvtok-2', label: 'TV Backbone pasillo', tokenPrefix: 'tv_bb_31c9…', view: 'backbone', revoked: false },
    { id: 'tvtok-3', label: 'TV OLTs planta', tokenPrefix: 'tv_olt_7bd4…', view: 'olts', revoked: true }
  ];
}

/** Snapshot inicial para que la UI sea visible desde el primer frame en demo. */
export function demoSnapshot(): DashboardSnapshot {
  const devices = demoDevices();
  const olts = demoOlts();
  const onus = demoOnus();
  const alerts = demoAlerts();
  const ping = demoPing();
  const links = demoLinks();
  const latencies = ping.map((target) => target.latencyMs ?? 0).filter((value) => value > 0);
  const offlineDevices = countOfflineDevices(devices, ping);
  const summary: SummaryInfo = {
    health: devices.some((device) => device.status === 'critical')
      ? 'critical'
      : devices.some((device) => device.status === 'warning')
        ? 'warning'
        : 'ok',
    generatedAt: new Date().toISOString(),
    totalDevices: devices.length,
    onlineDevices: devices.filter((device) => device.status === 'ok').length,
    offlineDevices,
    totalOnus: onus.length,
    onlineOnus: onus.filter((onu) => onu.status === 'online').length,
    opticalAlerts: onus.filter((onu) => onu.status !== 'online').length,
    avgLatencyMs: Number((latencies.reduce((a, b) => a + b, 0) / Math.max(latencies.length, 1)).toFixed(1)),
    throughputBps: links.reduce((sum, link) => sum + (link.rxBps ?? 0), 0),
    criticalAlerts: alerts.filter((alert) => alert.severity === 'critical').length,
    warningAlerts: alerts.filter((alert) => alert.severity === 'warning').length
  };
  return {
    source: 'demo',
    fetchedAt: new Date().toISOString(),
    summary,
    devices,
    mikrotiks: demoMikrotiks(),
    olts,
    links,
    ping,
    onus,
    alerts,
    series: demoSeries(),
    warnings: ['Datos simulados (modo demo)']
  };
}

/** Inventario con la forma del endpoint real (/api/devices/all). */
export function demoInventoryPayload(): { mikrotiks: MikrotikInfo[]; olts: OltInfo[] } {
  return { mikrotiks: demoMikrotiks(), olts: demoOlts() };
}

/** Payload legacy simulado (útil para probar los adapters sin backend). */
export function demoLegacyTvConfig(): Record<string, unknown> {
  const config = demoConfig();
  return {
    wan1_interface: '1sfp-sfpplus3-WAN_3-UPSTREAM',
    wan2_interface: 'vlan251_UPSTREAM',
    wan2_sfp_physical: '1sfp-sfpplus1-WAN_1-UPSTREAM',
    selected_interfaces: ['ether1', 'ether2', 'vlan251_UPSTREAM'],
    refresh_seconds: config.tv.refreshSeconds
  };
}
