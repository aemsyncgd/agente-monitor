import { envConfig } from '$lib/config/env';
import type { Role, SessionInfo, TvTokenInfo } from '$lib/types';
import { hasTvAccess } from './session';

const rank: Record<Role, number> = {
  anonymous: 0,
  tv: 1,
  viewer: 2,
  operator: 3,
  admin: 4
};

export function requiredRole(pathname: string): Role | null {
  if (/^\/admin(?:\/|$)/.test(pathname)) return 'admin';
  if (/^\/config(?:\/|$)/.test(pathname)) return 'operator';
  if (
    /^\/backbone(?:\/|$)/.test(pathname) ||
    /^\/olts(?:\/|$)/.test(pathname) ||
    /^\/nodes(?:\/|$)/.test(pathname) ||
    /^\/devices(?:\/|$)/.test(pathname) ||
    /^\/network(?:\/|$)/.test(pathname) ||
    /^\/clients(?:\/|$)/.test(pathname) ||
    /^\/logs(?:\/|$)/.test(pathname)
  ) return 'viewer';
  return null;
}

export function hasRole(session: SessionInfo, minimum: Role): boolean {
  // Bypass explícito de demostración; nunca se activa si PUBLIC_DEMO_MODE=false.
  if (envConfig.demoMode) return true;
  return rank[session.role] >= rank[minimum];
}

export function canAccess(session: SessionInfo, pathname: string): boolean {
  const needed = requiredRole(pathname);
  if (!needed) return true;
  return hasRole(session, needed);
}

export function isTvRoute(pathname: string): boolean {
  return /^\/tv(?:\/|$)/.test(pathname);
}

/** Las pantallas TV solo se abren con demo, token de sala o sesión válida. */
export function canAccessTv(): boolean {
  return hasTvAccess();
}

/** Autorización de una pantalla concreta por token de sala (spec §9): el token
 *  debe existir, no estar revocado y su `view` debe cubrir la pantalla. `all`
 *  cubre todas; `backbone`/`olts` (o cualquier id explícito) solo la suya.
 *  Sin token: se permite en demo y durante la fase transicional sin credenciales
 *  (la sesión local autenticada mantiene las TV abiertas, igual que las rutas
 *  legacy); con auth real, `hasTvAccess` exigirá token o sesión válida. */
export function canAccessTvScreen(
  tokenValue: string | null,
  tokens: TvTokenInfo[],
  screenId: string
): boolean {
  if (!tokenValue) return envConfig.demoMode || hasTvAccess();
  const token = tokens.find(
    (candidate) => !candidate.revoked && tokenValue.startsWith(candidate.tokenPrefix)
  );
  if (!token) return false;
  return token.view === 'all' || token.view === screenId;
}
