/** Operaciones administrativas del menú Dispositivos, sin credenciales. */
import { apiFetch } from './client';
import { rowsOf, toHealth } from './adapters';
import type {
  DeviceTestResult,
  ManagedDevice,
  ManagedInventory,
  ManagedKind,
  MikrotikFormValues,
  NodeFormValues,
  OltFormValues
} from '$lib/types';

type DeviceForm = MikrotikFormValues | OltFormValues;
const JSON_HEADER = { 'Content-Type': 'application/json' };

/** El backend exige community no vacía; el formulario legacy la deja opcional. */
export function normalizeCommunity(value: string): string {
  const trimmed = String(value ?? '').trim();
  return trimmed || 'public';
}

/** El puerto SNMP es opcional en equipos existentes; el backend asume 161. */
export function normalizePort(value: unknown): number {
  const port = Number(String(value ?? '').trim());
  if (!Number.isInteger(port) || port < 1 || port > 65535) return 161;
  return port;
}

export function deviceEndpoint(
  kind: ManagedKind,
  form: DeviceForm,
  editingIp: string
): { path: string; method: 'POST' | 'PUT' } {
  const collection = kind === 'mikrotik' ? 'mikrotiks' : 'olts';
  if (editingIp) {
    return {
      path: `/api/nodes/${collection}/${encodeURIComponent(editingIp)}`,
      method: 'PUT'
    };
  }
  return {
    path: `/api/nodes/${encodeURIComponent(form.node)}/${collection}`,
    method: 'POST'
  };
}

export function testPayload(
  kind: ManagedKind,
  form: DeviceForm
): { ip: string; community: string; snmp_port: number; type: ManagedKind; hostname: string } {
  return {
    ip: String(form.ip ?? '').trim(),
    community: normalizeCommunity(form.community),
    snmp_port: normalizePort((form as DeviceForm).snmp_port),
    type: kind,
    hostname: String(form.hostname ?? '').trim()
  };
}

function asManaged(kind: ManagedKind, rows: unknown[], pingOkByIp: Record<string, boolean>): ManagedDevice[] {
  return rows.map((raw) => {
    const item = raw as Record<string, unknown>;
    const ip = String(item.ip ?? item.device_ip ?? '').trim();
    const community = item.community == null ? undefined : String(item.community);
    const role = item.role == null ? undefined : String(item.role);
    const modelo = item.modelo == null ? undefined : String(item.modelo);
    const conectadoA = item.conectado_a == null ? undefined : String(item.conectado_a);
    const descripcion = item.descripcion == null ? undefined : String(item.descripcion);
    return {
      kind,
      ip,
      hostname: String(item.hostname ?? item.name ?? ip),
      node: String(item.node ?? item.nodo ?? ''),
      community,
      snmp_port: item.snmp_port == null ? undefined : Number(item.snmp_port),
      role,
      modelo,
      conectado_a: conectadoA,
      pon_count: item.pon_count == null ? undefined : Number(item.pon_count),
      descripcion,
      status: item.status == null ? undefined : String(item.status),
      pingOk: pingOkByIp[ip] ?? false
    };
  });
}

/** Inventario crudo del legacy + estado de ping, sin tocar el snapshot canónico. */
export async function fetchManagedInventory(signal?: AbortSignal): Promise<ManagedInventory> {
  try {
    const [inventory, ping] = await Promise.all([
      apiFetch<unknown>('/api/devices/all', { signal, timeoutMs: 12_000 }),
      apiFetch<unknown>('/api/ping/status', { signal, timeoutMs: 12_000 }).catch(() => [])
    ]);

    const pingOkByIp: Record<string, boolean> = {};
    for (const raw of rowsOf(ping)) {
      const ip = String(raw.ip ?? raw.address ?? raw.host ?? '').trim();
      if (!ip) continue;
      const status = raw.status;
      pingOkByIp[ip] = toHealth(status) === 'ok' || status === 1 || status === '1';
    }

    const bag = (inventory ?? {}) as Record<string, unknown>;
    const mikrotiks = Array.isArray(bag.mikrotiks) ? bag.mikrotiks : [];
    const olts = Array.isArray(bag.olts) ? bag.olts : [];
    return {
      mikrotiks: asManaged('mikrotik', mikrotiks, pingOkByIp),
      olts: asManaged('olt', olts, pingOkByIp),
      pingOkByIp
    };
  } catch {
    return { mikrotiks: [], olts: [], pingOkByIp: {} };
  }
}

export async function testDeviceConnection(
  kind: ManagedKind,
  form: DeviceForm,
  signal?: AbortSignal
): Promise<DeviceTestResult> {
  return apiFetch<DeviceTestResult>('/api/devices/test', {
    method: 'POST',
    headers: JSON_HEADER,
    body: testPayload(kind, form),
    timeoutMs: 20_000,
    signal
  });
}

export async function saveManagedDevice(
  kind: ManagedKind,
  form: DeviceForm,
  editingIp: string,
  signal?: AbortSignal
): Promise<void> {
  const { path, method } = deviceEndpoint(kind, form, editingIp);
  let body: Record<string, unknown>;
  if (kind === 'mikrotik') {
    const mk = form as MikrotikFormValues;
    body = {
      ip: mk.ip.trim(),
      hostname: mk.hostname.trim(),
      community: normalizeCommunity(mk.community),
      snmp_port: normalizePort(mk.snmp_port),
      role: mk.role,
      modelo: mk.modelo,
      conectado_a: mk.conectado_a
    };
  } else {
    const olt = form as OltFormValues;
    body = {
      ip: olt.ip.trim(),
      hostname: olt.hostname.trim(),
      community: normalizeCommunity(olt.community),
      snmp_port: normalizePort(olt.snmp_port),
      modelo: olt.modelo,
      pon_count: Number(olt.pon_count),
      descripcion: olt.descripcion,
      conectado_a: olt.conectado_a
    };
  }
  await apiFetch(path, { method, headers: JSON_HEADER, body, signal });
}

export async function deleteManagedDevice(
  kind: ManagedKind,
  ip: string,
  signal?: AbortSignal
): Promise<void> {
  const collection = kind === 'mikrotik' ? 'mikrotiks' : 'olts';
  await apiFetch(`/api/nodes/${collection}/${encodeURIComponent(ip)}`, { method: 'DELETE', signal });
}

export async function saveNodeRecord(
  form: NodeFormValues,
  editingName: string,
  signal?: AbortSignal
): Promise<void> {
  const body = editingName
    ? { description: form.description, interval_seconds: Number(form.interval_seconds) }
    : {
        name: form.name.trim(),
        description: form.description,
        interval_seconds: Number(form.interval_seconds)
      };
  const path = editingName ? `/api/nodes/${encodeURIComponent(editingName)}` : '/api/nodes/';
  await apiFetch(path, {
    method: editingName ? 'PUT' : 'POST',
    headers: JSON_HEADER,
    body,
    signal
  });
}

export async function deleteNodeRecord(name: string, signal?: AbortSignal): Promise<void> {
  await apiFetch(`/api/nodes/${encodeURIComponent(name)}`, { method: 'DELETE', signal });
}
