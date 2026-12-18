/**
 * Traduce las respuestas actuales de FastAPI (y los datos demo) al modelo
 * canónico del dashboard. Ningún adapter lanza excepciones: un cambio de
 * esquema degrada a valores seguros en lugar de romper la pantalla.
 */
import { TRAFFIC_MAX_POINTS } from '$lib/config/traffic';
import type {
  AlertInfo,
  ClientLogCategory,
  ClientLogEvent,
  ClientLogEventType,
  ClientOnuEventType,
  ClientPppoeEventType,
  DashboardConfig,
  DeviceRef,
  EquipmentLogEvent,
  EquipmentLogGroup,
  Health,
  LegacyTvConfig,
  LogSeverity,
  MikrotikInfo,
  NodeInfo,
  OnuInfo,
  OltInfo,
  PingTarget,
  ScanningConfig,
  SeriesInfo,
  SeriesPoint,
  LogFilters
} from '$lib/types';

type Row = Record<string, unknown>;

const row = (value: unknown): Row =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? (value as Row) : {};

export function pick(source: Row, keys: string[], fallback?: unknown): unknown {
  for (const key of keys) {
    if (source[key] !== undefined && source[key] !== null) return source[key];
  }
  return fallback;
}

export const text = (value: unknown, fallback = ''): string => {
  if (typeof value === 'string') return value.slice(0, 300);
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  return fallback;
};

export const number = (value: unknown, fallback = 0): number => {
  const parsed = typeof value === 'string' ? Number(value) : value;
  return typeof parsed === 'number' && Number.isFinite(parsed) ? parsed : fallback;
};

export function toHealth(value: unknown): Health {
  if (typeof value === 'number') {
    if (value === 1) return 'ok';
    if (value === 0) return 'critical';
    return 'unknown';
  }
  if (typeof value === 'boolean') return value ? 'ok' : 'critical';
  const raw = text(value).toLowerCase();
  if (['ok', 'up', 'online', 'healthy', 'upnable', '1', '3', 'activo'].includes(raw)) return 'ok';
  if (['down', 'offline', 'critical', 'error', '0', '2'].includes(raw)) return 'critical';
  if (['warn', 'warning', 'degraded', 'degradado'].includes(raw)) return 'warning';
  return 'unknown';
}

export function toIso(value: unknown, fallback = new Date().toISOString()): string {
  if (typeof value === 'number') {
    const ms = value < 1e12 ? value * 1000 : value;
    return new Date(ms).toISOString();
  }
  if (typeof value === 'string') {
    const parsed = new Date(value);
    if (!Number.isNaN(parsed.getTime())) return parsed.toISOString();
  }
  return fallback;
}

export function toEpochSeconds(value: unknown, fallback = Date.now() / 1000): number {
  if (typeof value === 'number') return value < 1e12 ? value : value / 1000;
  if (typeof value === 'string') {
    const parsed = new Date(value).getTime();
    if (!Number.isNaN(parsed)) return parsed / 1000;
  }
  return fallback;
}

export const slug = (value: string): string => value.toLowerCase().replace(/[^a-z0-9]+/g, '-');

export function rowsOf(payload: unknown): Row[] {
  if (Array.isArray(payload)) return payload.map(row);
  const bag = row(payload);
  const candidates = bag.data ?? bag.targets ?? bag.rows ?? bag.items;
  if (Array.isArray(candidates)) return candidates.map(row);
  return [];
}

export function adaptNodes(payload: unknown): NodeInfo[] {
  return rowsOf(payload)
    .filter((item) => text(pick(item, ['name', 'hostname'])).length > 0)
    .map((item) => {
      const olts = Array.isArray(item.olts)
        ? (item.olts as unknown[])
            .map(row)
            .map((olt) => ({
              hostname: text(pick(olt, ['hostname', 'name', 'ip'])),
              ip: text(pick(olt, ['ip', 'olt_ip']))
            }))
        : [];
      return {
        name: text(pick(item, ['name', 'hostname'])),
        description: text(pick(item, ['description', 'desc'])),
        status: toHealth(pick(item, ['status', 'estado'], 'unknown')),
        intervalSeconds: number(pick(item, ['interval_seconds', 'intervalSeconds']), 0),
        mikrotikCount: number(pick(item, ['mikrotik_count', 'mikrotikCount']), 0),
        oltCount: number(pick(item, ['olt_count', 'oltCount']), 0),
        olts
      };
    });
}

function isCanonical(value: unknown, kind?: string): boolean {
  const item = row(value);
  if (typeof item.id !== 'string' || typeof item.name !== 'string') return false;
  if (kind) return item.kind === kind;
  return ['olt', 'mikrotik', 'host'].includes(text(item.kind));
}

// ── Inventario ────────────────────────────────────────────────────────────────

export interface Inventory {
  devices: DeviceRef[];
  mikrotiks: MikrotikInfo[];
  olts: OltInfo[];
}

