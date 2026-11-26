/** Flujo OIDC / OAuth2 con PKCE para Google, Auth0 o proveedor genérico. */
import { envConfig } from '$lib/config/env';
import { apiFetch } from '$lib/api/client';
import { setSession } from './session';
import type { Role } from '$lib/types';

const STATE_KEY = 'agente-monitor.oidc.state';
const VERIFIER_KEY = 'agente-monitor.oidc.verifier';
const NONCE_KEY = 'agente-monitor.oidc.nonce';

interface Discovery {
  authorization_endpoint?: string;
  token_endpoint?: string;
}

export function isOidcConfigured(): boolean {
  const { issuer, clientId, redirectUri } = envConfig.oidc;
  return Boolean(issuer && clientId && redirectUri);
}

function random(size = 24): string {
  const bytes = new Uint8Array(size);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function base64Url(bytes: Uint8Array): string {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

async function challenge(verifier: string): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  return base64Url(new Uint8Array(digest));
}

async function discovery(): Promise<Discovery> {
  const issuer = envConfig.oidc.issuer.replace(/\/$/, '');
  const response = await fetch(`${issuer}/.well-known/openid-configuration`, {
    headers: { Accept: 'application/json' },
    cache: 'no-store'
  });
  if (!response.ok) throw new Error('No se pudo consultar la configuración del proveedor de identidad.');
  return (await response.json()) as Discovery;
}

export async function beginLogin(next = '/'): Promise<void> {
  if (!isOidcConfigured()) throw new Error('OIDC no está configurado en este despliegue.');
  const meta = await discovery();
  if (!meta.authorization_endpoint) throw new Error('El proveedor no publica authorization_endpoint.');

  const verifier = `${random(32)}`;
  const state = random(16);
  const nonce = random(16);
  sessionStorage.setItem(STATE_KEY, state);
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  sessionStorage.setItem(NONCE_KEY, nonce);
  sessionStorage.setItem('agente-monitor.next', next.startsWith('/') ? next : '/');

  const url = new URL(meta.authorization_endpoint);
  url.searchParams.set('client_id', envConfig.oidc.clientId);
  url.searchParams.set('response_type', 'code');
  url.searchParams.set('scope', envConfig.oidc.scope);
  url.searchParams.set('redirect_uri', envConfig.oidc.redirectUri);
  url.searchParams.set('state', state);
  url.searchParams.set('nonce', nonce);
  url.searchParams.set('code_challenge', await challenge(verifier));
  url.searchParams.set('code_challenge_method', 'S256');
  if (envConfig.oidc.provider === 'auth0' && envConfig.oidc.clientId) {
    url.searchParams.set('audience', envConfig.oidc.issuer.replace(/\/$/, '') + '/api');
  }
  window.location.assign(url.toString());
}

function decodeJwt(token: string): Record<string, unknown> {
  const part = token.split('.')[1] ?? '';
  const padded = part.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(part.length / 4) * 4, '=');
  const bytes = Uint8Array.from(atob(padded), (character) => character.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes)) as Record<string, unknown>;
}

export async function completeLogin(): Promise<string> {
  const params = new URLSearchParams(window.location.search);
  const code = params.get('code');
  const state = params.get('state');
  const expectedState = sessionStorage.getItem(STATE_KEY);
  const verifier = sessionStorage.getItem(VERIFIER_KEY);

  if (!code || !state || !expectedState || !verifier || state !== expectedState) {
    throw new Error('La respuesta de inicio de sesión no es válida. Vuelve a intentarlo.');
  }
  const meta = await discovery();
  if (!meta.token_endpoint) throw new Error('El proveedor no publica token_endpoint.');

  const body = new URLSearchParams({
    grant_type: 'authorization_code',
    code,
    redirect_uri: envConfig.oidc.redirectUri,
    client_id: envConfig.oidc.clientId,
    code_verifier: verifier
  });
  const response = await fetch(meta.token_endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json' },
    body: body.toString(),
    cache: 'no-store'
  });
  if (!response.ok) throw new Error('No se pudo completar el inicio de sesión con el proveedor.');
  const tokens = (await response.json()) as { access_token?: string; id_token?: string; expires_in?: number };
  if (!tokens.access_token) throw new Error('El proveedor no devolvió un token de acceso.');

  // La identidad y el rol los decide SIEMPRE el backend (lista de permitidos).
  const me = await apiFetch<{ email?: string; name?: string; role?: Role; enabled?: boolean }>('/api/auth/me', {
    anonymous: true,
    headers: { Authorization: `Bearer ${tokens.access_token}` }
  });
  if (me.enabled === false) throw new Error('Tu usuario no tiene acceso habilitado al dashboard.');

  const claims = tokens.id_token ? decodeJwt(tokens.id_token) : {};
  const nonce = sessionStorage.getItem(NONCE_KEY);
  if (nonce && typeof claims.nonce === 'string' && claims.nonce !== nonce) {
    throw new Error('La verificación de nonce falló. Vuelve a iniciar sesión.');
  }

  setSession({
    authenticated: true,
    role: me.role ?? 'viewer',
    email: me.email ?? (typeof claims.email === 'string' ? claims.email : undefined),
    name: me.name ?? (typeof claims.name === 'string' ? claims.name : undefined),
    provider: envConfig.oidc.provider === 'auth0' ? 'auth0' : envConfig.oidc.provider === 'google' ? 'google' : 'oidc',
    token: tokens.access_token,
    expiresAt: tokens.expires_in ? Date.now() + tokens.expires_in * 1000 : undefined,
    source: 'oidc'
  });

  sessionStorage.removeItem(STATE_KEY);
  sessionStorage.removeItem(VERIFIER_KEY);
  sessionStorage.removeItem(NONCE_KEY);
  const next = sessionStorage.getItem('agente-monitor.next') ?? '/';
  sessionStorage.removeItem('agente-monitor.next');
  window.history.replaceState(window.history.state, '', window.location.pathname);
  return next.startsWith('/') ? next : '/';
}
