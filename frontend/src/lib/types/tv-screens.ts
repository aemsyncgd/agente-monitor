/** Modelo del diseñador de pantallas TV (spec §7). `kind` es el renderizador;
 *  `source` e `item` identifican el dato; el `id` es un slug inmutable. */

export type TvWidgetKind =
  | 'kpi'
  | 'series'
  | 'table'
  | 'health-ring'
  | 'status'
  | 'sparkline'
  | 'text';

export type TvSource =
  | 'summary'
  | 'device'
  | 'interface'
  | 'series'
  | 'alerts'
  | 'table'
  | 'text';

export interface TvBinding {
  source: TvSource;
  deviceId?: string;
  interfaceName?: string;
  item: string;
}

export interface TvWidgetParams {
  unit?: string;
  decimals?: number;
  warn?: number;
  critical?: number;
  range?: string;
  columns?: string[];
  text?: string;
  color?: string;
}

export interface TvWidget {
  id: string;
  kind: TvWidgetKind;
  title: string;
  layout: { x: number; y: number; w: number; h: number };
  binding: TvBinding;
  params: TvWidgetParams;
}

export interface TvScreen {
  id: string;
  name: string;
  description?: string;
  builtin: boolean;
  columns: number;
  refreshSeconds?: number;
  widgets: TvWidget[];
  createdAt: string;
  updatedAt: string;
}

export interface TvScreensDoc {
  version: number;
  screens: TvScreen[];
  updatedAt: string;
}