export function adaptInventory(payload: unknown): Inventory {
  const bag = row(payload);
  const rawMikrotiks = Array.isArray(bag.mikrotiks) ? bag.mikrotiks.map(row) : [];
  const rawOlts = Array.isArray(bag.olts) ? bag.olts.map(row) : [];
  const rawDevices = Array.isArray(payload) ? (payload as unknown[]).map(row) : [];

  const mikrotiks: MikrotikInfo[] = (rawMikrotiks.length ? rawMikrotiks : rawDevices.filter((d) => text(d.kind) === 'mikrotik')).map(
    (item, index) => {
      if (isCanonical(item, 'mikrotik')) return item as unknown as MikrotikInfo;
      const ip = text(pick(item, ['ip', 'device_ip', 'address']));
      const name = text(pick(item, ['hostname', 'name', 'device_name'], `MK-${ip || index + 1}`));
      return {
        id: `mk:${slug(ip || name)}`,
        kind: 'mikrotik',
        name,
        ip,
        node: text(pick(item, ['node', 'nodo'])),
        role: text(pick(item, ['role', 'rol'], 'sin-rol')),
        model: text(pick(item, ['modelo', 'model'])),
        status: toHealth(pick(item, ['status', 'state'])),
        discoveredAt: toIso(pick(item, ['discovered_at'])),
        source: 'real'
      };
    }
  );

  const olts: OltInfo[] = (rawOlts.length ? rawOlts : rawDevices.filter((d) => text(d.kind) === 'olt')).map((item, index) => {
    if (isCanonical(item, 'olt')) return item as unknown as OltInfo;
    const ip = text(pick(item, ['ip', 'device_ip', 'address']));
    const name = text(pick(item, ['hostname', 'name', 'device_name', 'olt_name'], `OLT-${ip || index + 1}`));
    return {
      id: `olt:${slug(ip || name)}`,
      kind: 'olt',
      name,
      ip,
      node: text(pick(item, ['node', 'nodo'])),
      model: text(pick(item, ['modelo', 'model'], 'VSOL')),
      ponPorts: number(pick(item, ['pon_count', 'pon_ports']), 8),
      status: toHealth(pick(item, ['status', 'state'])),
      discoveredAt: toIso(pick(item, ['discovered_at'])),
      source: 'real'
    };
  });

  return {
    devices: [...mikrotiks, ...olts],
    mikrotiks,
    olts
  };
}

// ── Ping / ICMP ───────────────────────────────────────────────────────────────

export function adaptPing(payload: unknown): PingTarget[] {
  const items = rowsOf(payload);
  return items.map((item, index) => {
    if (typeof item.id === 'string' && typeof item.name === 'string') return item as unknown as PingTarget;
    const ip = text(pick(item, ['ip', 'address', 'host']));
    const name = text(pick(item, ['name', 'hostname'], ip || `target-${index + 1}`));
    return {
      id: `ping:${slug(ip || name)}`,
      name,
      ip,
      type: text(pick(item, ['type', 'target_type'], 'host')),
      enabled: pick(item, ['enabled']) !== false,
      status: toHealth(pick(item, ['status'])),
      latencyMs: number(pick(item, ['latency', 'latency_ms', 'latency_ms_avg']), 0),
      lossPct: number(pick(item, ['loss', 'loss_pct', 'packet_loss_pct']), 0)
    };
  });
}

// ── Métricas de equipos ───────────────────────────────────────────────────────

export function adaptMikrotikMetrics(payload: unknown, base: MikrotikInfo[]): MikrotikInfo[] {
  const items = rowsOf(payload);
  if (!items.length) return base;
  return items.map((item, index) => {
    if (isCanonical(item, 'mikrotik')) return item as unknown as MikrotikInfo;
    const name = text(pick(item, ['device_name', 'name', 'hostname']));
    const found = base.find((device) => device.name === name || device.ip === text(pick(item, ['ip'])));
    const fallback: MikrotikInfo = found ?? {
      id: `mk:${slug(name || String(index))}`,
      kind: 'mikrotik',
      name: name || `MK-${index + 1}`,
      status: 'unknown',
      discoveredAt: new Date().toISOString(),
      source: 'real'
    };
    return {
      ...fallback,
      status:
        pick(item, ['online', 'status']) !== undefined
          ? toHealth(pick(item, ['online', 'status']))
          : fallback.status,
      cpuPct: number(pick(item, ['cpu_pct', 'cpu_load', 'cpu', 'cpu_usage', 'cpu_usage_pct']), fallback.cpuPct ?? 0),
      memoryPct: number(
        pick(item, ['memory_pct', 'memory_percent', 'mem_pct', 'memory', 'mem_usage']),
        fallback.memoryPct ?? 0
      ),
      tempC: number(pick(item, ['temperature', 'temp_c', 'temp']), fallback.tempC ?? 0),
      uptime: text(pick(item, ['uptime', 'uptime_string']), fallback.uptime ?? ''),
      uptimeHw: number(pick(item, ['uptime_hw']), fallback.uptimeHw ?? 0),
      uptimeNet: number(pick(item, ['uptime_net']), fallback.uptimeNet ?? 0),
      rxBps: number(pick(item, ['rx_bps', 'rx']), fallback.rxBps ?? 0),
      txBps: number(pick(item, ['tx_bps', 'tx']), fallback.txBps ?? 0),
      firmware: text(pick(item, ['firmware']), fallback.firmware ?? ''),
      serial: text(pick(item, ['serial']), fallback.serial ?? ''),
      sysDescr: text(pick(item, ['sys_descr', 'sysDescr']), fallback.sysDescr ?? ''),
      pppoeOnline: number(pick(item, ['pppoe_online']), fallback.pppoeOnline ?? 0),
      pppoeTotal: number(pick(item, ['pppoe_total']), fallback.pppoeTotal ?? 0),
      freeMemoryBytes: number(pick(item, ['free_memory', 'free_memory_bytes']), fallback.freeMemoryBytes ?? 0),
      time: text(pick(item, ['time']), fallback.time ?? '')
    };
  });
}

