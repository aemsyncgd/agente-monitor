# Nuevo dashboard — SvelteKit SPA + Tailwind (convivencia temporal)

Proyecto **aislado** en `frontend/`. No modifica ni reemplaza `src/api/static/index.html`, `backbone.html`, `olts.html` ni las rutas que FastAPI sirve hoy (`/`, `/backbone`, `/olts`).

- **Stack:** SvelteKit 2 en modo SPA (`ssr = false`), Svelte 5, Vite 5, Tailwind CSS 3, TypeScript. Gráficas con **LayerChart** (composables evaluadas en State of JS 2025) y sparklines SVG propias; `uPlot` se conserva para series legacy.
- **Build:** `@sveltejs/adapter-static` con `fallback: 'index.html'` → `frontend/build/`.
- **Datos reales por defecto:** `PUBLIC_DEMO_MODE=false`. Sin fallback a simuladores: si un endpoint falla se muestra el error, nunca un valor inventado. El modo demo solo se activa explícitamente y siempre muestra el badge `DEMO`.
- **API key en runtime:** se introduce en `/login`, se envía como `X-API-Key` y se guarda solo en `sessionStorage`; jamás se incluye en `PUBLIC_*` ni en el bundle. El backend resuelve el rol con `GET /api/auth/me`.
- **Bajo consumo:** un único ciclo de refresco compartido para todas las vistas, pausa cuando la pestaña está oculta, `AbortController` por tick, resize observers y destrucción explícita de gráficos al desmontar.

---

## 1. Arrancar ya mismo

Requiere Node.js 20 LTS (recomendado) o 18.13+. En este entorno Node se descargó en `/tmp/opencode/node` (no se instaló en el sistema):

```bash
export PATH=/tmp/opencode/node/bin:$PATH
cd /home/monitor/agente-monitor/frontend
cp .env.example .env          # PUBLIC_DEMO_MODE=false (datos reales)
npm install
npm run check                 # svelte-check: sin errores de tipos
npm run dev -- --host 0.0.0.0 --port 5173
```

El dev server (`:5173`) y `npm run preview` proxéan `/api` a `http://127.0.0.1:8000`, con `PUBLIC_API_BASE_URL=` (mismo origen): no hace falta tocar `ALLOWED_ORIGINS`. En producción, Nginx debe proxyar `/api` al backend. Si se usa una URL absoluta, añade el origen a `ALLOWED_ORIGINS`.

La primera vez, abre `/login` y pega la **API key del sistema** (la misma que usa la interfaz antigua). Si ya la guardaste allí en `localStorage.api_key`, se reutiliza automáticamente. El backend valida la key y devuelve el rol real; la SPA no lo adivina. Sin key, las peticiones responden `401` y no se muestra ningún dato simulado.

El menú lateral **muestra todas las secciones desde el primer momento**. Las que necesitan sesión aparecen atenuadas con el marcador `◇` y, al pulsarlas, llevan a `/login?next=…`; el guard de ruta y el backend siguen siendo los que autorizan. No se ocultan secciones por falta de sesión.

Abre en el navegador:

| Vista | URL | Acceso |
|---|---|---|
| Dashboard principal | <http://localhost:5173/> | API key (o OIDC) |
| Backbone operativo | <http://localhost:5173/backbone> | `viewer`+ |
| OLTs / ONUs | <http://localhost:5173/olts> | `viewer`+ |
| Nodos · MikroTik | <http://localhost:5173/nodes/mikrotik> | `viewer`+ |
| Nodos · OLTs | <http://localhost:5173/nodes/olt> | `viewer`+ |
| Dispositivos | <http://localhost:5173/devices> | `viewer`+ |
| Red | <http://localhost:5173/network> | `viewer`+ |
| Clientes / Servicios | <http://localhost:5173/clients> | `viewer`+ |
| Logs | <http://localhost:5173/logs> | `viewer`+ |
| TV sala — backbone | <http://localhost:5173/tv/backbone> | token de sala / demo |
| TV sala — OLTs | <http://localhost:5173/tv/olts> | token de sala / demo |
| Configuración dinámica | <http://localhost:5173/config> | `operator`+ |
| Administración de accesos | <http://localhost:5173/admin> | `admin` |
| Login OIDC | <http://localhost:5173/login> | — |

