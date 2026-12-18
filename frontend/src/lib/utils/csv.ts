import type { ClientVitalResult } from '$lib/types/clients';

const BASE_COLUMNS = ['query', 'found', 'motivo', 'avisos', 'candidatos', 'fuente', 'advertencia'];

const PREFERRED_FICHA_COLUMNS = [
  'serial_onu', 'nombre', 'documento',
  'olt', 'olt_ip', 'pon_port', 'onu_index', 'onu_model', 'nodo', 'nap', 'zona',
  'estado_onu', 'rx_power', 'tx_power', 'ultima_medicion',
  'ip_servicio', 'usuario_pppoe', 'pppoe_status', 'clave_pppoe', 'mac',
  'plan', 'direccion', 'telefono', 'email',
  'tecnologia', 'tipo_documento', 'codigo_cliente', 'ubicacion_descuadrada',
  'coordenadas', 'estado', 'velocidad_down_mbps', 'velocidad_up_mbps', 'precio_usd'
];

const HISTORY_COLUMNS = [
  'historial_dias_ventana',
  'historial_muestras_total',
  'historial_muestras_offline',
  'historial_dias_offline',
  'historial_porcentaje_offline',
  'historial_ultimo_down',
  'historial_primera_caida',
  'historial_muestras_json'
];

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function stringifyValue(value: unknown): string {
  if (value === null || value === undefined) return '';
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean' || typeof value === 'bigint') {
    return String(value);
  }
  try {
    return JSON.stringify(value) ?? '';
  } catch {
    return String(value);
  }
}

export function csvEscapeCell(value: unknown): string {
  let text = stringifyValue(value);
  if (text === '') return '';
  // Spreadsheet formula injection guard: inspect trimmed leading char, but
  // do not neutralize legitimate negative numeric values (e.g. -20.5 dBm).
  const trimmed = text.trimStart();
  const isNegativeNumber = /^-?\d+(\.\d+)?$/.test(trimmed);
  if (/^[=+\-@\t\r]/.test(trimmed) && !isNegativeNumber) {
    text = `'${text}`;
  }
  if (/[",\n\r]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

function collectFichaKeys(results: ClientVitalResult[]): string[] {
  const seen = new Set<string>();
  for (const result of results) {
    const ficha = result?.ficha;
    if (!isPlainObject(ficha)) continue;
    for (const key of Object.keys(ficha)) seen.add(key);
  }
  const ordered: string[] = [];
  for (const key of PREFERRED_FICHA_COLUMNS) {
    if (seen.delete(key)) ordered.push(key);
  }
  ordered.push(...Array.from(seen).sort((a, b) => a.localeCompare(b)));
  return ordered;
}

function rowValue(result: ClientVitalResult, column: string): unknown {
  if (column === 'query') return result?.query ?? '';
  if (column === 'found') return Boolean(result?.found);
  if (column === 'motivo') return result?.motivo ?? '';
  if (column === 'avisos') return Array.isArray(result?.avisos) ? result.avisos.join('|') : '';
  if (column === 'candidatos') return result?.candidatos ?? '';
  if (column === 'fuente') return result?.fuente ?? '';
  if (column === 'advertencia') return result?.advertencia ?? '';

  const ficha = isPlainObject(result?.ficha) ? result.ficha : null;
  const history = isPlainObject(result?.historico_30d) ? result.historico_30d : null;
  const infra = Array.isArray(result?.infraestructura) ? result.infraestructura : [];

  if (column === 'historial_dias_ventana') return history?.dias_ventana ?? '';
  if (column === 'historial_muestras_total') return history?.muestras_total ?? '';
  if (column === 'historial_muestras_offline') return history?.muestras_offline ?? '';
  if (column === 'historial_dias_offline') return history?.dias_offline ?? '';
  if (column === 'historial_porcentaje_offline') return history?.porcentaje_offline ?? '';
  if (column === 'historial_ultimo_down') return history?.ultimo_down ?? '';
  if (column === 'historial_primera_caida') return history?.primera_caida ?? '';
  if (column === 'historial_muestras_json') return history?.muestras ?? [];
  if (column === 'infraestructura_json') return infra;

  if (ficha && Object.prototype.hasOwnProperty.call(ficha, column)) {
    return ficha[column];
  }
  return '';
}

export function buildClientsCsv(results: ClientVitalResult[]): string {
  const rows = Array.isArray(results) ? results : [];
  const fichaColumns = collectFichaKeys(rows);
  const columns = [...BASE_COLUMNS, ...fichaColumns, ...HISTORY_COLUMNS, 'infraestructura_json'];
  const header = columns.map(csvEscapeCell).join(',');
  const body = rows.map((result) =>
    columns.map((column) => csvEscapeCell(rowValue(result, column))).join(',')
  );
  return `\uFEFF${[header, ...body].join('\n')}`;
}

export function downloadCsv(content: string, filename: string): void {
  if (typeof document === 'undefined') return;
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