export function adaptOltMetrics(payload: unknown, base: OltInfo[]): OltInfo[] {
  const items = rowsOf(payload);
  if (!items.length) return base;
  return items.map((item, index) => {
    if (isCanonical(item, 'olt')) return item as unknown as OltInfo;
    const name = text(pick(item, ['olt_name', 'device_name', 'name', 'hostname']));
    const found = base.find((device) => device.name === name || device.ip === text(pick(item, ['ip'])));
    const fallback: OltInfo = found ?? {
      id: `olt:${slug(name || String(index))}`,
      kind: 'olt',
      name: name || `OLT-${index + 1}`,
      status: 'unknown',
      discoveredAt: new Date().toISOString(),
      source: 'real'
    };
    return {
      ...fallback,
      cpuPct: number(pick(item, ['cpu_pct', 'cpu', 'cpu_usage']), fallback.cpuPct ?? 0),
      memoryPct: number(pick(item, ['memory_pct', 'mem_pct', 'memory']), fallback.memoryPct ?? 0),
      tempC: number(pick(item, ['temperature', 'temp_c', 'temp']), fallback.tempC ?? 0),
      onusOnline: number(pick(item, ['onus_online', 'online_onus', 'onu_online']), fallback.onusOnline ?? 0),
      onusTotal: number(pick(item, ['onus_total', 'total_onus', 'onu_count']), fallback.onusTotal ?? 0),
      rxBps: number(pick(item, ['rx_bps', 'rx']), fallback.rxBps ?? 0),
      txBps: number(pick(item, ['tx_bps', 'tx']), fallback.txBps ?? 0),
      modelo: text(pick(item, ['modelo', 'model']), fallback.modelo ?? ''),
      sysName: text(pick(item, ['sys_name', 'sysName']), fallback.sysName ?? ''),
      uptime: number(pick(item, ['uptime']), fallback.uptime ?? 0),
      time: text(pick(item, ['time']), fallback.time ?? ''),
      node: text(pick(item, ['nodo', 'node']), fallback.node ?? '')
    };
  });
}

export function adaptOptical(payload: unknown, base: OnuInfo[]): OnuInfo[] {
  const items = rowsOf(payload);
  return items.map((item, index) => {
    if (typeof item.id === 'string' && typeof item.serial === 'string' && typeof item.oltName === 'string') {
      return item as unknown as OnuInfo;
    }
    const serial = text(pick(item, ['onu_serial', 'serial', 'serial_number'], `ONU-${index + 1}`));
    const oltName = text(pick(item, ['olt_name', 'device_name', 'olt']));
    const found = base.find((onu) => onu.serial === serial);
    const statusValue = pick(item, ['status', 'onu_status']);
    const status: OnuInfo['status'] =
      statusValue === 3 || text(statusValue) === 'online'
        ? 'online'
        : statusValue === 2 || text(statusValue) === 'degraded'
          ? 'degraded'
          : statusValue === undefined
            ? (found?.status ?? 'online')
            : 'offline';
    return {
      id: found?.id ?? `onu:${slug(oltName)}:${slug(serial)}`,
      oltId: found?.oltId ?? `olt:${slug(oltName)}`,
      oltName: oltName || found?.oltName || 'OLT',
      ponPort: text(pick(item, ['pon_port', 'port']), found?.ponPort ?? '-'),
      serial,
      mac: text(pick(item, ['mac', 'mac_address']), found?.mac ?? ''),
      customer: text(pick(item, ['customer', 'cliente', 'nombre']), found?.customer ?? ''),
      rxPowerDbm: number(pick(item, ['rx_power', 'rx_power_dbm', 'rx']), found?.rxPowerDbm ?? 0),
      txPowerDbm: number(pick(item, ['tx_power', 'tx_power_dbm', 'tx']), found?.txPowerDbm ?? 0),
      distanceKm: number(pick(item, ['distance', 'distance_km']), found?.distanceKm ?? 0),
      status,
      lastSeen: toIso(pick(item, ['time', 'last_seen']), found?.lastSeen ?? new Date().toISOString())
    };
  });
}

// ── Alertas / anomalías ───────────────────────────────────────────────────────

