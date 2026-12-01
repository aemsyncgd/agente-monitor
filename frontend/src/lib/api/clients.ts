/** Búsqueda de clientes: usa SIEMPRE el backend real, nunca datos simulados. */
import { apiFetch } from './client';
import type {
  ClientVitalResponse,
  ClientVitalResult
} from '$lib/types/clients';

/** Un cliente por línea; también se admiten comas y punto y coma (como el dashboard clásico). */
export function parseClientQueries(text: string, max = 20): string[] {
  return text
    .split(/[\n,;]+/)
    .map((value) => value.trim())
    .filter(Boolean)
    .slice(0, max);
}

/** Búsqueda ligera: sin histórico ni infraestructura (no pagamos datos no visibles). */
export async function searchClients(
  queries: string[],
  signal?: AbortSignal
): Promise<{ results: ClientVitalResult[]; total: number; found: number; truncated: boolean }> {
  const payload = await apiFetch<ClientVitalResponse>('/api/clientes/vital/batch', {
    method: 'POST',
    body: { queries, include_history: false, include_infra: false },
    signal,
    timeoutMs: 20_000
  });
  return {
    results: Array.isArray(payload.results) ? payload.results : [],
    total: payload.total ?? queries.length,
    found: payload.found ?? 0,
    truncated: Boolean(payload.truncated)
  };
}

/** Detalle bajo demanda: ficha + histórico de 30 días + infraestructura. */
export async function fetchClientDetail(
  query: string,
  signal?: AbortSignal
): Promise<ClientVitalResult | null> {
  const payload = await apiFetch<ClientVitalResponse>('/api/clientes/vital/batch', {
    method: 'POST',
    body: { queries: [query], include_history: true, include_infra: true },
    signal,
    timeoutMs: 20_000
  });
  return payload.results?.[0] ?? null;
}

/** Export batch: full detail for all visible queries (1 row per result). */
export async function fetchClientsFullBatch(
  queries: string[],
  signal?: AbortSignal
): Promise<ClientVitalResult[]> {
  const payload = await apiFetch<ClientVitalResponse>('/api/clientes/vital/batch', {
    method: 'POST',
    body: { queries, include_history: true, include_infra: true },
    signal,
    timeoutMs: 30_000
  });
  return Array.isArray(payload.results) ? payload.results : [];
}
