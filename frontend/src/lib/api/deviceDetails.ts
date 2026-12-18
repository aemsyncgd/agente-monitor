/** Consultas bajo demanda para los modales de detalle, con caché corta por equipo. */
import { apiFetch } from './client';
import { rowsOf } from './adapters';
import { TRAFFIC_RANGES } from '$lib/config/trafficRanges';

export type DeviceRow = Record<string, unknown>;

const CACHE_MS = 5 * 60_000;
const cache = new Map<string, { at: number; value: unknown }>();
const warnings = new Map<string, string>();
const inflight = new Map<string, Promise<unknown>>();

export function clearDeviceDetailsCache(): void {
  cache.clear();
  warnings.clear();
  inflight.clear();
}

/** Avisos por equipo; sin clave no se devuelve nada para no filtrar avisos ajenos. */
export function deviceDetailsWarning(key?: string): string {
  return key ? (warnings.get(key) ?? '') : '';
}

function setWarning(key: string, message: string): void {
  if (message) warnings.set(key, message);
  else warnings.delete(key);
}

async function cached<T>(key: string, load: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < CACHE_MS) return hit.value as T;
  const pending = inflight.get(key) as Promise<T> | undefined;
  if (pending) return pending;
  const request = load()
    .then((value) => {
      if (!signal?.aborted) cache.set(key, { at: Date.now(), value });
      return value;
    })
    .finally(() => inflight.delete(key));
  inflight.set(key, request);
  return request;
}

/** Consultas del modal OLT: interfaces, potencia óptica y ubicación de clientes. */
export interface OltDetails {
  interfaces: DeviceRow[];
  power: DeviceRow[];
  clients: DeviceRow[];
}

export async function fetchOltDetails(
  oltName: string,
  signal?: AbortSignal
): Promise<OltDetails> {
  const key = `olt:${oltName}`;
  return cached(
    key,
    async () => {
      const ifaceParams = new URLSearchParams({ device_name: oltName });
      const powerParams = new URLSearchParams({ olt_name: oltName, hours: '24' });
      const clientParams = new URLSearchParams({ olt_name: oltName, hours: '6' });
      const load = async (path: string): Promise<DeviceRow[]> => {
        try {
          return rows(await apiFetch<unknown>(path, { signal, timeoutMs: 15_000 }));
        } catch (error) {
          if (signal?.aborted) throw error;
          return [];
        }
      };
      const [interfaces, power, clients] = await Promise.all([
        load(`/api/v1/metrics/olt/interfaces?${ifaceParams.toString()}`),
        load(`/api/v1/metrics/olt/power?${powerParams.toString()}`),
        load(`/api/v1/metrics/clients?${clientParams.toString()}`)
      ]);
      setWarning(
        key,
        !interfaces.length
          ? 'No se pudieron cargar los detalles de esta OLT.'
          : !power.length
            ? 'Sin lecturas ópticas recientes para esta OLT.'
            : !clients.length
              ? 'Sin ubicación de clientes para esta OLT.'
              : ''
      );
      return { interfaces, power, clients };
    },
    signal
  );
}

function rows(payload: unknown): DeviceRow[] {
  return rowsOf(payload);
}

export interface TrafficContext {
  deviceType: 'mikrotik' | 'olt';
  deviceIp: string;
  deviceName: string;
  interfaceName: string;
  interfaceIndex?: string;
  onuSerial?: string;
}

export interface InterfaceTraffic {
  points: DeviceRow[];
  daily: DeviceRow[];
}

export interface LiveTraffic {
  rx_bps: number;
  tx_bps: number;
  ok: boolean;
  error?: string;
}

/** Histórico y consumo diario de una interfaz para el rango elegido. */
export async function fetchInterfaceTraffic(
  ctx: TrafficContext,
  rangeKey: string,
  signal?: AbortSignal
): Promise<InterfaceTraffic> {
  const params = new URLSearchParams({
    device_type: ctx.deviceType,
    device_ip: ctx.deviceIp,
    device_name: ctx.deviceName,
    interface_name: ctx.interfaceName,
    range_key: TRAFFIC_RANGES[rangeKey] ? rangeKey : '1sem'
  });
  if (ctx.interfaceIndex) params.set('interface_index', ctx.interfaceIndex);
  const payload = await apiFetch<{ points?: unknown[]; daily?: unknown[] }>(
    `/api/v1/traffic/history?${params.toString()}`,
    { signal, timeoutMs: 20_000 }
  );
  return {
    points: Array.isArray(payload.points) ? (payload.points as DeviceRow[]) : [],
    daily: Array.isArray(payload.daily) ? (payload.daily as DeviceRow[]) : []
  };
}

/** Lectura SNMP instantánea; se llama cada 5 s mientras el modal está abierto. */
export async function fetchLiveTraffic(
  ctx: TrafficContext,
  signal?: AbortSignal
): Promise<LiveTraffic> {
  const params = new URLSearchParams({
    device_type: ctx.deviceType,
    device_ip: ctx.deviceIp,
    interface_name: ctx.interfaceName
  });
  if (ctx.interfaceIndex) params.set('interface_index', ctx.interfaceIndex);
  const payload = await apiFetch<LiveTraffic>(`/api/v1/traffic/live?${params.toString()}`, {
    signal,
    timeoutMs: 12_000
  });
  return payload;
}

/** Interfaces SNMP del equipo; se filtra por IP cuando el inventario comparte nombre. */
export async function fetchMikrotikInterfaces(
  deviceName: string,
  deviceIp: string,
  signal?: AbortSignal
): Promise<DeviceRow[]> {
  const key = `mikrotik:${deviceIp || deviceName}`;
  return cached(
    key,
    async () => {
      try {
        const params = new URLSearchParams({ device_name: deviceName, hours: '24' });
        const payload = await apiFetch<unknown>(`/api/v1/metrics/mikrotik/interfaces?${params.toString()}`, {
          signal,
          timeoutMs: 12_000
        });
        setWarning(key, '');
        const all = rows(payload);
        return deviceIp ? all.filter((row) => String(row.device_ip ?? '') === deviceIp) : all;
      } catch (error) {
        if (signal?.aborted) throw error;
        setWarning(key, 'No se pudieron cargar las interfaces del equipo.');
        return [];
      }
    },
    signal
  );
}