export function adaptAnomalies(payload: unknown): AlertInfo[] {
  const items = rowsOf(payload).slice(0, 60);
  const seen = new Map<string, number>();
  return items.map((item, index) => {
    if (typeof item.id === 'string' && typeof item.title === 'string' && typeof item.timestamp === 'string' && typeof item.severity === 'string') {
      return item as unknown as AlertInfo;
    }
    const type = text(pick(item, ['anomaly_type', 'type', 'severity']), 'warning');
    const rx = number(pick(item, ['rx_power', 'rx_power_dbm']), 0);
    const explicitSeverity = text(pick(item, ['severity']));
    const severity: AlertInfo['severity'] =
      explicitSeverity === 'critical' || type === 'critical' || (rx !== 0 && rx < -28.5)
        ? 'critical'
        : explicitSeverity === 'info' || type === 'info'
          ? 'info'
          : 'warning';
    const olt = text(pick(item, ['olt_name', 'device_name']), 'OLT');
    const serial = text(pick(item, ['onu_serial', 'serial']));
    const description = text(pick(item, ['description', 'detail', 'message']));
    const title = text(pick(item, ['title'])) || description || `Anomalia optica en ${olt}${serial ? ` · ${serial}` : ''}`;
    const iface = text(pick(item, ['interface_name', 'pon_port']));
    const alertKind = text(pick(item, ['alert_kind'])) || (/DOWN \(ifOperStatus=2\)/.test(description) ? 'interface_down' : '');
    const detail =
      text(pick(item, ['detail'])) ||
      (alertKind === 'interface_down'
        ? [iface ? `Puerto ${iface}` : '', text(pick(item, ['interface_type']))].filter(Boolean).join(' · ') || description
        : serial
          ? `Rx ${rx.toFixed(1)} dBm · PON ${text(pick(item, ['pon_port']), '-')}`
          : description || undefined);
    const baseId = `anomaly:${alertKind || 'opt'}:${slug(olt)}:${slug(iface || serial || 'na')}:${text(pick(item, ['time', 'timestamp']))}`;
    const n = (seen.get(baseId) ?? 0) + 1;
    seen.set(baseId, n);
    const id = n === 1 ? baseId : `${baseId}:${n}`;
    return {
      id,
      severity,
      source: olt,
      title,
      detail,
      deviceId: `olt:${slug(olt)}`,
      timestamp: toIso(pick(item, ['time', 'timestamp']))
    };
  });
}

// ── Logs de equipos y clientes (syslog) ───────────────────────────────────────

/** Tipos de evento de ONU que pertenecen a la sección Clientes. */
export const CLIENT_ONU_TYPES: ClientOnuEventType[] = [
  'dying_gasp',
  'port_los',
  'offline',
  'online',
  'bip8',
  'register',
  'deregister'
];

/** Sesiones y credenciales PPPoE de abonados: también son eventos de cliente. */
export const CLIENT_PPPOE_TYPES: ClientPppoeEventType[] = [
  'auth_fail',
  'pppoe_conn',
  'pppoe_auth',
  'pppoe_close'
];

function isClientOnuType(value: string): value is ClientOnuEventType {
  return (CLIENT_ONU_TYPES as string[]).includes(value);
}

function isClientPppoeType(value: string): value is ClientPppoeEventType {
  return (CLIENT_PPPOE_TYPES as string[]).includes(value);
}

/**
 * Distingue una sesión PPPoE de abonado de un inicio de sesión administrativo.
 * "VN123 logged in, 10.0.2.30 from AA:BB..." es cliente; "user czwisp logged
 * in via api" es administración del equipo.
 */
function isPppoeSessionLog(item: Row): boolean {
  const tag = text(pick(item, ['tag', 'program'])).toLowerCase();
  const sample = text(pick(item, ['sample', 'message']));
  if (tag.includes('pppoe')) return true;
  return /\blogged\s+(?:in|out)\b.*\bfrom\s+\S+/i.test(sample) && !/\bvia\s+\w+/i.test(sample);
}

/**
 * Un evento es de cliente si describe una ONU o una sesión/credencial PPPoE.
 * El resto (netwatch, enlaces, configuración, administración) es de equipos.
 */
function isClientLogEvent(item: Row): boolean {
  const type = text(pick(item, ['type']), 'generic');
  if (isClientOnuType(type) || isClientPppoeType(type)) return true;
  if (type === 'login' || type === 'logout') return isPppoeSessionLog(item);
  const sample = text(pick(item, ['sample', 'message']));
  return type === 'generic' && /^pppoe\b/i.test(sample);
}

function clientCategory(item: Row): ClientLogCategory {
  const type = text(pick(item, ['type']), 'generic');
  return isClientOnuType(type) ? 'ONU' : 'PPPoE';
}

function logSeverity(value: unknown): LogSeverity {
  const raw = text(value).toLowerCase();
  if (raw === 'danger' || raw === 'high' || raw === 'critical' || raw === 'crit') return 'critical';
  if (raw === 'warning' || raw === 'warn') return 'warning';
  return 'info';
}

function logGroup(value: unknown): EquipmentLogGroup {
  const raw = text(value).toLowerCase();
  if (raw === 'mikrotik' || raw === 'olt') return raw;
  return 'other';
}

function syslogRows(payload: unknown): Row[] {
  const bag = row(payload);
  const events = bag.events;
  if (Array.isArray(events)) return events.map(row);
  return rowsOf(payload);
}

