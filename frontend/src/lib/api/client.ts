/**
 * Cliente HTTP único. Centraliza timeout, errores HTTP/red y el fallback a
 * datos demo. Durante la transición no se envían credenciales: el backend no
 * exige API key. Nunca devuelve stacks ni detalles internos al UI.
 */
import { envConfig } from '$lib/config/env';
import { reportAuthFailure } from '$lib/auth/session';
import type { ApiResult, DataSource } from '$lib/types';

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export class ApiError extends Error {
  readonly status: number;
  readonly kind: 'http' | 'network' | 'timeout' | 'format';

  constructor(status: number, kind: ApiError['kind'], message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.kind = kind;
  }
}

export interface RequestOptions {
  method?: HttpMethod;
  body?: unknown;
  headers?: Record<string, string>;
  timeoutMs?: number;
  signal?: AbortSignal;
  /** Petición pública: no adjunta el Bearer. */
  anonymous?: boolean;
}

/** Cuando el backend está caído en demo, evita repetir timeouts en cada tick. */
let backendDegradedUntil = 0;
export function markBackendReachable(reachable: boolean): void {
  backendDegradedUntil = reachable ? 0 : Date.now() + 10_000;
}
export function isBackendDegraded(): boolean {
  return Date.now() < backendDegradedUntil;
}

function buildUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  const base = envConfig.apiBaseUrl;
  return `${base}${path.startsWith('/') ? '' : '/'}${path}`;
}

function safeMessage(payload: unknown, status: number): string {
  let text = '';
  if (payload && typeof payload === 'object') {
    const bag = payload as Record<string, unknown>;
    const candidate = bag.detail ?? bag.message ?? bag.error;
    if (typeof candidate === 'string') text = candidate;
    else if (Array.isArray(candidate) && typeof candidate[0] === 'string') text = candidate[0];
  } else if (typeof payload === 'string') {
    text = payload;
  }
  const cleaned = text.replace(/<[^>]*>/g, '').slice(0, 160);
  if (status === 401) return 'Sesión no válida o expirada.';
  if (status === 403) return 'Permisos insuficientes para esta operación.';
  if (status === 404) return 'El backend no expone este endpoint todavía.';
  return cleaned || `Error del backend (${status}).`;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(options.headers ?? {})
  };
  let body: string | undefined;
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.body);
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? 12_000);
  const relayAbort = (): void => controller.abort();
  options.signal?.addEventListener('abort', relayAbort, { once: true });

  let response: Response;
  try {
    response = await fetch(buildUrl(path), {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: controller.signal,
      credentials: 'omit',
      cache: 'no-store'
    });
  } catch (error) {
    const timedOut = controller.signal.aborted && !options.signal?.aborted;
    throw new ApiError(
      0,
      timedOut ? 'timeout' : 'network',
      timedOut ? 'Tiempo de espera agotado al consultar el backend.' : 'Backend no disponible.'
    );
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener('abort', relayAbort);
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    if (response.status === 401 || response.status === 403) reportAuthFailure(response.status);
    throw new ApiError(response.status, 'http', safeMessage(payload, response.status));
  }

  if (response.status === 204) return undefined as T;

  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(0, 'format', 'El backend devolvió una respuesta no válida.');
  }
}

/**
 * En modo demo se consulta primero el backend real. Solo si falla (o el
 * endpoint no existe) se usan datos simulados, marcados como source='demo'.
 */
export async function apiWithDemo<T>(
  path: string,
  demoData: () => T,
  options: RequestOptions = {}
): Promise<ApiResult<T>> {
  if (!envConfig.demoMode) {
    return { data: await apiFetch<T>(path, options), source: 'real' };
  }
  if (isBackendDegraded()) {
    return { data: demoData(), source: 'demo' };
  }
  try {
    const data = await apiFetch<T>(path, {
      ...options,
      timeoutMs: options.timeoutMs ?? envConfig.demoTimeoutMs
    });
    markBackendReachable(true);
    return { data, source: 'real' };
  } catch (error) {
    if (error instanceof ApiError && error.kind === 'network') markBackendReachable(false);
    return { data: demoData(), source: 'demo' };
  }
}

export function sourceLabel(source: DataSource): string {
  return source === 'demo' ? 'DEMO' : 'REAL';
}
