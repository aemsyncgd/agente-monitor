/** Rangos del modal de tráfico, copiados de `influx_helper.py`. */

export interface TrafficRange {
  hours: number;
  every: string;
}

export const TRAFFIC_RANGES: Record<string, TrafficRange> = {
  '1d': { hours: 24, every: '30s' },
  '1sem': { hours: 168, every: '2m' },
  '1mes': { hours: 720, every: '5m' },
  '3m': { hours: 2160, every: '15m' },
  '6m': { hours: 4320, every: '30m' },
  '9m': { hours: 6480, every: '1h' },
  '1año': { hours: 8760, every: '2h' }
};

export const TRAFFIC_RANGE_KEYS = Object.keys(TRAFFIC_RANGES);