### Qué muestra y hace cada sección

| Sección | Contenido | Función principal |
|---|---|---|
| Resumen | KPIs agregados, alertas, grilla de equipos y tendencias de tráfico real | Vista global de salud de la red |
| Nodos · MikroTik | CPU, memoria, temperatura, ICMP y pérdida por router | Detectar saturación o caída de nodos |
| Nodos · OLTs | OLTs VSOL, puertos PON, ONUs online/total, CPU y anomalías | Supervisar capacidad y estado de las OLTs |
| Dispositivos | Inventario vivo (MikroTik + OLTs) con filtro por tipo | Ver equipos descubiertos y su estado |
| Red | Enlaces backbone, objetivos ICMP y tendencias | Analizar latencia, pérdida y tráfico |
| Clientes / Servicios | Buscador múltiple con ficha detallada + ONUs con serial, MAC, PON, Rx y distancia | Localizar clientes y correlacionar su servicio con la calidad óptica |
| Logs | Anomalías recientes con filtro por severidad y texto | Investigar eventos sin modificar nada |
| Configuración | Widgets, umbrales, intervalos y registro de equipos | Ajustar la visualización y los avisos |
| Accesos | Usuarios/roles y tokens de sala | Administrar autorizaciones |
| Pantallas TV | Wallboards de backbone y OLTs (solo lectura) | Mostrar el estado en sala sin controles |


#### Tendencias reales del Resumen

El endpoint heredado `/api/v1/metrics/mikrotik/interfaces/history` no devuelve filas, así que la SPA consulta directamente `/api/v1/traffic/history` (rango `1d`) para `VIDANET-BACKBONE`, sumando las interfaces `1sfp-sfpplus3-WAN_3-BESSER` y `vlan251_TECNOVEN`. Produce tres series reales —tráfico total (Rx+Tx), entrante y saliente— alineadas por timestamp, con caché de 5 min para no repetir dos consultas de un día en cada tick. Si el backend no entrega el histórico se muestra el aviso, nunca una serie inventada.

#### Buscador de clientes y "Ver detalle"

En Clientes / Servicios se pueden introducir hasta **20 clientes a la vez** (uno por línea, separados también por comas o `;`). La búsqueda usa `POST /api/clientes/vital/batch` con `include_history=false, include_infra=false` para no cargar datos que nadie está viendo. Cada resultado tiene **Ver detalle**, que vuelve a consultar con `include_history=true, include_infra=true` y abre un panel con ficha completa (datos PPPoE, ONU, OLT/PON, Rx/Tx), histórico de 30 días e infraestructura asociada. Todo contra el backend real; sin API key el backend responde `401` y se muestra el error.


Mientras tanto, **los URLs actuales siguen sirviendo lo mismo**:

- <http://localhost:8000/> → `src/api/static/index.html`
- <http://localhost:8000/backbone> → `src/api/static/backbone.html`
- <http://localhost:8000/olts> → `src/api/static/olts.html`

### Build estático y prueba en paralelo

```bash
# Build para raíz (puerto propio)
export PATH=/tmp/opencode/node/bin:$PATH
cd /home/monitor/agente-monitor/frontend
npm run build
node scripts/serve-static.mjs --port 5174
# → http://localhost:5174/
```

```bash
# Build para subruta /app (recomendado para convivir bajo el mismo host)
BASE_PATH=/app npm run build
node scripts/serve-static.mjs --port 5174 --base /app
# → http://localhost:5174/app/
```

