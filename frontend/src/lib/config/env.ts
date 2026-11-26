/** Acceso tipado y con defaults a las variables públicas inyectadas en build. */
function read(key: keyof ImportMetaEnv, fallback = ''): string {
  try {
    const value = import.meta.env?.[key];
    return typeof value === 'string' && value.length > 0 ? value : fallback;
  } catch {
    return fallback;
  }
}

export function boolEnv(key: keyof ImportMetaEnv, fallback = false): boolean {
  const raw = read(key);
  if (!raw) return fallback;
  return ['1', 'true', 'yes', 'on'].includes(raw.toLowerCase());
}

export function numEnv(key: keyof ImportMetaEnv, fallback: number): number {
  const parsed = Number(read(key));
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export const envConfig = {
  // Nunca se siembra datos simulados salvo que se active explícitamente.
  demoMode: boolEnv('PUBLIC_DEMO_MODE', false),
  // Vacío = mismo origen (el dev server y Nginx proxyan /api al backend).
  apiBaseUrl: String(import.meta.env?.PUBLIC_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, ''),
  demoTimeoutMs: numEnv('PUBLIC_DEMO_TIMEOUT_MS', 1500),
  refreshSeconds: numEnv('PUBLIC_REFRESH_SECONDS', 10),
  tvRefreshSeconds: numEnv('PUBLIC_TV_REFRESH_SECONDS', 10),
  oidc: {
    provider: read('PUBLIC_OIDC_PROVIDER', 'google'),
    issuer: read('PUBLIC_OIDC_ISSUER'),
    clientId: read('PUBLIC_OIDC_CLIENT_ID'),
    redirectUri: read('PUBLIC_OIDC_REDIRECT_URI'),
    scope: read('PUBLIC_OIDC_SCOPE', 'openid email profile')
  }
};