/** Eventos funcionales de equipos; los de ONU y PPPoE van a Clientes. */
export function adaptSyslogEvents(payload: unknown): EquipmentLogEvent[] {
  return syslogRows(payload)
    .map((item): EquipmentLogEvent | null => {
      if (isClientLogEvent(item)) return null;
      const type = text(pick(item, ['type']), 'generic');
      const device = text(pick(item, ['device', 'device_name', 'device_ip', 'host']), 'Equipo');
      const lastSeen = toIso(pick(item, ['last_seen', 'lastSeen', 'timestamp']));
      const title = text(pick(item, ['title']), `Evento de ${device}`);
      return {
        id: text(pick(item, ['key']), `syslog:${device}:${type}:${lastSeen}`),
        severity: logSeverity(pick(item, ['sev', 'severity'])),
        device,
        deviceIp: text(pick(item, ['device_ip'])) || undefined,
        type,
        title,
        sample: text(pick(item, ['sample', 'message'])),
        count: Math.max(1, number(pick(item, ['count']), 1)),
        firstSeen: toIso(pick(item, ['first_seen']), lastSeen),
        lastSeen,
        group: logGroup(pick(item, ['group']))
      } satisfies EquipmentLogEvent;
    })
    .filter((item): item is EquipmentLogEvent => item !== null);
}

/** Eventos que afectan a clientes: ONU (LOS, Offline, Dying Gasp, BIP8...) y
 *  sesiones/credenciales PPPoE de abonados. */
export function adaptClientLogEventsFromSyslog(payload: unknown): ClientLogEvent[] {
  return syslogRows(payload)
    .map((item): ClientLogEvent | null => {
      if (!isClientLogEvent(item)) return null;
      const type = text(pick(item, ['type']), 'generic');
      const category = clientCategory(item);
      const device = text(pick(item, ['device', 'device_name', 'device_ip', 'host']), 'Equipo');
      const pon = text(pick(item, ['pon_port']));
      const subject = text(pick(item, ['subject', 'user']));
      const sample = text(pick(item, ['sample', 'message']));
      let title = text(pick(item, ['title']), `Evento de ONU en ${device}`);
      if (isPppoeSessionLog(item)) {
        if (type === 'login') title = 'Sesión PPPoE iniciada';
        else if (type === 'logout') title = 'Sesión PPPoE cerrada';
        else if (type === 'generic') title = 'Conexión PPPoE duplicada';
      }
      return {
        id: text(pick(item, ['key']), `syslog:${device}:${type}:${text(pick(item, ['last_seen']))}`),
        severity: logSeverity(pick(item, ['sev', 'severity'])),
        device,
        deviceIp: text(pick(item, ['device_ip'])) || undefined,
        type: type as ClientLogEventType,
        category,
        title,
        detail: [
          category === 'PPPoE' && subject ? `Usuario ${subject}` : '',
          pon ? `PON ${pon}` : '',
          sample
        ]
          .filter(Boolean)
          .join(' · '),
        count: Math.max(1, number(pick(item, ['count']), 1)),
        lastSeen: toIso(pick(item, ['last_seen', 'lastSeen', 'timestamp'])),
        group: logGroup(pick(item, ['group']))
      } satisfies ClientLogEvent;
    })
    .filter((item): item is ClientLogEvent => item !== null);
}

/**
 * Equipos sin respuesta ICMP en este momento. El syslog no siempre llega de
 * los MikroTik/OLT caídos, así que el estado de ping completa la sección
 * Equipos con las fallas activas (p. ej. una sede completa sin enlace).
 */
export function adaptPingDownEvents(payload: unknown): EquipmentLogEvent[] {
  const bag = row(payload);
  const items = Array.isArray(bag.targets) ? bag.targets : rowsOf(payload);
  const now = new Date().toISOString();
  return items
    .map((item): EquipmentLogEvent | null => {
      if (item.enabled === false) return null;
      if (number(pick(item, ['status']), 1) !== 0) return null;
      const device = text(pick(item, ['name']), 'Equipo');
      const ip = text(pick(item, ['ip']));
      const loss = number(pick(item, ['loss']), 100);
      const type = text(pick(item, ['type'])).toLowerCase();
      return {
        id: `ping:${device}:${ip}`,
        severity: 'critical',
        device,
        deviceIp: ip || undefined,
        type: 'ping_down',
        title: 'Equipo sin respuesta (ping)',
        sample: [ip ? `IP ${ip}` : '', `Pérdida ${loss}%`, 'Estado actual']
          .filter(Boolean)
          .join(' · '),
        count: 1,
        firstSeen: now,
        lastSeen: now,
        group: type === 'olt' ? 'olt' : 'mikrotik'
      } satisfies EquipmentLogEvent;
    })
    .filter((item): item is EquipmentLogEvent => item !== null);
}

// ── Series temporales ─────────────────────────────────────────────────────────

