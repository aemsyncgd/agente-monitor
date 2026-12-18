/** Grafo y selección del mapa de dispositivos, portados del dashboard clásico. */
import { formatBps, formatTrafficBytes } from '$lib/utils/format';
import type {
  DashboardSnapshot,
  ManagedDevice,
  MapSelection,
  Topology,
  TopologyEdge,
  TopologyNode,
  TopologyNodeStatus
} from '$lib/types';

export const CORE_ID = '__core__';
export const EXTERNAL_PREFIX = 'ext:';

/** El estado del legacy prioriza los datos recientes; el ping sólo los complementa. */
export function resolveDeviceStatus(
  device: Pick<ManagedDevice, 'status'>,
  pingOk = false
): 'online' | 'ping' | 'down' {
  const raw = String(device.status ?? '').trim().toLowerCase();
  if (raw === 'online' || raw === 'ok' || raw === 'up') return 'online';
  return pingOk ? 'ping' : 'down';
}

/** Equipos "caídos" con el mismo criterio que la tabla y el mapa de Dispositivos. */
export function countOfflineDevices(
  devices: Array<{ status?: string; ip?: string }>,
  ping: Array<{ ip?: string; status?: string }>
): number {
  const pingByIp = new Map(ping.map((target) => [String(target.ip ?? '').trim(), target]));
  return devices.filter((device) => {
    const ip = String(device.ip ?? '').trim();
    const target = ip ? pingByIp.get(ip) : undefined;
    const pingOk = Boolean(target && target.status === 'ok');
    return resolveDeviceStatus(device, pingOk) === 'down';
  }).length;
}

function keyOf(value: unknown): string {
  return String(value ?? '').trim().toLowerCase();
}

export function buildTopology(devices: ManagedDevice[]): Topology {
  const nodesMap: Record<string, TopologyNode> = {
    [CORE_ID]: {
      id: CORE_ID,
      label: 'Internet / Core',
      ip: '',
      node: '',
      type: 'core',
      status: 'core',
      device: null
    }
  };
  const byReference: Record<string, string> = {};

  for (const device of devices) {
    const ip = keyOf(device.ip);
    if (!ip) continue;
    const id = `${device.kind}:${device.ip}`;
    nodesMap[id] = {
      id,
      label: device.hostname || device.ip,
      ip: device.ip,
      node: device.node ?? '',
      type: device.kind,
      status: resolveDeviceStatus(device, device.pingOk),
      device
    };
    byReference[ip] = id;
    const hostname = keyOf(device.hostname);
    if (hostname) byReference[hostname] = id;
  }

  const edges: TopologyEdge[] = [];
  const seen = new Set<string>();
  const addEdge = (from: string, to: string, virtual = false): void => {
    const key = `${from}\0${to}`;
    if (seen.has(key)) return;
    seen.add(key);
    edges.push({ from, to, virtual });
  };

  for (const node of Object.values(nodesMap)) {
    if (node.id === CORE_ID || node.type === 'external') continue;
    const reference = keyOf(node.device?.conectado_a);
    let parent = CORE_ID;
    if (reference) {
      const resolved = byReference[reference];
      if (resolved && resolved !== node.id) parent = resolved;
      else if (!resolved) {
        const label = String(node.device?.conectado_a ?? '').trim();
        const id = `${EXTERNAL_PREFIX}${label}`;
        if (!nodesMap[id]) {
          nodesMap[id] = {
            id,
            label,
            ip: '',
            node: '',
            type: 'external',
            status: 'external',
            device: null
          };
        }
        addEdge(id, CORE_ID, true);
        parent = id;
      }
    }
    addEdge(node.id, parent);
  }

  return { nodes: Object.values(nodesMap), edges, nodesMap };
}

/** Devuelve la ruta hacia el Core y todos los equipos que quedarían sin enlace. */
export function computeSelection(
  topology: Topology,
  id: string
): { path: string[]; affected: TopologyNode[] } {
  const parentOf: Record<string, string> = {};
  const childrenOf: Record<string, string[]> = {};
  for (const edge of topology.edges) {
    parentOf[edge.from] = edge.to;
    (childrenOf[edge.to] ??= []).push(edge.from);
  }

  const affected: TopologyNode[] = [];
  const visited = new Set<string>();
  const stack = [id];
  while (stack.length) {
    const current = stack.pop() ?? '';
    for (const child of childrenOf[current] ?? []) {
      if (visited.has(child)) continue;
      visited.add(child);
      stack.push(child);
      const node = topology.nodesMap[child];
      if (node && (node.type === 'mikrotik' || node.type === 'olt')) affected.push(node);
    }
  }

  const path: string[] = [];
  const seenPath = new Set<string>();
  let current = id;
  while (current && !seenPath.has(current)) {
    seenPath.add(current);
    const node = topology.nodesMap[current];
    if (!node) break;
    path.push(current);
    if (current === CORE_ID) break;
    current = parentOf[current] ?? CORE_ID;
  }
  if (!path.includes(CORE_ID)) path.push(CORE_ID);
  return { path, affected };
}

