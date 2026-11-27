/** Columnas del modal MikroTik, portadas de `IFACE_COLUMNS` del dashboard clásico. */
import {
  formatBps,
  formatNum,
  formatTrafficBytes,
  formatUptime,
  ifaceTypeName
} from '$lib/utils/format';

export type IfaceRow = Record<string, unknown>;
export type CellTone = (row: IfaceRow) => string;

export interface IfaceColumn {
  key: string;
  label: string;
  render: (row: IfaceRow) => string | number;
  tone?: CellTone;
  title?: string;
}

const pickStr = (row: IfaceRow, keys: string[]): string => {
  for (const key of keys) {
    const value = row[key];
    if (value !== undefined && value !== null && value !== '') return String(value);
  }
  return '—';
};

const pickNum = (row: IfaceRow, keys: string[]): number => {
  for (const key of keys) {
    const value = row[key];
    const parsed = typeof value === 'string' ? Number(value) : value;
    if (typeof parsed === 'number' && Number.isFinite(parsed)) return parsed;
  }
  return 0;
};

const upDown = (value: unknown): string => {
  const parsed = typeof value === 'string' ? Number(value) : value;
  if (parsed === 1) return 'Up';
  if (parsed === 2) return 'Down';
  return '—';
};

export const IFACE_COLUMNS: IfaceColumn[] = [
  {
    key: 'name',
    label: 'Interfaz',
    render: (row) => pickStr(row, ['interface_name', 'name']),
    tone: () => 'text-surface-200 font-semibold'
  },
  {
    key: 'type',
    label: 'Tipo',
    render: (row) => ifaceTypeName(pickNum(row, ['ifType', 'interface_type'])),
    tone: () => 'text-surface-400'
  },
  {
    key: 'mtu',
    label: 'MTU',
    render: (row) => (pickNum(row, ['ifMTU']) > 0 ? formatNum(pickNum(row, ['ifMTU'])) : '—'),
    tone: () => 'text-surface-400'
  },
  {
    key: 'speed',
    label: 'Velocidad',
    render: (row) => (pickNum(row, ['ifSpeed']) > 0 ? formatBps(pickNum(row, ['ifSpeed'])) : '—'),
    tone: () => 'text-surface-400'
  },
  {
    key: 'status',
    label: 'Estado',
    render: (row) => upDown(row.ifOperStatus),
    tone: (row) =>
      row.ifOperStatus === undefined || row.ifOperStatus === null
        ? 'text-surface-500'
        : row.ifOperStatus === 1
          ? 'text-emerald-400'
          : 'text-red-400'
  },
  {
    key: 'admin',
    label: 'Admin',
    render: (row) => upDown(row.ifAdminStatus),
    tone: () => 'text-surface-300'
  },
  {
    key: 'rx_bps',
    label: 'RX tasa',
    render: (row) => formatBps(pickNum(row, ['rx_bps'])),
    tone: () => 'text-cyan-400'
  },
  {
    key: 'tx_bps',
    label: 'TX tasa',
    render: (row) => formatBps(pickNum(row, ['tx_bps'])),
    tone: () => 'text-fuchsia-400'
  },
  {
    key: 'rx_bytes',
    label: 'RX total',
    render: (row) => formatTrafficBytes(pickNum(row, ['ifHCInOctets'])),
    tone: () => 'text-surface-300',
    title: 'Bytes acumulados desde el último reinicio (no es velocidad)'
  },
  {
    key: 'tx_bytes',
    label: 'TX total',
    render: (row) => formatTrafficBytes(pickNum(row, ['ifHCOutOctets'])),
    tone: () => 'text-surface-300',
    title: 'Bytes acumulados desde el último reinicio (no es velocidad)'
  },
  {
    key: 'rx_pkts',
    label: 'RX pkts',
    render: (row) => formatNum(pickNum(row, ['ifInUcastPkts'])),
    tone: () => 'text-surface-400'
  },
  {
    key: 'tx_pkts',
    label: 'TX pkts',
    render: (row) => formatNum(pickNum(row, ['ifOutUcastPkts'])),
    tone: () => 'text-surface-400'
  },
  {
    key: 'rx_errors',
    label: 'RX errores',
    render: (row) => formatNum(pickNum(row, ['ifInErrors'])),
    tone: (row) => (pickNum(row, ['ifInErrors']) > 0 ? 'text-red-400 font-bold' : 'text-surface-500')
  },
  {
    key: 'tx_errors',
    label: 'TX errores',
    render: (row) => formatNum(pickNum(row, ['ifOutErrors'])),
    tone: (row) => (pickNum(row, ['ifOutErrors']) > 0 ? 'text-red-400 font-bold' : 'text-surface-500')
  },
  {
    key: 'rx_drops',
    label: 'RX drops',
    render: (row) => formatNum(pickNum(row, ['ifInDiscards'])),
    tone: (row) => (pickNum(row, ['ifInDiscards']) > 0 ? 'text-amber-400' : 'text-surface-500')
  },
  {
    key: 'tx_drops',
    label: 'TX drops',
    render: (row) => formatNum(pickNum(row, ['ifOutDiscards'])),
    tone: (row) => (pickNum(row, ['ifOutDiscards']) > 0 ? 'text-amber-400' : 'text-surface-500')
  },
  {
    key: 'last_change',
    label: 'Último cambio',
    render: (row) => (pickNum(row, ['ifLastChange']) > 0 ? formatUptime(pickNum(row, ['ifLastChange'])) : '—'),
    tone: () => 'text-surface-500'
  }
];

export const DEFAULT_IFACE_COLUMNS = [
  'name',
  'rx_bps',
  'tx_bps',
  'rx_bytes',
  'tx_bytes',
  'status',
  'rx_errors',
  'tx_errors',
  'rx_drops',
  'tx_drops'
];

export function visibleIfaceColumns(keys: string[]): IfaceColumn[] {
  return keys
    .map((key) => IFACE_COLUMNS.find((column) => column.key === key))
    .filter((column): column is IfaceColumn => Boolean(column));
}

/** Render tolerante: un row parcial nunca rompe la tabla. */
export function ifaceCell(column: IfaceColumn, row: IfaceRow): string {
  try {
    const value = column.render(row);
    return value === undefined || value === null || value === '' ? '—' : String(value);
  } catch {
    return '—';
  }
}