`scripts/serve-static.mjs` hace fallback a `index.html` para rutas SPA y añade cabeceras de seguridad básicas. No toca FastAPI. Con `--api http://127.0.0.1:8000` reenvía `/api/*` al backend (método y cabeceras incluidos), lo que permite servir la SPA en otro puerto sin CORS; es el modo usado en el despliegue temporal de producción (ver `DEPLOY.md`).

**Nginx (ejemplo, solo agregar; no borrar nada):**

```nginx
location /app/ {
    alias /home/monitor/agente-monitor/frontend/build/;
    try_files $uri $uri/ /app/index.html;
}
location = /app { return 301 /app/; }
# Se mantienen intactas las ubicaciones actuales de /, /backbone y /olts (FastAPI).
```

Si se prefiere proxyar al servidor estático en vez de `alias`:

```nginx
location /app/ { proxy_pass http://127.0.0.1:5174/app/; }
```

### CORS y despliegue en otro host

Aquí el dev server (`:5173`) y `npm run preview` proxéan `/api` a `http://127.0.0.1:8000`, así que **no hace falta tocar `ALLOWED_ORIGINS`**. Si en otro host se sirve la SPA desde un origen distinto sin proxy, añade ese origen a `ALLOWED_ORIGINS` y reinicia FastAPI; si no, las peticiones con `X-API-Key` serán rechazadas (`401`) y se mostrará el error, nunca datos simulados.

Para el host de producción **se compila aquí y se copia solo `frontend/build/`**: no hace falta Node allí. El procedimiento completo (qué copiar, el bloque `/api/auth/me`, el montaje en FastAPI bajo `/app` o Nginx, verificación y rollback) está en [`DEPLOY.md`](DEPLOY.md).

---

## 2. Estructura

```text
frontend/
├── .env.example
├── package.json / svelte.config.js / vite.config.ts / tsconfig.json
├── tailwind.config.cjs / postcss.config.cjs
├── SECURITY_BACKEND.md          # validaciones obligatorias en FastAPI + plan de corte
├── scripts/serve-static.mjs     # servidor estático con fallback SPA y base /app
├── build/                       # generado por npm run build (gitignored)
└── src/
    ├── app.html / app.css / app.d.ts
    ├── lib/
    │   ├── api/
    │   │   ├── client.ts        # fetch centralizado, timeouts, 401/403, demo fallback
    │   │   ├── endpoints.ts     # snapshot, config, accesos y tokens TV
    │   │   ├── adapters.ts      # payload legacy FastAPI → modelo canónico
    │   │   └── demo.ts          # datos simulados deterministas
    │   ├── auth/
    │   │   ├── session.ts       # sesión en memoria/sessionStorage, token de sala
    │   │   ├── oidc.ts          # Google / Auth0 / OIDC con PKCE
    │   │   └── permissions.ts   # guards por rol y aislamiento /tv/*
    │   ├── config/
    │   │   ├── env.ts           # PUBLIC_* con defaults
    │   │   ├── widgets.ts       # visibilidad/orden por vista
    │   │   └── navigation.ts    # menú aside: réplica del index.html actual + TV/accesos
    │   ├── utils/
    │   │   └── time.ts          # normaliza epoch en segundos o milisegundos
    │   ├── stores/
    │   │   ├── auth.ts / config.ts / snapshot.ts / ui.ts
    │   ├── components/
    │   │   ├── ui/              # Card, Badge, DataTable, TrendChart (LayerChart), Sparkline…
    │   │   ├── layout/          # AppShell, Sidebar, TvFrame, RouteGuard
    │   │   ├── dashboard/       # SummaryGrid, AlertsPanel, DeviceGrid
    │   │   ├── backbone/        # LinkTable, MikrotikPanel, PingPanel
    │   │   ├── olts/            # OltOverview, OnuTable, OpticalChart
    │   │   ├── tv/              # TvHealthRing, TvKpi, TvTable (sin escritura)
    │   │   ├── config/          # WidgetEditor, OperationalSettings, DeviceRegistry
    │   │   └── admin/           # AccessList, TvTokens
    │   └── types/               # modelos canónicos + tipos de tabla
    └── routes/
        ├── +layout.ts (ssr=false) / +layout.svelte (arranque de stores)
        ├── +page.svelte          # /
        ├── backbone/ olts/
        ├── nodes/ devices/ network/ clients/ logs/   # secciones del aside actual
        ├── tv/+layout.svelte     # override de refresco desde configuración
        │   ├── backbone/ olts/   # pantallas de sala
        ├── config/ admin/
        └── login/ auth/callback/
```

