export interface OpticalHistoryPoint {
  time: string;
  rx: number | null;
  tx: number | null;
}

export interface OpticalHistorySummary {
  rx_mean: number | null;
  rx_min: number | null;
  rx_max: number | null;
  tx_mean: number | null;
  tx_min: number | null;
  tx_max: number | null;
  samples: number;
}

export interface OpticalHistoryResponse {
  olt_name: string;
  onu_serial: string;
  range_key: string;
  range: { key: string; hours: number; every: string };
  count: number;
  points: OpticalHistoryPoint[];
  summary: OpticalHistorySummary;
}
