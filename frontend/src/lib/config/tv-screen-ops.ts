import type { TvScreen, TvSource, TvWidget, TvWidgetKind } from '$lib/types/tv-screens';

/** Operaciones puras sobre pantallas TV (spec §7): devuelven objetos nuevos y
 *  actualizan `updatedAt`; nunca mutan la pantalla ni sus widgets. */

function now(): string {
  return new Date().toISOString();
}

function touch(screen: TvScreen): TvScreen {
  return { ...screen, updatedAt: now() };
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

function overlaps(a: Rect, b: Rect): boolean {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

/** Primera celda libre para un rectángulo w×h: escanea por filas, de 0 a
 *  `columns` columnas, buscando el primer hueco sin solape; si no cabe,
 *  cae en {x:0, y: max(y+h)} bajo el último widget. */
export function firstFreeCell(screen: TvScreen, w: number, h: number): { x: number; y: number } {
  const bottom = screen.widgets.reduce(
    (max, widget) => Math.max(max, widget.layout.y + widget.layout.h),
    0
  );
  for (let y = 0; y <= bottom; y += 1) {
    for (let x = 0; x + w <= screen.columns; x += 1) {
      const candidate: Rect = { x, y, w, h };
      if (!screen.widgets.some((widget) => overlaps(candidate, widget.layout))) return { x, y };
    }
  }
  return { x: 0, y: bottom };
}

/** Añade un widget al final sin mover los existentes. */
export function addWidget(screen: TvScreen, widget: TvWidget): TvScreen {
  return { ...touch(screen), widgets: [...screen.widgets, widget] };
}

/** Quita el widget con ese id; los demás quedan intactos. */
export function removeWidget(screen: TvScreen, id: string): TvScreen {
  return { ...touch(screen), widgets: screen.widgets.filter((widget) => widget.id !== id) };
}

/** Mueve un widget acotando `x` a [0, columns-w] e `y` a >= 0, sin recolocar otros. */
export function moveWidget(screen: TvScreen, id: string, x: number, y: number): TvScreen {
  return {
    ...touch(screen),
    widgets: screen.widgets.map((widget) =>
      widget.id === id
        ? {
            ...widget,
            layout: {
              x: clamp(x, 0, screen.columns - widget.layout.w),
              y: Math.max(y, 0),
              w: widget.layout.w,
              h: widget.layout.h
            }
          }
        : widget
    )
  };
}

/** Redimensiona un widget (w >= 1, h >= 1) re-acotando `x` para no salir de la
 *  rejilla; el resto de widgets no se recoloca. */
export function resizeWidget(screen: TvScreen, id: string, w: number, h: number): TvScreen {
  return {
    ...touch(screen),
    widgets: screen.widgets.map((widget) => {
      if (widget.id !== id) return widget;
      const width = Math.max(w, 1);
      const height = Math.max(h, 1);
      return {
        ...widget,
        layout: {
          x: clamp(widget.layout.x, 0, screen.columns - width),
          y: Math.max(widget.layout.y, 0),
          w: width,
          h: height
        }
      };
    })
  };
}

/** Fusiona un parche parcial sobre el widget indicado. */
export function updateWidget(screen: TvScreen, id: string, patch: Partial<TvWidget>): TvScreen {
  return {
    ...touch(screen),
    widgets: screen.widgets.map((widget) => {
      if (widget.id !== id) return widget;
      return {
        ...widget,
        ...patch,
        layout: patch.layout ? { ...widget.layout, ...patch.layout } : widget.layout,
        binding: patch.binding ? { ...widget.binding, ...patch.binding } : widget.binding,
        params: patch.params ? { ...widget.params, ...patch.params } : widget.params
      };
    })
  };
}

/** Cambia solo el nombre; `id` y `widgets` se conservan. */
export function renameScreen(screen: TvScreen, name: string): TvScreen {
  return { ...touch(screen), name };
}

/** Elimina la pantalla con ese id; las plantillas builtin nunca se eliminan. */
export function deleteScreen(screens: TvScreen[], id: string): TvScreen[] {
  const next = screens.filter((screen) => screen.id !== id || screen.builtin);
  return next.length === screens.length ? screens : next;
}

/** Copia exacta de `_SEED_WIDGETS` en `src/api/routes/tv_screens.py`: tuplas
 *  (kind, source, item, x, y, w, h). Mantener ambas definiciones en sincronía. */
const SEED_WIDGETS: Record<string, Array<[TvWidgetKind, TvSource, string, number, number, number, number]>> = {
  backbone: [
    ['health-ring', 'summary', 'health', 0, 0, 3, 3],
    ['kpi', 'summary', 'avgLatencyMs', 3, 0, 3, 2],
    ['kpi', 'summary', 'throughputBps', 6, 0, 3, 2],
    ['kpi', 'summary', 'onlineDevices', 9, 0, 3, 2],
    ['table', 'table', 'links', 0, 3, 12, 4],
    ['table', 'table', 'devices', 0, 7, 12, 4]
  ],
  olts: [
    ['health-ring', 'summary', 'health', 0, 0, 3, 3],
    ['kpi', 'summary', 'onlineOnus', 3, 0, 3, 2],
    ['kpi', 'summary', 'totalOnus', 6, 0, 3, 2],
    ['kpi', 'summary', 'opticalAlerts', 9, 0, 3, 2],
    ['table', 'table', 'onus', 0, 3, 12, 4],
    ['table', 'table', 'alerts', 0, 7, 12, 4]
  ]
};

/** Títulos como `_title` del backend: separa camelCase y capitaliza. */
function seedTitle(item: string): string {
  const words = item.replace(/(?<=[a-z0-9])(?=[A-Z])/g, ' ').replace(/_/g, ' ');
  return words.charAt(0).toUpperCase() + words.slice(1).toLowerCase();
}

type SeedTuple = [TvWidgetKind, TvSource, string, number, number, number, number];

function builtinScreen(id: string, widgets: SeedTuple[]): TvScreen {
  const stamp = now();
  return {
    id,
    name: id === 'backbone' ? 'Backbone' : 'OLTs',
    builtin: true,
    columns: 12,
    widgets: widgets.map(([kind, source, item, x, y, w, h], index) => ({
      id: `${id}-w${index + 1}`,
      kind,
      title: seedTitle(item),
      layout: { x, y, w, h },
      binding: { source, item },
      params: {}
    })),
    createdAt: stamp,
    updatedAt: stamp
  };
}

/** Reinserta las plantillas builtin (`backbone`, `olts`) que falten. */
export function restoreBuiltins(screens: TvScreen[]): TvScreen[] {
  const present = new Set(screens.map((screen) => screen.id));
  const missing = Object.entries(SEED_WIDGETS)
    .filter(([id]) => !present.has(id))
    .map(([id, widgets]) => builtinScreen(id, widgets));
  return missing.length ? [...screens, ...missing] : screens;
}