### Decisiones de diseño

- **Un solo polling:** `startPolling()` se llama una vez en el layout raíz. `tick()` consulta 7 endpoints en paralelo, actualiza un único store y anexa automáticamente equipos nuevos a la configuración con widgets por defecto (`appendDiscoveredDevices`). No hay `setInterval` por componente.
- **TV:** `AppShell` no renderiza navegación en `/tv/*`; `TvFrame` oculta el cursor tras inactividad configurable, muestra reloj opcional y usa tipografía grande/alto contraste. Las pantallas se rediseñaron como *wallboards*: anillo de salud, KPIs con tendencia, señal LayerChart y tablas de alta legibilidad, con rejilla ambiental y `prefers-reduced-motion`. Solo se muestran widgets marcados con la vista `tv/backbone` o `tv/olts`. El token de sala se mueve de la URL a `sessionStorage` y se envía como cabecera `X-TV-Token`.
- **Librerías:** se evaluaron State of JS 2025, LayerChart y Databuddy. LayerChart se adoptó para las tendencias (Svelte 5, composable y ligero en SVG); Databuddy es analítica *hosted* y no aporta componentes de UI, por lo que no se incorpora. `uPlot` queda como camino legacy para series ya existentes.
- **Seguridad:** sin `{@html}` con datos externos; tokens de sesión solo en `sessionStorage` (Bearer); ningún secreto privado en `PUBLIC_*`; `401/403` se normalizan y redirigen a `/login`; errores de red sin trazas. El backend sigue siendo la autoridad (ver `SECURITY_BACKEND.md`).

---

## 3. Contrato JSON SvelteKit ↔ FastAPI

