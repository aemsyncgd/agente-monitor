/** Respuesta de /api/clientes/vital/batch (búsqueda de uno o muchos clientes). */

export type ClientValue = string | number | boolean | null | undefined;

export interface ClientFicha {
  [key: string]: ClientValue;
}

export interface ClientHistory {
  dias_ventana?: number;
  muestras_total?: number;
  muestras_offline?: number;
  dias_offline?: number;
  porcentaje_offline?: number;
  ultimo_down?: string;
  primera_caida?: string;
  muestras?: Array<Record<string, unknown>>;
}

export interface ClientInfra {
  name?: string;
  ip?: string;
  type?: string;
  estado_ping?: string;
  latencia_ms?: number;
  latencia_max_ms?: number;
  perdida_pct?: number;
  downtime_s?: number;
  ultima_medicion?: string;
}

export interface ClientVitalResult {
  query: string;
  found: boolean;
  motivo?: string;
  avisos?: string[];
  candidatos?: number;
  fuente?: string;
  advertencia?: string;
  ficha?: ClientFicha | null;
  historico_30d?: ClientHistory | null;
  infraestructura?: ClientInfra[];
}

export interface ClientVitalResponse {
  results: ClientVitalResult[];
  total?: number;
  found?: number;
  truncated?: boolean;
}
