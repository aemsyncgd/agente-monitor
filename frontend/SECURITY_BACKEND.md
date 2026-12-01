# Seguridad del backend y plan de corte del dashboard

Este documento complementa `frontend/README.md`. El frontend implementa guards y buenas prácticas, pero **la autoridad de seguridad debe estar en FastAPI**. Ninguna comprobación del navegador es suficiente: el código del cliente puede modificarse.

Estado actual del repo (no modificado por este trabajo):

- `src/api/main.py`: `AuthMiddleware`, `SecurityHeadersMiddleware`, `NoCacheMiddleware`, CORS configurable vía `ALLOWED_ORIGINS`, `X-API-Key`, `TV_NOAUTH_IPS`. Se añadió `GET /api/auth/me` (solo lectura) para que el SPA conozca el rol resuelto por el middleware; no modifica las rutas HTML existentes.
- `src/api/auth.py`: roles `admin`/`operator`/`viewer`, `X-API-Key` o `?api_key=`, `require_role()`, endpoints TV de solo lectura.
- Las rutas HTML actuales se sirven desde `src/api/static/` en `/`, `/backbone`, `/olts`.

---

## 1. Autenticación OIDC (Google / Auth0) — obligatorio

### 1.1 Verificación del token en cada request

El backend debe aceptar `Authorization: Bearer <access_token|id_token>` **además del mecanismo legacy `X-API-Key`** durante la transición, y validar:

1. **Firma** con las JWKS del issuer (`/.well-known/jwks.json`), con caches y rotación de claves.
2. **`iss`** exactamente igual al issuer configurado (`GOOGLE_ISSUER` / `AUTH0_ISSUER` / `OIDC_ISSUER`).
3. **`aud`** igual al `OIDC_AUDIENCE` previsto. Google OAuth web usa el `client_id` como audiencia; Auth0 usa la identifier del API. Rechazar tokens con otra audiencia.
4. **`exp`**, **`nbf`** y un skew máximo pequeño (≤ 60 s). Rechazar tokens expirados.
5. **Algoritmos permitidos** explícitamente (p. ej. `RS256`). Nunca aceptar `alg: none` ni decidir el algoritmo desde el header sin allowlist.
6. **`nonce`** y **PKCE `S256`** en el intercambio de código (el frontend ya los envía). Verificar `state` en el callback.
7. Longitud máxima del header y del token; constant-time comparison para secretos legacy.

### 1.2 Lista de usuarios permitidos (allowlist)

Tras verificar el JWT, **consultar siempre** la lista de usuarios autorizados en Redis/BD:

- `email` normalizado (lowercase) presente y `enabled = true`.
- Rol asignado (`viewer` / `operator` / `admin`) leído del backend, **nunca del claim del token** (el token puede tener claims arbitrarios).
- Cargar el rol en `request.state.role`, igual que hace hoy `get_role_for_key()`.
- Registrar `last_login` y un evento de auditoría (email, rol, IP, user-agent resumido, resultado).
- Si el usuario se desactiva, el cambio debe surtir efecto en el siguiente request sin necesidad de esperar a que expire el JWT (TTL corto de caché de allowlist, p. ej. 30–60 s, o invalidación activa).

### 1.3 Roles y rutas

| Ruta | Rol mínimo | Notas |
|---|---|---|
| `/api/devices/*`, `/api/v1/metrics/*`, `/api/ping/*`, `/api/v1/anomalies/*` | `viewer` | Solo lectura. |
| `/api/dashboard/config` GET | `viewer` | Puede leer config. |
| `/api/dashboard/config` PUT | `operator` | Escritura de widgets/umbrales. |
| `/api/admin/access/*`, `/api/admin/tv-tokens/*` | `admin` | Gestión de usuarios y tokens de sala. |
| `/api/tv/*`, `/api/dashboard/tv/*` | token de sala **o** `viewer` | **Solo GET**, sin posibilidad de escritura. |
| `/api/auth/me` GET | `viewer` | Devuelve `role` desde `request.state.role`; la clave se valida antes en el middleware. |
| SPAs `/nodes/*`, `/devices`, `/network`, `/clients`, `/logs` | `viewer` | Guard en `permissions.ts`; el backend debe aplicar el mismo mínimo a sus APIs. |

Usar `Depends(require_role(...))` a nivel de router, además del middleware global. Mantener el principio de "denegar por defecto": si no hay ningún mecanismo de autenticación configurado en producción, la app debe **fallar cerrada**, no abierta como en el modo legacy actual.

### 1.4 Modo real del SPA nuevo (convivencia)

