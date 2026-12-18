import { apiFetch } from './client';
import { OPTICAL_RANGES } from '$lib/config/opticalRanges';
import type { OpticalHistoryResponse } from '$lib/types/optical';

export async function fetchOpticalHistory(
  oltName: string,
  onuSerial: string,
  rangeKey: string,
  signal?: AbortSignal
): Promise<OpticalHistoryResponse> {
  const key = OPTICAL_RANGES[rangeKey] ? rangeKey : '1d';
  const params = new URLSearchParams({
    olt_name: oltName,
    onu_serial: onuSerial,
    range_key: key
  });
  return apiFetch<OpticalHistoryResponse>(
    `/api/v1/metrics/optical/history?${params.toString()}`,
    { signal, timeoutMs: 20_000 }
  );
}
