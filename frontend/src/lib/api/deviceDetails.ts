/** Consultas bajo demanda para los modales de detalle, con caché corta por equipo. */
import { apiFetch } from './client';
import { rowsOf } from './adapters';

export type DeviceRow = Record<string, unknown>;

const CACHE_MS = 5 * 60_000;
const cache = new Map<string, { at: number; value: unknown }>();
let lastWarning = '';

export function clearDeviceDetailsCache(): void {
  cache.clear();
  lastWarning = '';
}

export function deviceDetailsWarning(): string {
  return lastWarning;
}

async function cached<T>(key: string, load: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < CACHE_MS) return hit.value as T;
  const value = await load();
  if (!signal?.aborted) cache.set(key, { at: Date.now(), value });
  return value;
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
  return cached(
    `olt:${oltName}`,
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
      lastWarning = !interfaces.length
        ? 'No se pudieron cargar los detalles de esta OLT.'
        : !power.length
          ? 'Sin lecturas ópticas recientes para esta OLT.'
          : !clients.length
            ? 'Sin ubicación de clientes para esta OLT.'
            : '';
      return { interfaces, power, clients };
    },
    signal
  );
}

function rows(payload: unknown): DeviceRow[] {
  return rowsOf(payload);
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
        const all = rows(payload);
        return deviceIp ? all.filter((row) => String(row.device_ip ?? '') === deviceIp) : all;
      } catch (error) {
        if (signal?.aborted) throw error;
        lastWarning = 'No se pudieron cargar las interfaces del equipo.';
        return [];
      }
    },
    signal
  );
}