export function adaptSeriesHistory(payload: unknown, fallback: SeriesInfo[]): SeriesInfo[] {
  const items = rowsOf(payload);
  if (!items.length) return fallback;
  if (Array.isArray(items[0].points)) return items as unknown as SeriesInfo[];

  const grouped = new Map<string, SeriesPoint[]>();
  for (const item of items.slice(0, 2000)) {
    const iface = text(pick(item, ['interface', 'interface_name', 'ifname', 'name']), 'tráfico');
    const metricField = pick(item, ['rx_bps', 'latency_ms', 'value', 'rx_power']);
    if (metricField === undefined) continue;
    const points = grouped.get(iface) ?? [];
    points.push({ time: toEpochSeconds(pick(item, ['time', 'timestamp'])), value: number(metricField) });
    grouped.set(iface, points);
  }
  return Array.from(grouped.entries())
    .map(([label, points]) => ({
      id: `series:${slug(label)}`,
      label,
      unit: label.toLowerCase().includes('latency') ? 'ms' : 'bps',
      points: points.sort((a, b) => a.time - b.time).slice(-180)
    }))
    .slice(0, 8);
}

/**
 * Agrega las historias reales de `/api/v1/traffic/history` de varias interfaces.
 * Alinea por timestamp y produce tráfico total, Rx y Tx en bps.
 */
export interface TrafficGroup {
  label: string;
  name?: string;
  rows: unknown[];
}

/** Identificador estable y legible para la serie por interfaz. */
export function trafficSeriesId(label: string): string {
  const slug = label
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9_]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return `traffic:${slug || 'interface'}`;
}

export function trafficSeriesFromHistories(groups: TrafficGroup[]): SeriesInfo[] {
  const total = new Map<number, number>();
  const rx = new Map<number, number>();
  const tx = new Map<number, number>();
  const perGroup = new Map<string, { rx: Map<number, number>; tx: Map<number, number> }>();
  const add = (target: Map<number, number>, time: number, value: number): void => {
    if (!Number.isFinite(time) || !Number.isFinite(value)) return;
    target.set(time, (target.get(time) ?? 0) + value);
  };

  for (const group of groups) {
    const local = perGroup.get(group.label) ?? { rx: new Map<number, number>(), tx: new Map<number, number>() };
    perGroup.set(group.label, local);
    for (const raw of group.rows) {
      const item = row(raw);
      const time = toEpochSeconds(pick(item, ['time', '_time']), Number.NaN);
      const inbound = number(pick(item, ['rx_bps']), 0);
      const outbound = number(pick(item, ['tx_bps']), 0);
      add(rx, time, inbound);
      add(tx, time, outbound);
      add(total, time, inbound + outbound);
      add(local.rx, time, inbound);
      add(local.tx, time, outbound);
    }
  }

  const points = (map: Map<number, number>): SeriesPoint[] =>
    Array.from(map.entries())
      .sort(([a], [b]) => a - b)
      .slice(-TRAFFIC_MAX_POINTS)
      .map(([time, value]) => ({ time, value }));

  const definitions: Array<{ id: string; label: string; unit: string; points: SeriesPoint[] }> = [
    { id: 'traffic', label: 'Tráfico total (Rx+Tx)', unit: 'bps', points: points(total) },
    { id: 'traffic-rx', label: 'Tráfico entrante (Rx)', unit: 'bps', points: points(rx) },
    { id: 'traffic-tx', label: 'Tráfico saliente (Tx)', unit: 'bps', points: points(tx) }
  ];
  for (const group of groups) {
    const local = perGroup.get(group.label);
    if (!local) continue;
    const baseId = trafficSeriesId(group.label);
    definitions.push({
      id: `${baseId}-rx`,
      label: group.label,
      unit: 'Gbps',
      points: points(local.rx).map((point) => ({ time: point.time, value: point.value / 1e9 }))
    });
    definitions.push({
      id: `${baseId}-tx`,
      label: `${group.label} (Tx)`,
      unit: 'Gbps',
      points: points(local.tx).map((point) => ({ time: point.time, value: point.value / 1e9 }))
    });
  }
  return definitions.filter((series) => series.points.length > 1);
}

// ── Configuración dinámica ────────────────────────────────────────────────────

const clamp = (value: number, min: number, max: number, fallback: number): number =>
  Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : fallback;

/** Valores seguros de escaneo, usados cuando una config antigua no trae `scanning`. */
export const DEFAULT_SCANNING: ScanningConfig = {
  scanIntervalSeconds: 300,
  walkDelaySeconds: 1,
  parallelOltScans: 3,
  snmpTimeoutSeconds: 15,
  maxRetries: 2,
  g2bModeEnabled: true,
  batchSizeG2B: 16
};

/** Tipos de log de equipos (syslog MikroTik / switch / OLT) que el panel puede mostrar. */
export const LOG_EQUIPMENT_TYPES: string[] = [
  'generic',
  // Tipos emitidos por /api/v1/syslog/events y por el estado de ping.
  'ping_down',
  'link_down',
  'link_up',
  'netwatch_down',
  'netwatch_up',
  'config_change',
  'login',
  'logout',
  'interface',
  'pppoe',
  'system',
  'script',
  'firewall',
  'dhcp',
  'ospf',
  'bgp',
  'netwatch',
  'wireless',
  'radius',
  'l2tp',
  'sstp',
  'pptp',
  'wireguard',
  'vrrp',
  'mpls',
  'queue',
  'hotspot',
  'userman',
  'swos',
  'cdp',
  'lldp',
  'sflow',
  'accounting',
  'dns',
  'ntp',
  'snmp',
  'ping',
  'traceroute',
  'health',
  'temperature',
  'sfp',
  'poe',
  'routerboard'
];

