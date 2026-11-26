/** Fuentes reales de tráfico agregado (mismo criterio que el dashboard clásico). */
export interface TrafficSource {
  deviceName: string;
  interfaces: string[];
}

export const TRAFFIC_SOURCES: TrafficSource[] = [
  {
    deviceName: 'VIDANET-BACKBONE',
    interfaces: ['1sfp-sfpplus3-WAN_3-BESSER', 'vlan251_TECNOVEN']
  }
];

/** El rango de 1 día se actualiza cada 5 min; el poll general es de 10 s. */
export const TRAFFIC_RANGE_KEY = '1d';
export const TRAFFIC_CACHE_MS = 5 * 60_000;
export const TRAFFIC_MAX_POINTS = 288;
