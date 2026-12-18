/**
 * Fuentes reales de tráfico agregado (Resumen y Red).
 *
 * Para agregar/editar interfaces del gráfico:
 * 1) Agrega un objeto en `interfaces` con:
 *    - name: nombre EXACTO de la interfaz en MikroTik/Influx (ej. "1sfp-sfpplus2-WAN_2-BESSER")
 *    - label: nombre visible en el gráfico/leyenda
 * 2) Si la interfaz es de otro equipo, agrega otro bloque en TRAFFIC_SOURCES
 *    con su deviceName (nombre o IP tal como aparece en inventario).
 * 3) Guarda y recarga la SPA; los datos se consultan por /api/v1/traffic/history.
 */
export interface TrafficInterface {
  name: string;
  label: string;
}

export interface TrafficSource {
  deviceName: string;
  interfaces: TrafficInterface[];
}

export const TRAFFIC_SOURCES: TrafficSource[] = [
  {
    deviceName: 'VIDANET-BACKBONE',
    interfaces: [
      { name: '1sfp-sfpplus2-WAN_2-BESSER', label: 'WAN 2 BESSER' },
      { name: '1sfp-sfpplus3-WAN_3-BESSER', label: 'WAN 3 BESSER' },
      { name: 'vlan251_TECNOVEN', label: 'vlan251_TECNOVEN' }
    ]
  }
];

/** El rango de 1 día se actualiza cada 5 min; el poll general es de 10 s. */
export const TRAFFIC_RANGE_KEY = '1d';
export const TRAFFIC_CACHE_MS = 5 * 60_000;
export const TRAFFIC_MAX_POINTS = 288;
