import type { TvBinding, TvScreen, TvSource, TvWidget, TvWidgetKind } from '$lib/types/tv-screens';

/** Combinación válida de renderizador (`kind`) y dato (`source`/`item`). */
export interface TvCatalogEntry {
  kind: TvWidgetKind;
  source: TvSource;
  item: string;
  label: string;
  unit?: string;
  defaultW: number;
  defaultH: number;
}

function entry(
  kind: TvWidgetKind,
  source: TvSource,
  item: string,
  label: string,
  defaultW: number,
  defaultH: number,
  unit?: string
): TvCatalogEntry {
  return unit
    ? { kind, source, item, label, unit, defaultW, defaultH }
    : { kind, source, item, label, defaultW, defaultH };
}

/** Catálogo inicial del diseñador; las series dinámicas se listan desde el snapshot. */
export const TV_CATALOG: TvCatalogEntry[] = [
  // Resumen
  entry('kpi', 'summary', 'health', 'Salud', 3, 2),
  entry('health-ring', 'summary', 'health', 'Salud', 3, 3),
  entry('kpi', 'summary', 'totalDevices', 'Dispositivos', 3, 2),
  entry('kpi', 'summary', 'onlineDevices', 'Dispositivos en línea', 3, 2),
  entry('kpi', 'summary', 'totalOnus', 'ONUs totales', 3, 2),
  entry('kpi', 'summary', 'onlineOnus', 'ONUs en línea', 3, 2),
  entry('kpi', 'summary', 'avgLatencyMs', 'Latencia media', 3, 2, 'ms'),
  entry('kpi', 'summary', 'throughputBps', 'Rendimiento', 3, 2, 'bps'),
  entry('kpi', 'summary', 'criticalAlerts', 'Alertas críticas', 3, 2),
  entry('kpi', 'summary', 'warningAlerts', 'Alertas de aviso', 3, 2),
  entry('kpi', 'summary', 'opticalAlerts', 'Alertas ópticas', 3, 2),

  // Dispositivos MikroTik (10 métricas)
  entry('kpi', 'device', 'cpuPct', 'CPU', 3, 2, '%'),
  entry('kpi', 'device', 'memoryPct', 'Memoria', 3, 2, '%'),
  entry('kpi', 'device', 'tempC', 'Temperatura', 3, 2, '°C'),
  entry('kpi', 'device', 'latencyMs', 'Latencia', 3, 2, 'ms'),
  entry('kpi', 'device', 'lossPct', 'Pérdida de paquetes', 3, 2, '%'),
  entry('kpi', 'device', 'rxBps', 'RX', 3, 2, 'bps'),
  entry('kpi', 'device', 'txBps', 'TX', 3, 2, 'bps'),
  entry('kpi', 'device', 'pppoeOnline', 'PPPoE activos', 3, 2),
  entry('kpi', 'device', 'pppoeTotal', 'PPPoE totales', 3, 2),
  entry('kpi', 'device', 'uptime', 'Tiempo activo', 3, 2),

  // Dispositivos OLT (7 métricas)
  entry('kpi', 'device', 'cpuPct', 'CPU OLT', 3, 2, '%'),
  entry('kpi', 'device', 'memoryPct', 'Memoria OLT', 3, 2, '%'),
  entry('kpi', 'device', 'onusOnline', 'ONUs en línea', 3, 2),
  entry('kpi', 'device', 'onusTotal', 'ONUs totales', 3, 2),
  entry('kpi', 'device', 'opticalWarnings', 'Avisos ópticos', 3, 2),
  entry('kpi', 'device', 'rxBps', 'RX OLT', 3, 2, 'bps'),
  entry('kpi', 'device', 'txBps', 'TX OLT', 3, 2, 'bps'),

  // Interfaces: histórico (fetchTrafficSeries) y miniatura
  entry('series', 'interface', 'rx', 'Tráfico RX', 8, 4, 'bps'),
  entry('series', 'interface', 'tx', 'Tráfico TX', 8, 4, 'bps'),
  entry('sparkline', 'interface', 'rx', 'Tráfico RX (miniatura)', 4, 2, 'bps'),
  entry('sparkline', 'interface', 'tx', 'Tráfico TX (miniatura)', 4, 2, 'bps'),

  // Tablas
  entry('table', 'table', 'links', 'Enlaces', 12, 4),
  entry('table', 'table', 'devices', 'Dispositivos', 12, 4),
  entry('table', 'table', 'olts', 'OLTs', 12, 4),
  entry('table', 'table', 'onus', 'ONUs', 12, 4),
  entry('table', 'table', 'alerts', 'Alertas', 12, 4),

  // Texto libre
  entry('text', 'text', 'text', 'Texto libre', 4, 2)
];

