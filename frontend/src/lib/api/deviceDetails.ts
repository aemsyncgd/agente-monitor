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
  cache.set(key, { at: Date.now(), value });
  return value;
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