En `frontend/` el modo por defecto es `PUBLIC_DEMO_MODE=false`: la SPA no genera datos simulados. El usuario introduce la API key en `/login`; el cliente la envía como `X-API-Key` y la conserva únicamente en `sessionStorage` de la pestaña. El rol mostrado por la UI proviene de `GET /api/auth/me`, nunca del navegador. Sin key, el backend responde `401` y la pantalla no muestra valores inventados.

---

## 2. Pantallas TV / sala (solo lectura)

Requisitos que el backend **debe** cumplir para `/tv/backbone` y `/tv/olts`:

1. **Token dedicado**: cabecera `X-TV-Token: tv_...`. El frontend también acepta `?tv_token=` / `?room_key=` pero lo elimina de la URL y lo reenvía como cabecera. El backend debe aceptar **solo la cabecera** para datos (evitar que el token quede en logs de acceso/query strings). Si se admite query por compatibilidad, no debe registrarse en logs.
2. **Validación**: tokens opacos, generados por el servidor (`secrets.token_urlsafe(32)` o superior), almacenados **hashados** (SHA-256/HMAC) en Redis/BD, con `expires_at`, `revoked`, `label` y `scope`. Comparación en tiempo constante.
3. **Alcance**: `view = all | backbone | olts`. Un token de `backbone` NO debe poder consultar datos de OLTs/ONUs, y viceversa. Comprobar el scope en cada endpoint, no solo en la ruta de la página.
4. **Sin escritura**: los prefijos TV deben estar restringidos a `GET`/`HEAD` en el middleware. Cualquier `POST/PUT/DELETE/PATCH` con token de sala → `403`.
5. **Sin administración**: un token de sala nunca debe resolver a rol `admin`/`operator`, ni acceder a `/api/admin/*`, `/api/dashboard/config` (PUT), `/api/nodes/*`, `/api/agent/*`, `/api/clientes/*`.
6. **Defensa en profundidad**: mantener `TV_NOAUTH_IPS`/CIDRs como control adicional, nunca como único control. Si se usa, forzar `TV_NOAUTH_ROLE=viewer` (nunca `admin`).
7. **Rotación y revocación**: endpoints `/api/admin/tv-tokens` (generar/listar/revocar) con rol `admin`. Devolver el token completo **una sola vez**; el listado solo expone `tokenPrefix`.
8. **Rate limiting** específico por token/IP para estos endpoints, y auditoría de uso (último uso, IP, vista).

El frontend aisla las rutas `/tv/*`: `AppShell` no renderiza `Sidebar`, ni botones de configuración, ni formularios, y solo muestra widgets marcados para esa vista. Eso es UX/defensa en profundidad, **no** la validación de seguridad.

---

## 3. CORS y cabeceras

- `ALLOWED_ORIGINS` debe contener **orígenes exactos** (scheme + host + puerto), nunca `*`, nunca `null`, nunca un sufijo comodín.
- Durante pruebas: `http://localhost:5173,http://localhost:5174`. En producción, servir el build bajo el mismo origen (`/app`) y dejar CORS vacío (same-origin).
- `allow_headers` mínimo: `Authorization`, `X-API-Key`, `X-TV-Token`, `Content-Type`.
- `allow_credentials=True` solo si hay cookies; con Bearer no es necesario. No combinar `*` con credenciales.
- Mantener y ampliar las cabeceras ya presentes en `SecurityHeadersMiddleware`:
  - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`.
  - **CSP** restrictiva para el build SPA (ej. `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' <API_ORIGIN>; frame-ancestors 'none'`). El AZURE/Google SSO puede requerir `connect-src` al issuer; añadirlo explícitamente.
  - HSTS solo con HTTPS válido (`ENABLE_HSTS=true` detrás de TLS).
- `Cache-Control: no-store` para `/api/*` (ya implementado) y para el `index.html` del nuevo build; assets hasheados con cache largo.

---

## 4. Manejo de errores, secretos y abuso

- Respuestas de error **sin trazas**, stack traces, IP internas, nombres de host SNMP ni mensajes de Influx/Redis al cliente. Usar códigos estables: `unauthorized`, `forbidden`, `not_found`, `upstream_unavailable`, `validation_error`.
- `401` vs `403` consistentes; el frontend reacciona a ambos sin mostrar detalles internos.
- Rate limiting por IP y por token; límites más estrictos para `/api/admin/*`, `/api/devices/test`, `/api/agent/llm/chat`, `/api/reporte/generate` (ya existen categorías en `auth.py`).
- **Nunca** poner secretos en variables `PUBLIC_*` del frontend. `API_KEY` (admin), `INFLUXDB_TOKEN`, `TELEGRAM_BOT_TOKEN`, `OIDC_CLIENT_SECRET` y el secreto de los tokens TV permanecen solo en el backend.
- El frontend guarda el access token en `sessionStorage` (por pestaña, no persistente) y el token de sala también en `sessionStorage`. No usar `localStorage` para secretos; el `localStorage` del front solo guarda configuración no sensible y listas demo.
- Auditoría inmutable de cambios de configuración y accesos (quién, cuándo, qué campo, valor anterior/nuevo).