### 3.1 Endpoints que ya consume el adaptador (existen hoy en el repo)

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/devices/all` | Inventario `{ mikrotiks: [...], olts: [...] }` |
| GET | `/api/ping/status` | `{ targets: [{ name, ip, status, latency, loss }], up, down }` |
| GET | `/api/v1/metrics/olt?hours=24` | `{ measurement, count, data: [{ olt_name, cpu_pct, memory_pct, temperature, onus_online, onus_total }] }` |
| GET | `/api/v1/metrics/optical?hours=24` | `{ data: [{ olt_name, onu_serial, pon_port, rx_power, status, time }] }` |
| GET | `/api/v1/metrics/mikrotik?hours=24` | `{ data: [{ device_name, cpu_pct, memory_pct, temperature }] }` |
| GET | `/api/v1/metrics/mikrotik/interfaces/history?device_name=…&minutes=30&every=30s` | `{ data: [{ time, interface, rx_bps, tx_bps }] }` |
| GET | `/api/v1/anomalies/recent?limit=20` | `[{ olt_name, onu_serial, anomaly_type, description, rx_power, time }]` |
| GET / PUT | `/api/tv/config` | Config legacy (se adapta; `refresh_seconds`, `selected_interfaces`, ...) |

Los nombres de campo son tolerantes: `adapters.ts` acepta variantes (`device_name`/`hostname`/`name`, `rx_power`/`rx_power_dbm`, estados `1/0`, `up/down`, ISO o epoch). Un campo faltante degrada a un valor seguro, nunca a un valor inventado marcado como real.

### 3.2 Modelo canónico que espera el frontend (ejemplo)

```jsonc
// GET snapshot interno (compuesto por los endpoints anteriores)
{
  "source": "real",              // o "demo" cuando hubo fallback
  "fetchedAt": "2026-11-26T15:00:00.000Z",
  "summary": {
    "health": "warning",         // ok | warning | critical | unknown
    "generatedAt": "2026-11-26T15:00:00.000Z",
    "totalDevices": 9, "onlineDevices": 8, "offlineDevices": 1,
    "totalOnus": 192, "onlineOnus": 187, "opticalAlerts": 5,
    "avgLatencyMs": 14.2, "throughputBps": 820000000,
    "criticalAlerts": 1, "warningAlerts": 4
  },
  "devices": [{
    "id": "olt:olt-noc-01", "kind": "olt", "name": "OLT-NOC-01",
    "ip": "10.10.0.5", "node": "NOC-CORE", "model": "V1600G2B",
    "status": "ok", "discoveredAt": "2026-11-25T00:00:00.000Z", "source": "real"
  }],
  "olts": [{ "id": "olt:olt-noc-01", "kind": "olt", "name": "OLT-NOC-01",
             "cpuPct": 24.5, "memoryPct": 48.1, "tempC": 42.3,
             "onusOnline": 192, "onusTotal": 192, "ponPorts": 16,
             "status": "ok", "discoveredAt": "…", "source": "real" }],
  "mikrotiks": [{ "id": "mk:vidanet-backbone", "kind": "mikrotik",
                  "name": "VIDANET-BACKBONE", "ip": "10.10.0.1",
                  "role": "principal", "cpuPct": 18.2, "memoryPct": 39.0,
                  "tempC": 46.1, "latencyMs": 4.2, "lossPct": 0,
                  "status": "ok", "discoveredAt": "…", "source": "real" }],
  "links": [{ "id": "link:…", "name": "Enlace NOC ↔ Norte", "from": "VIDANET-BACKBONE",
              "to": "MK-NORTE-CCR", "status": "ok", "latencyMs": 8.4,
              "lossPct": 0.1, "rxBps": 300000000, "txBps": 110000000 }],
  "ping": [{ "id": "ping:…", "name": "8.8.8.8", "ip": "8.8.8.8",
             "type": "dns", "enabled": true, "status": "ok",
             "latencyMs": 11.4, "lossPct": 0 }],
  "onus": [{ "id": "onu:…", "oltId": "olt:…", "oltName": "OLT-NOC-01",
             "ponPort": "1/1/1", "serial": "VSOL01001A1", "mac": "00:1A:2B:…",
             "customer": "Cliente A01", "rxPowerDbm": -21.4, "txPowerDbm": 2.1,
             "distanceKm": 3.2, "status": "online", "lastSeen": "…" }],
  "alerts": [{ "id": "anomaly:…", "severity": "critical", "source": "OLT-NORTE-02",
               "title": "Potencia óptica crítica", "detail": "Rx -29.1 dBm",
               "deviceId": "olt:…", "timestamp": "…" }],
  "series": [{ "id": "latency", "label": "Latencia backbone", "unit": "ms",
               "points": [{ "time": 1764168000, "value": 14.2 }] }],
  "warnings": []
}
```

### 3.3 Endpoints nuevos recomendados (opcionales; el front funciona sin ellos)

```http
GET  /api/dashboard/config     → DashboardConfig (ver abajo)
PUT  /api/dashboard/config     ← DashboardConfig (rol operator/admin)
GET  /api/auth/me              → { "email": "…", "name": "…", "role": "viewer|operator|admin", "enabled": true }
GET  /api/admin/access         → AccessEntry[]
PUT  /api/admin/access         ← AccessEntry
DELETE /api/admin/access/{email}
GET  /api/admin/tv-tokens      → TvTokenInfo[]
POST /api/admin/tv-tokens      ← { "label": "TV sala", "view": "all|backbone|olts" } → TvTokenInfo (solo prefijo al front)
POST /api/admin/tv-tokens/{id}/revoke
```

```jsonc
// DashboardConfig
{
  "version": 1,
  "updatedAt": "2026-11-26T15:00:00.000Z",
  "refreshSeconds": 10,
  "thresholds": {
    "opticalMinDbm": -27, "opticalCriticalDbm": -29,
    "latencyWarnMs": 40, "latencyCriticalMs": 100, "lossWarnPct": 2
  },
  "notifications": { "enabled": true, "channel": "telegram" },
  "tv": {
    "refreshSeconds": 10, "theme": "high-contrast", "showClock": true,
    "columns": 2, "fontScale": 1, "hideCursorMs": 8000
  },
  "widgets": [{
    "id": "w-optical", "deviceId": "olt:olt-noc-01", "key": "series.optical",
    "label": "Potencia óptica", "type": "chart", "unit": "dBm", "color": "#34d399",
    "visible": true, "views": ["olts", "tv/olts"], "order": 9, "enabled": true,
    "intervalSeconds": 10,
    "thresholds": { "opticalMinDbm": -27 },
    "notifications": { "enabled": true, "channel": "telegram" }
  }],
  "devices": [/* DeviceRef[]: el backend puede incluir equipos descubiertos; el front los anexa */]
}
```

Si `/api/dashboard/config` no existe, el front cae a `/api/tv/config` y, si tampoco, a la configuración demo local. En modo no demo, si ninguno responde se muestra un error limpio, nunca datos falsos.

---

## 4. Variables de entorno (`frontend/.env`)

| Variable | Default | Descripción |
|---|---|---|
| `PUBLIC_DEMO_MODE` | `true` | Intenta backend real; si falla usa demo y lo marca. `false` = estricto, sin fallback. |
| `PUBLIC_API_BASE_URL` | `http://localhost:8000` | Base de FastAPI. Déjalo vacío (`=`) para mismo origen. |
| `PUBLIC_DEMO_TIMEOUT_MS` | `1500` | Timeout del intento real en modo demo. |
| `PUBLIC_REFRESH_SECONDS` | `10` | Intervalo base; puede ser sobrescrito por `/api/dashboard/config`. |
| `PUBLIC_TV_REFRESH_SECONDS` | `10` | Intervalo inicial de TV. |
| `PUBLIC_OIDC_PROVIDER` | `google` | `google`, `auth0` u `oidc`. |
| `PUBLIC_OIDC_ISSUER` | — | Issuer OIDC (Google: `https://accounts.google.com`). |
| `PUBLIC_OIDC_CLIENT_ID` | — | Client ID público. **Nunca** client secret. |
| `PUBLIC_OIDC_REDIRECT_URI` | `http://localhost:5173/auth/callback` | Debe estar registrado en el proveedor. |
| `PUBLIC_OIDC_SCOPE` | `openid email profile` | Scopes solicitados. |
| `BASE_PATH` (no pública) | — | Solo en build: `BASE_PATH=/app npm run build`. |

Token de sala: abrir `/tv/backbone?tv_token=…` (o `?room_key=…`). El front lo mueve a `sessionStorage`, limpia la URL y lo envía como `X-TV-Token`. El backend **debe** validarlo y restringirlo a endpoints de solo lectura.

---

## 5. Verificación y corte

```bash
export PATH=/tmp/opencode/node/bin:$PATH
cd /home/monitor/agente-monitor/frontend
npm run check
npm run build
node scripts/serve-static.mjs --port 5174 --base /app
git status --short   # confirma que los .html de src/api/static no cambiaron
```

La retirada de los `.html` antiguos y la lista de validaciones obligatorias de FastAPI están en **`SECURITY_BACKEND.md`**. Resumen: validar JWT en backend, consultar allowlist activa, aislar TV con tokens de solo lectura, CORS restrictivo y solo entonces redirigir `/`, `/backbone` y `/olts` al nuevo build. Mantén los archivos viejos como respaldo hasta después del período de observación.
