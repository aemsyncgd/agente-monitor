/** Agrupación de PON/ONUs del modal OLT, portada del dashboard clásico. */

export type Row = Record<string, unknown>;

export interface OnuDetail {
  index: string;
  name: string;
  serial: string;
  model: string;
  status: number;
  rxPower: number | null;
  txPower: number | null;
  distance: string;
  macs: string[];
  rxBps: number;
  txBps: number;
  interfaceName: string;
  pon: string;
}

export interface PonGroup {
  pon: string;
  deviceName: string;
  interfaceName: string;
  interfaceIndex: string;
  rxBps: number;
  txBps: number;
  rx_bps: number;
  tx_bps: number;
  online: number;
  total: number;
  operStatus: number;
  onus: OnuDetail[];
}

const text = (value: unknown, fallback = ''): string => {
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  return fallback;
};

const num = (value: unknown, fallback = 0): number => {
  const parsed = typeof value === 'string' ? Number(value) : value;
  return typeof parsed === 'number' && Number.isFinite(parsed) ? parsed : fallback;
};

const lower = (value: unknown): string => text(value).toLowerCase();

/** Las métricas traen varias ventanas; conservamos sólo la lectura más reciente. */
function latestBy(rows: Row[], keyOf: (row: Row) => string): Row[] {
  const byKey = new Map<string, Row>();
  for (const row of rows) {
    const key = keyOf(row);
    if (!key) continue;
    const previous = byKey.get(key);
    if (!previous || text(row.time) > text(previous.time)) byKey.set(key, row);
  }
  return Array.from(byKey.values());
}

/** `GPON03ONU12 DESCRIPTOR` → `{ pon:'GPON0/3', index:'3_12' }`. */
export function parseOnuInterface(name: string): { pon: string; index: string } | null {
  const match = /^GPON0*(\d+)ONU0*(\d+)/i.exec(name.trim());
  if (!match) return null;
  return { pon: `GPON0/${Number(match[1])}`, index: `${Number(match[1])}_${Number(match[2])}` };
}

/**
 * Agrupa las interfaces ONU por PON y las enriquece con potencia óptica y MACs.
 * Sólo considera la OLT que aportan los datos (la primera fila con nombre).
 */
export function groupPons(
  interfaces: Row[],
  power: Row[],
  clients: Row[],
  search: string
): PonGroup[] {
  const oltName =
    text(power[0]?.olt_name ?? clients[0]?.olt_name ?? interfaces[0]?.device_name) || '';
  const sameOlt = (row: Row): boolean =>
    !oltName ||
    text(row.olt_name ?? row.device_name, oltName) === oltName;

  const ifaces = interfaces.filter(sameOlt);
  const optic = power.filter(sameOlt);
  const locations = clients.filter(sameOlt);
  const query = search.trim().toLowerCase();

  const ponRows = latestBy(
    ifaces.filter((row) => lower(row.interface_type) === 'pon'),
    (row) => text(row.interface_name)
  );
  const onuRows = latestBy(
    ifaces.filter((row) => lower(row.interface_type) === 'onu'),
    (row) => text(row.interface_name)
  );

  const byIndex = new Map<string, Row>();
  for (const row of latestBy(optic, (item) => text(item.onu_index))) {
    byIndex.set(text(row.onu_index), row);
  }

  const macsByIndex = new Map<string, string[]>();
  for (const row of locations) {
    const index = text(row.onu_index);
    const mac = text(row.mac);
    if (!index || !mac) continue;
    const list = macsByIndex.get(index) ?? [];
    if (!list.includes(mac)) list.push(mac);
    macsByIndex.set(index, list);
  }

  const groups = new Map<string, PonGroup>();
  const ensure = (pon: string, deviceName: string): PonGroup => {
    let group = groups.get(pon);
    if (!group) {
      group = {
        pon,
        deviceName,
        interfaceName: pon,
        interfaceIndex: '',
        rxBps: 0,
        txBps: 0,
        rx_bps: 0,
        tx_bps: 0,
        online: 0,
        total: 0,
        operStatus: 0,
        onus: []
      };
      groups.set(pon, group);
    }
    return group;
  };

  for (const row of ponRows) {
    const name = text(row.interface_name);
    const match = /^(GPON\d+\/\d+)/i.exec(name);
    const pon = match ? match[1] : name;
    if (!pon) continue;
    const group = ensure(pon, text(row.device_name, oltName));
    group.interfaceName = name;
    group.interfaceIndex = text(row.interface_index);
    group.operStatus = num(row.ifOperStatus);
    if (!group.rxBps) {
      group.rxBps = num(row.rx_bps);
      group.txBps = num(row.tx_bps);
    }
  }

  for (const row of onuRows) {
    const name = text(row.interface_name);
    const parsed = parseOnuInterface(name);
    if (!parsed) continue;
    const index = text(row.onu_index, parsed.index);
    const opticRow = byIndex.get(index) ?? byIndex.get(parsed.index) ?? {};
    const macs = macsByIndex.get(index) ?? macsByIndex.get(parsed.index) ?? [];
    const status = num(opticRow.status ?? row.ifOperStatus);
    const onu: OnuDetail = {
      index,
      name: name.slice(parsed.index.length).replace(/^ONU0*/i, '').trim() || parsed.index,
      serial: text(opticRow.onu_serial),
      model: text(opticRow.onu_model, text(row.onu_model)),
      status,
      rxPower: opticRow.rx_power === undefined ? null : num(opticRow.rx_power, Number.NaN),
      txPower: opticRow.tx_power === undefined ? null : num(opticRow.tx_power, Number.NaN),
      distance: '',
      macs,
      rxBps: num(row.rx_bps),
      txBps: num(row.tx_bps),
      interfaceName: name,
      pon: parsed.pon
    };
    const group = ensure(parsed.pon, text(row.device_name, oltName));
    group.onus.push(onu);
  }

  const result: PonGroup[] = [];
  for (const group of groups.values()) {
    let onus = group.onus;
    if (query) {
      const groupMatches = lower(group.pon).includes(query) || lower(group.interfaceName).includes(query);
      if (!groupMatches) {
        onus = onus.filter((item) =>
          [item.index, item.serial, item.model, item.name, item.interfaceName, ...item.macs]
            .some((value) => lower(value).includes(query))
        );
      }
      if (!groupMatches && !onus.length) continue;
    }
    const rx = onus.reduce((sum, item) => sum + item.rxBps, 0);
    const tx = onus.reduce((sum, item) => sum + item.txBps, 0);
    group.rxBps = rx || group.rxBps;
    group.txBps = tx || group.txBps;
    group.rx_bps = group.rxBps;
    group.tx_bps = group.txBps;
    group.total = onus.length;
    group.online = onus.filter((item) => item.status === 3).length;
    group.onus = onus;
    result.push(group);
  }
  return result.sort((a, b) => a.pon.localeCompare(b.pon, 'es', { numeric: true }));
}

export function ponUp(group: PonGroup): boolean {
  return group.operStatus === 1 || group.online > 0;
}