---

## 5. Contrato mínimo que el backend debe implementar para el modo estricto

El dashboard funciona hoy con endpoints existentes + fallback demo. Para `PUBLIC_DEMO_MODE=false` se recomienda añadir:

```http
GET  /api/auth/me
     Authorization: Bearer <JWT>
     → 200 { "email": "…", "name": "…", "role": "viewer|operator|admin", "enabled": true }
     → 401 token inválido / expirado
     → 403 usuario no permitido o desactivado

GET  /api/dashboard/config        → DashboardConfig (ver README, sección 3.3)
PUT  /api/dashboard/config        ← DashboardConfig (operator/admin), responde el objeto guardado
GET  /api/admin/access            → AccessEntry[] (admin)
PUT  /api/admin/access            ← AccessEntry (admin)
DELETE /api/admin/access/{email}  → 204 (admin)
GET  /api/admin/tv-tokens         → TvTokenInfo[] con tokenPrefix, nunca el secreto (admin)
POST /api/admin/tv-tokens         ← { label, view } → 201 TvTokenInfo con `token` completo SOLO en esta respuesta
POST /api/admin/tv-tokens/{id}/revoke → 204 (admin)
GET  /api/tv/backbone             → datos de solo lectura con X-TV-Token (scope backbone|all)
GET  /api/tv/olts                 → datos de solo lectura con X-TV-Token (scope olts|all)
```

Validación de esquema con Pydantic en todas las entradas (`extra='forbid'`, rangos numéricos, longitud de etiquetas, allowlist de colores y vistas). El auto-anexado de equipos debe hacer **upsert idempotente** por `device.id` sin borrar configuración previa.

---

## 6. Plan de corte (retirar los `.html` viejos)

**Fase 0 — Paralelo (estado actual).**
`frontend/` construye en `frontend/build/`. Se prueba en `:5173` o bajo `/app` en `:5174`. FastAPI sigue sirviendo `/`, `/backbone`, `/olts` desde `src/api/static/`. No se ha borrado ni editado ningún HTML.

**Fase 1 — Validación funcional (mínimo 1 semana de observación).**
- Comparar métricas clave entre el dashboard viejo y el nuevo (equipos, ONUs, latencia, alertas).
- Probar en navegador moderno y en las TVs reales: legibilidad a distancia, cursor oculto, auto-refresco, reconexión tras caída del backend.
- Verificar que con `PUBLIC_DEMO_MODE=false` no aparece jamás el badge `DEMO` y que un backend caído muestra error, no datos simulados.
- Probar revocación de un token de sala y caducidad de sesión OIDC.

**Fase 2 — Validación de seguridad.**
- Verificar JWT (firma/iss/aud/exp), allowlist activa, scopes TV, CORS exacto, CSP, rate limits y auditoría.
- Pentest ligero: intentar `POST` con token de sala, acceso a `/api/admin/*` con rol `viewer`, `{@html}`/XSS desde campos de datos, path traversal en el servidor estático.
- Confirmar que no existen secretos en el bundle (`grep` sobre `frontend/build/_app/`).

**Fase 3 — Corte controlado.**
1. Hacer backup: `cp src/api/static/index.html ...` y lo mismo para `backbone.html`/`olts.html` (o tag de git).
2. En Nginx/FastAPI, redirigir `location = /` , `/backbone`, `/olts` al build estático (o al proxy del servidor estático) **manteniendo las rutas antiguas bajo `/legacy/`** durante unos días:
   ```nginx
   location = /backbone { return 302 /app/backbone; }
   location = /olts    { return 302 /app/olts; }
   # legacy: location /legacy/ { try_files ... /backbone.html; }
   ```
3. Observar logs de errores y uso de TV. Si algo falla, revertir las 3 líneas de Nginx: el HTML original sigue intacto.
4. Solo después de la ventana de rollback, archivar los HTML antiguos fuera del path servido (o eliminarlos en un commit dedicado) y quitar los alias `/legacy/`.

**Regla de oro:** hasta completar la Fase 3, `index.html`, `backbone.html`, `olts.html` y sus rutas FastAPI se consideran producción y no se modifican.
