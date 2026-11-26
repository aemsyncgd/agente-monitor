import { envConfig } from '$lib/config/env';
import type { Role, SessionInfo } from '$lib/types';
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

/** Las pantallas TV solo se abr con demo, token de sala o sesión válida. */
export function canAccessTv(): boolean {
  return hasTvAccess();
}