export function impactTextFor(node: TopologyNode, affected: TopologyNode[]): string {
  const olts = affected.filter((item) => item.type === 'olt').length;
  const mikrotiks = affected.filter((item) => item.type === 'mikrotik').length;
  const total = olts + mikrotiks;
  const plural = total === 1 ? ' dispositivo queda' : ' dispositivos quedarán';
  if (node.id === CORE_ID) {
    return `El Core es el punto central: si cae, toda la red gestionada queda sin conexión (${total} dispositivos).`;
  }
  if (node.type === 'external') {
    return `Si este enlace cae, ${total}${plural} sin conexión.`;
  }
  return `Si este equipo cae, ${total}${plural} sin conexión (${olts} OLTs, ${mikrotiks} MikroTik).`;
}

export function filterManagedDevices(
  devices: ManagedDevice[],
  query: string,
  filter: 'all' | 'mikrotik' | 'olt'
): ManagedDevice[] {
  const term = query.trim().toLowerCase();
  return devices.filter((device) => {
    if (filter !== 'all' && device.kind !== filter) return false;
    if (!term) return true;
    return [device.ip, device.hostname, device.node, device.role, device.modelo, device.descripcion]
      .some((value) => keyOf(value).includes(term));
  });
}

/** Posiciones deterministas por nivel: evita añadir vis-network a la SPA. */
export function layoutTopology(topology: Topology): Record<string, { x: number; y: number }> {
  const childrenOf: Record<string, string[]> = {};
  for (const edge of topology.edges) {
    (childrenOf[edge.to] ??= []).push(edge.from);
  }
  const depth: Record<string, number> = { [CORE_ID]: 0 };
  const queue = [CORE_ID];
  while (queue.length) {
    const current = queue.shift() ?? '';
    for (const child of childrenOf[current] ?? []) {
      if (depth[child] !== undefined) continue;
      depth[child] = depth[current] + 1;
      queue.push(child);
    }
  }
  for (const node of topology.nodes) {
    if (depth[node.id] === undefined) depth[node.id] = 1;
  }

  const byDepth: Record<number, string[]> = {};
  for (const node of topology.nodes) {
    const level = depth[node.id];
    (byDepth[level] ??= []).push(node.id);
  }

  const positions: Record<string, { x: number; y: number }> = {};
  for (const [level, ids] of Object.entries(byDepth)) {
    const row = Number(level);
    ids.forEach((id, index) => {
      positions[id] = { x: (index - (ids.length - 1) / 2) * 240, y: -row * 150 };
    });
  }
  return positions;
}

export function mapNodeMetrics(
  node: TopologyNode,
  snapshot: Pick<DashboardSnapshot, 'mikrotiks' | 'olts'>
): Record<string, string> | null {
  if (node.type === 'olt') {
    const metrics = (snapshot.olts ?? []).find((item) => item.ip === node.ip);
    if (!metrics) return null;
    return {
      CPU: `${metrics.cpuPct ?? '—'}%`,
      RAM: `${metrics.memoryPct != null ? Math.round(metrics.memoryPct) : '—'}%`,
      Temp: metrics.tempC != null ? `${metrics.tempC.toFixed(0)}°` : '—',
      ONUs: `${metrics.onusOnline ?? '—'} / ${metrics.onusTotal ?? '—'}`,
      RX: formatBps(metrics.rxBps ?? 0),
      TX: formatBps(metrics.txBps ?? 0)
    };
  }
  if (node.type === 'mikrotik') {
    const metrics = (snapshot.mikrotiks ?? []).find((item) => item.ip === node.ip);
    if (!metrics || (metrics.cpuPct == null && metrics.memoryPct == null && metrics.rxBps == null)) return null;
    return {
      CPU: `${metrics.cpuPct ?? '—'}%`,
      RAM: `${metrics.memoryPct != null ? metrics.memoryPct.toFixed(0) : '—'}%`,
      RX: formatBps(metrics.rxBps ?? 0),
      TX: formatBps(metrics.txBps ?? 0),
      'Mem libre': formatTrafficBytes(metrics.freeMemoryBytes ?? 0)
    };
  }
  return null;
}

/** Construye la selección mostrada en el panel lateral del mapa. */
export function buildMapSelection(
  topology: Topology,
  id: string,
  snapshot: Pick<DashboardSnapshot, 'mikrotiks' | 'olts'>
): MapSelection | null {
  const node = topology.nodesMap[id];
  if (!node) return null;
  const { path, affected } = computeSelection(topology, id);
  return {
    node,
    path: path.map((entry) => ({
      id: entry,
      label: topology.nodesMap[entry]?.label ?? entry,
      type: topology.nodesMap[entry]?.type ?? 'external'
    })),
    affected,
    impactText: impactTextFor(node, affected),
    metrics: mapNodeMetrics(node, snapshot),
    showAffected: false
  };
}

export function statusMeta(status: TopologyNodeStatus): [string, string, string] {
  const meta: Record<TopologyNodeStatus, [string, string, string]> = {
    online: ['#22c55e', 'rgba(34,197,94,0.20)', 'Activo · datos recientes'],
    ping: ['#f59e0b', 'rgba(245,158,11,0.20)', 'Ping OK · sin datos recientes'],
    down: ['#ef4444', 'rgba(239,68,68,0.22)', 'Sin respuesta / inaccesible'],
    core: ['#6366f1', 'rgba(99,102,241,0.28)', 'Nodo raíz de la red'],
    external: ['#94a3b8', 'rgba(148,163,184,0.14)', 'Enlace externo (uplink)']
  };
  return meta[status] ?? ['#94a3b8', 'rgba(148,163,184,0.14)', 'Desconocido'];
}
