/**
 * Sesión en memoria + sessionStorage. Durante la transición no hay credenciales:
 * la sesión es local-admin y no se guardan secretos. Los helpers OIDC/TV se
 * conservan para cuando se active el nuevo sistema de autenticación.
 */
import { browser } from '$app/environment';
import { envConfig } from '$lib/config/env';
import type { Role, SessionInfo } from '$lib/types';

const SESSION_KEY = 'agente-monitor.session.v1';
const TV_KEY = 'agente-monitor.tv-token.v1';

/** Sesión temporal sin autenticación: el backend no exige credenciales. */
const localSession = (): SessionInfo => ({
  authenticated: true,
  role: 'admin',
  provider: 'none',
  source: 'local'
});

export const demoSession = (): SessionInfo => ({
  authenticated: true,
  role: 'admin',
  email: 'demo@local.invalid',
  name: 'Modo demo',
  provider: 'demo',
  source: 'demo'
});

let current: SessionInfo = localSession();
let authIssue: number | null = null;
const subscribers = new Set<(session: SessionInfo, issue: number | null) => void>();

function emit(): void {
  for (const fn of subscribers) fn(current, authIssue);
}

function persist(): void {
  if (!browser) return;
  try {
    if (current.source === 'oidc' && current.token) {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(current));
    } else {
      sessionStorage.removeItem(SESSION_KEY);
    }
  } catch {
    // Storage bloqueado: la sesión sigue viva en memoria.
  }
}

/** Carga la sesión. Fase sin autenticación: no se leen ni guardan tokens. */
export function initSession(): void {
  if (!browser) return;
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as SessionInfo;
      if (parsed?.authenticated && parsed.source === 'oidc' && parsed.token) current = parsed;
    }
  } catch {
    current = localSession();
  }
  emit();
}

/**
 * Preparado para el nuevo auth: ?tv_token=... / ?room_key=... se mueve a sessionStorage y se elimina del
 * historial para no filtrarlo en referrers ni en el historial del navegador.
 */
export function consumeRoomTokenFromUrl(): string | null {
  if (!browser) return null;
  const url = new URL(window.location.href);
  const token = url.searchParams.get('tv_token') ?? url.searchParams.get('room_key');
  if (!token) return getTvToken();
  try {
    sessionStorage.setItem(TV_KEY, token.slice(0, 512));
  } catch {
    // ignored
  }
  url.searchParams.delete('tv_token');
  url.searchParams.delete('room_key');
  window.history.replaceState(window.history.state, '', url.toString());
  emit();
  return token;
}

export function subscribeSession(fn: (session: SessionInfo, issue: number | null) => void): () => void {
  subscribers.add(fn);
  fn(current, authIssue);
  return () => subscribers.delete(fn);
}

export function getSession(): SessionInfo {
  return current;
}

export function getRole(): Role {
  return current.role;
}

export function setSession(next: SessionInfo): void {
  current = next;
  authIssue = null;
  persist();
  emit();
}

export function clearSession(reason: 'logout' | 'unauthorized' = 'logout'): void {
  current = localSession();
  authIssue = reason === 'unauthorized' ? 401 : null;
  persist();
  emit();
}

export function reportAuthFailure(status: number): void {
  authIssue = status;
  emit();
}

export function resetAuthIssue(): void {
  authIssue = null;
  emit();
}

export function getAuthIssue(): number | null {
  return authIssue;
}

export function getBearerToken(): string | undefined {
  return current.token;
}

export function getTvToken(): string | null {
  if (!browser) return null;
  try {
    return sessionStorage.getItem(TV_KEY);
  } catch {
    return null;
  }
}

export function setTvToken(token: string): void {
  if (!browser) return;
  try {
    sessionStorage.setItem(TV_KEY, token.slice(0, 512));
  } catch {
    // ignored
  }
  emit();
}

export function clearTvToken(): void {
  if (!browser) return;
  try {
    sessionStorage.removeItem(TV_KEY);
  } catch {
    // ignored
  }
  emit();
}

/** Acceso de solo lectura a pantallas de sala. */
export function hasTvAccess(): boolean {
  if (envConfig.demoMode) return true;
  return Boolean(getTvToken()) || current.authenticated;
}