/** Tipos de evento de cliente (ONU / PPPoE / óptica) que el panel puede mostrar. */
export const LOG_CLIENT_TYPES: string[] = [
  // ONU
  'dying_gasp',
  'port_los',
  'offline',
  'online',
  'bip8',
  'register',
  'deregister',
  // PPPoE
  'auth_fail',
  'pppoe_conn',
  'pppoe_auth',
  'pppoe_close',
  // Otros
  'optical',
  'login',
  'logout',
  'generic'
];

/** Valores por defecto: todos los tipos de log visibles. */
export const DEFAULT_LOG_FILTERS: LogFilters = {
  equipment: Object.fromEntries(LOG_EQUIPMENT_TYPES.map((t) => [t, true])),
  clients: Object.fromEntries(LOG_CLIENT_TYPES.map((t) => [t, true]))
};

/** Asegura que todo config tenga `logFilters` completo (configs antiguas sin la sección). */
export function normalizeLogFilters<T extends DashboardConfig>(config: T): T {
  const raw = row((config as { logFilters?: unknown }).logFilters);
  const equipment = row(raw.equipment);
  const clients = row(raw.clients);
  return {
    ...config,
    logFilters: {
      equipment: {
        ...DEFAULT_LOG_FILTERS.equipment,
        ...(typeof equipment === 'object' && equipment !== null ? equipment : {})
      },
      clients: {
        ...DEFAULT_LOG_FILTERS.clients,
        ...(typeof clients === 'object' && clients !== null ? clients : {})
      }
    }
  };
}

/**
 * Toda config en circulación debe tener `scanning` completo: las guardadas antes
 * de existir esta sección y las adaptadas de /api/tv/config no lo incluyen.
 */
export function normalizeScanning<T extends DashboardConfig>(config: T): T {
  const raw = row((config as { scanning?: unknown }).scanning);
  const withScanning = {
    ...config,
    scanning: {
      scanIntervalSeconds: clamp(number(raw.scanIntervalSeconds, DEFAULT_SCANNING.scanIntervalSeconds), 10, 600, DEFAULT_SCANNING.scanIntervalSeconds),
      walkDelaySeconds: clamp(number(raw.walkDelaySeconds, DEFAULT_SCANNING.walkDelaySeconds), 0, 10, DEFAULT_SCANNING.walkDelaySeconds),
      parallelOltScans: clamp(number(raw.parallelOltScans, DEFAULT_SCANNING.parallelOltScans), 1, 10, DEFAULT_SCANNING.parallelOltScans),
      snmpTimeoutSeconds: clamp(number(raw.snmpTimeoutSeconds, DEFAULT_SCANNING.snmpTimeoutSeconds), 5, 60, DEFAULT_SCANNING.snmpTimeoutSeconds),
      maxRetries: clamp(number(raw.maxRetries, DEFAULT_SCANNING.maxRetries), 1, 5, DEFAULT_SCANNING.maxRetries),
      g2bModeEnabled: raw.g2bModeEnabled === undefined ? DEFAULT_SCANNING.g2bModeEnabled : Boolean(raw.g2bModeEnabled),
      batchSizeG2B: clamp(number(raw.batchSizeG2B, DEFAULT_SCANNING.batchSizeG2B), 8, 32, DEFAULT_SCANNING.batchSizeG2B)
    }
  };
  return normalizeLogFilters(withScanning);
}

export function mergeConfig<T extends DashboardConfig>(base: T, incoming: unknown): T {
  const patch = row(incoming);
  const baseTv = base.tv;
  const patchTv = row(patch.tv);
  const thresholds = row(patch.thresholds);
  const notifications = row(patch.notifications);
  return normalizeScanning({
    ...base,
    version: number(patch.version, base.version),
    updatedAt: text(patch.updatedAt, base.updatedAt),
    refreshSeconds: clamp(number(patch.refreshSeconds, base.refreshSeconds), 2, 3600, 10),
    thresholds: {
      opticalMinDbm: number(thresholds.opticalMinDbm, base.thresholds.opticalMinDbm),
      opticalCriticalDbm: number(thresholds.opticalCriticalDbm, base.thresholds.opticalCriticalDbm),
      latencyWarnMs: number(thresholds.latencyWarnMs, base.thresholds.latencyWarnMs),
      latencyCriticalMs: number(thresholds.latencyCriticalMs, base.thresholds.latencyCriticalMs),
      lossWarnPct: number(thresholds.lossWarnPct, base.thresholds.lossWarnPct)
    },
    notifications: {
      enabled: notifications.enabled === undefined ? base.notifications.enabled : Boolean(notifications.enabled),
      channel: text(notifications.channel, base.notifications.channel ?? '')
    },
    tv: {
      refreshSeconds: clamp(number(patchTv.refreshSeconds, baseTv.refreshSeconds), 2, 3600, 10),
      theme: patchTv.theme === 'dark' || patchTv.theme === 'high-contrast' ? patchTv.theme : baseTv.theme,
      showClock: patchTv.showClock === undefined ? baseTv.showClock : Boolean(patchTv.showClock),
      columns: clamp(number(patchTv.columns, baseTv.columns), 1, 4, 2),
      fontScale: clamp(number(patchTv.fontScale, baseTv.fontScale), 0.8, 1.6, 1),
      hideCursorMs: clamp(number(patchTv.hideCursorMs, baseTv.hideCursorMs), 1000, 120_000, 8000)
    },
    widgets: Array.isArray(patch.widgets) ? (patch.widgets as T['widgets']) : base.widgets,
    devices: Array.isArray(patch.devices) ? (patch.devices as T['devices']) : base.devices
  });
}

