/** Formateos compartidos por tarjetas y modales, portados del dashboard clásico. */

/** bps → Gbps. El backend entrega bps; el legacy entregaba Mbps (÷1000). */
export function toGbps(bps: number): number {
  return Number.isFinite(bps) ? bps / 1e9 : 0;
}

export function formatBps(bps: number): string {
  if (!Number.isFinite(bps) || bps <= 0) return '0 bps';
  const units = ['bps', 'Kbps', 'Mbps', 'Gbps', 'Tbps'];
  let value = bps;
  let index = 0;
  while (value >= 1000 && index < units.length - 1) {
    value /= 1000;
    index += 1;
  }
  return `${value >= 100 ? value.toFixed(0) : value.toFixed(1)} ${units[index]}`;
}

/** Formatea un valor en Gbps (usado por series de tráfico) con unidad autoescalada y 2 decimales. */
export function formatTrafficGbps(gbps: number): string {
  if (!Number.isFinite(gbps) || gbps <= 0) return '0.00 bps';
  const units = ['bps', 'Kbps', 'Mbps', 'Gbps', 'Tbps'];
  let value = gbps * 1e9;
  let index = 0;
  while (value >= 1000 && index < units.length - 1) {
    value /= 1000;
    index += 1;
  }
  return `${value.toFixed(2)} ${units[index]}`;
}

export function formatTrafficBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${index === 0 ? value : value.toFixed(1)} ${units[index]}`;
}

export function formatNum(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return Number(value).toLocaleString('es-VE');
}

export function formatUptime(seconds: number | null | undefined): string {
  if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return '—';
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

export function formatClock(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleTimeString('es-VE', { hour12: false });
}

const IFACE_TYPES: Record<number, string> = {
  1: 'Otro',
  6: 'Ethernet',
  9: 'Serial',
  22: 'DSL',
  23: 'Frame Relay',
  24: 'Loopback',
  32: 'PPP',
  49: 'ATM',
  53: 'PropVirtual',
  131: 'Tunnel',
  135: 'L2TP',
  136: 'PPPoE',
  161: 'Ethernet Csmacd',
  163: 'VLAN',
  168: 'Bridge',
  213: 'IEEE80211',
  237: 'GRE',
  251: 'Wireless'
};

export function ifaceTypeName(type: number | null | undefined): string {
  if (type === null || type === undefined) return 'Tipo ?';
  return IFACE_TYPES[type] ?? `Tipo ${type}`;
}
