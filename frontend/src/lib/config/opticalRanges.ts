/** Rangos del histórico de potencia óptica; `hours` y `every` deben coincidir con el backend. */
export const OPTICAL_RANGES: Record<string, { hours: number; every: string; label: string }> = {
  '1d': { hours: 24, every: '5m', label: '24 h' },
  '1sem': { hours: 168, every: '30m', label: '7 días' },
  '1mes': { hours: 720, every: '1h', label: '30 días' },
  '3m': { hours: 2160, every: '6h', label: '3 meses' },
  '9m': { hours: 6480, every: '12h', label: '9 meses' },
  '1año': { hours: 8760, every: '1d', label: '1 año' }
};

export const OPTICAL_RANGE_KEYS = Object.keys(OPTICAL_RANGES);