/** Entradas compatibles con un renderizador; el editor solo ofrece estas. */
export function catalogFor(kind: TvWidgetKind): TvCatalogEntry[] {
  return TV_CATALOG.filter((item) => item.kind === kind);
}

/** Slug estable a partir de un nombre legible (sin acentos ni signos). */
export function slugify(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

/** Id único de pantalla: slug del nombre con sufijo -2, -3, ... si colisiona. */
export function uniqueId(name: string, screens: TvScreen[]): string {
  const base = slugify(name) || 'pantalla';
  const taken = new Set(screens.map((screen) => screen.id));
  if (!taken.has(base)) return base;
  let index = 2;
  while (taken.has(`${base}-${index}`)) index += 1;
  return `${base}-${index}`;
}

/** Widget nuevo con la geometría y el binding de una entrada del catálogo. */
export function defaultWidget(entry: TvCatalogEntry, x: number, y: number): TvWidget {
  const id = `${entry.kind}-${entry.source}-${entry.item}-${x}-${y}`
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return {
    id,
    kind: entry.kind,
    title: entry.label,
    layout: { x, y, w: entry.defaultW, h: entry.defaultH },
    binding: { source: entry.source, item: entry.item },
    params: {}
  };
}

/** Aplica una entrada del catálogo al enlace del widget: asigna `entry.source`
 *  y `entry.item`, conserva `deviceId`/`interfaceName` solo si el nuevo origen
 *  los usa y, al cambiar de item, descarta los parámetros del anterior sembrando
 *  `params.unit` con la unidad del catálogo. */
export function normalizeBinding(widget: TvWidget, entry: TvCatalogEntry): TvWidget {
  const usesDevice = entry.source === 'device' || entry.source === 'interface';
  const binding: TvBinding = { source: entry.source, item: entry.item };
  if (usesDevice && widget.binding.deviceId) binding.deviceId = widget.binding.deviceId;
  if (entry.source === 'interface' && widget.binding.interfaceName) {
    binding.interfaceName = widget.binding.interfaceName;
  }
  const changed = widget.binding.source !== entry.source || widget.binding.item !== entry.item;
  if (!changed) return { ...widget, binding };
  return { ...widget, binding, params: entry.unit === undefined ? {} : { unit: entry.unit } };
}

/** Pantalla editable vacía con la rejilla de 12 columnas por defecto. */
export function defaultScreen(name: string, screens: TvScreen[]): TvScreen {
  const now = new Date().toISOString();
  return {
    id: uniqueId(name, screens),
    name,
    builtin: false,
    columns: 12,
    widgets: [],
    createdAt: now,
    updatedAt: now
  };
}

/** Duplica una pantalla (incluidas sus plantillas) con ids nuevos y sin `builtin`. */
export function cloneScreen(screen: TvScreen, screens: TvScreen[]): TvScreen {
  const now = new Date().toISOString();
  const name = `${screen.name} (copia)`;
  const id = uniqueId(name, screens);
  return {
    ...screen,
    id,
    name,
    builtin: false,
    widgets: screen.widgets.map((widget, index) => {
      const params = { ...widget.params };
      if (widget.params.columns) params.columns = [...widget.params.columns];
      return {
        ...widget,
        id: `${id}-w${index + 1}`,
        layout: { ...widget.layout },
        binding: { ...widget.binding },
        params
      };
    }),
    createdAt: now,
    updatedAt: now
  };
}