const LEGACY_TV_DEFAULTS = {
  wan1_interface: '1sfp-sfpplus3-WAN_3-UPSTREAM',
  wan2_interface: 'vlan251_UPSTREAM',
  wan2_sfp_physical: '1sfp-sfpplus1-WAN_1-UPSTREAM'
};

/** Adaptación del endpoint legacy /api/tv/config al modelo dinámico (idempotente). */
export function adaptLegacyTvConfig(payload: unknown, base: DashboardConfig): DashboardConfig {
  const legacy = row(payload);
  const seconds = number(legacy.refresh_seconds, base.tv.refreshSeconds);
  const selectedRaw = Array.isArray(legacy.selected_interfaces)
    ? (legacy.selected_interfaces as unknown[]).map((value) => text(value)).filter(Boolean)
    : [];
  const selected = [...new Set(selectedRaw)];
  const legacyTv: LegacyTvConfig = {
    wan1_interface: text(legacy.wan1_interface) || LEGACY_TV_DEFAULTS.wan1_interface,
    wan2_interface: text(legacy.wan2_interface) || LEGACY_TV_DEFAULTS.wan2_interface,
    wan2_sfp_physical: text(legacy.wan2_sfp_physical) || LEGACY_TV_DEFAULTS.wan2_sfp_physical,
    selected_interfaces: selected,
    refresh_seconds: clamp(seconds, 2, 3600, 10)
  };
  const previous = new Map(
    base.widgets
      .filter((widget) => widget.key.startsWith('interface:'))
      .map((widget) => [widget.key, widget])
  );
  const interfacesWidgets: DashboardConfig['widgets'] = selected.map((name, index) =>
    previous.get(`interface:${name}`) ?? {
      id: `w-iface:${slug(name)}`,
      key: `interface:${name}`,
      label: name,
      type: 'chart',
      unit: 'bps',
      color: '#60a5fa',
      visible: true,
      views: ['backbone', 'tv/backbone'],
      order: 100 + index,
      enabled: true,
      deviceId: `mk:${slug(legacyTv.wan1_interface)}`
    }
  );
  return normalizeScanning({
    ...base,
    updatedAt: new Date().toISOString(),
    tv: { ...base.tv, refreshSeconds: legacyTv.refresh_seconds },
    legacyTv,
    widgets: interfacesWidgets.length
      ? [...base.widgets.filter((widget) => !widget.key.startsWith('interface:')), ...interfacesWidgets]
      : base.widgets
  });
}

/** Inverso de adaptLegacyTvConfig: guarda la config de la SPA en /api/tv/config. */
export function toLegacyTvConfig(config: DashboardConfig): LegacyTvConfig {
  const legacy = config.legacyTv;
  const selected = [...new Set(
    config.widgets
      .filter((widget) => widget.key.startsWith('interface:'))
      .map((widget) => widget.key.slice('interface:'.length))
      .filter(Boolean)
  )];
  return {
    wan1_interface: legacy?.wan1_interface || LEGACY_TV_DEFAULTS.wan1_interface,
    wan2_interface: legacy?.wan2_interface || LEGACY_TV_DEFAULTS.wan2_interface,
    wan2_sfp_physical: legacy?.wan2_sfp_physical || LEGACY_TV_DEFAULTS.wan2_sfp_physical,
    selected_interfaces: selected,
    refresh_seconds: clamp(config.tv.refreshSeconds, 2, 3600, 10)
  };
}

/** Anexa equipos descubiertos con valores por defecto seguros (sin editar código). */
export function appendDiscoveredDevices(config: DashboardConfig, discovered: DeviceRef[]): DashboardConfig {
  const known = new Set(config.devices.map((device) => device.id));
  const additions = discovered.filter((device) => device.id && !known.has(device.id));
  if (!additions.length) return config;

  const newDevices = [...config.devices, ...additions].map((device) => ({
    ...device,
    source: config.devices.find((d) => d.id === device.id)?.source ?? device.source
  }));
  const newWidgets = additions
    .filter((device) => device.kind !== 'host')
    .map<DashboardConfig['widgets'][number]>((device) => ({
      id: `auto:${device.id}`,
      key: `device:${device.id}`,
      label: device.name,
      type: 'status',
      unit: device.kind === 'olt' ? 'OLT' : 'router',
      color: device.kind === 'olt' ? '#34d399' : '#60a5fa',
      visible: true,
      views: device.kind === 'olt' ? ['olts', 'tv/olts'] : ['backbone', 'tv/backbone'],
      order: 200 + config.widgets.length,
      enabled: true,
      deviceId: device.id
    }));

  return {
    ...config,
    devices: newDevices,
    widgets: [...config.widgets, ...newWidgets],
    updatedAt: new Date().toISOString()
  };
}
