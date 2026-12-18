# Despliegue del nuevo dashboard en el host de producción

> **Estado actual:** desplegado en `http://172.16.126.2/` (puerto 80) con redirección a `https://172.16.126.2/` (puerto 443, certificado autofirmado temporal). Unidad: `agente-monitor-dashboard.service` (`systemctl --user`). El dashboard clásico sigue en `:8000/`. Durante la transición del auth **la API no exige key**: funciona sin `/login` y sin credenciales.

Este host es de **pruebas**. La SPA se compila aquí y a producción **se copia el resultado**, no el proyecto de desarrollo. No hace falta instalar Node allí.

## Principio

- `frontend/build/` es un conjunto de archivos estáticos (~1,3 MB) ya compilados con `PUBLIC_DEMO_MODE=false`, `PUBLIC_API_BASE_URL=` (mismo origen) y `BASE_PATH=` (raíz, tal como se sirve en `:5173`; usa `/app` solo si publicas bajo ese prefijo).
- En producción se sirve en el mismo origen que FastAPI. Así no hay CORS y no hay que tocar `ALLOWED_ORIGINS`. **No se envía ninguna credencial**: el backend no exige API key durante esta fase.
- `/login` queda como pantalla informativa; la sesión es local (`admin`, sin secretos). Las listas de accesos y tokens de sala se guardan solo en el navegador.
- Las rutas legacy `/`, `/backbone`, `/olts` y sus HTML siguen intactas. El corte se hace después (Fase 3 de `SECURITY_BACKEND.md`).

## 1. Qué copiar y qué NO

### SÍ copiar

| Desde este host | Destino en producción | Para qué |
|---|---|---|
| `frontend/build/` (completo) | `/home/monitor/agente-monitor/frontend/build/` | La SPA ya compilada |
| `src/api/auth.py` | reemplazar en producción | Middleware sin key: toda petición `/api/*` resuelve rol `admin` |
| El bloque de `/api/auth/me` de `src/api/main.py` | pegarlo en el `src/api/main.py` de producción | Compatibilidad de la SPA con el estado de sesión |

Ese es el cambio en el backend:

```python
@app.get("/api/auth/me")
async def auth_me(request: Request):
    """Estado de sesión para compatibilidad: sin autenticación por key, todas las sesiones resuelven rol admin."""
    return {
        "authenticated": True,
        "role": getattr(request.state, "role", "none"),
    }
```

Pégalo justo antes de `# ── Import & register routes ──`, y quita del import de `.auth` los nombres `API_KEY_ADMIN`, `API_KEY_VIEWER`, `TV_NOAUTH_IPS`, `TV_NOAUTH_NETWORKS` y `TV_NOAUTH_ROLE`. **No sobrescribas el `main.py` completo**: el host de producción puede tener otros cambios locales. Recuerda reiniciar el servicio que ejecuta uvicorn.

### NO copiar

- `frontend/node_modules/`, `frontend/.svelte-kit/`, `frontend/src/`, `package.json`, `vite.config.ts` (solo hacen falta para recompilar).
- `frontend/.env` (los valores ya quedaron grabados en el bundle; si recompilas allí, usa `.env.example` como plantilla).
- `config/instructions.dev.json`, `models/optical_autoencoder_threshold.txt`, `DEV_LXC.md`, `conexiones.md`: son cambios locales de este host, ajenos al dashboard.
- `src/api/static/index.html`, `backbone.html`, `olts.html`: se quedan donde están.

### Comprobar que el backend de producción ya tiene estos endpoints

```
GET  /api/auth/me                    (el bloque de arriba)
GET  /api/devices/all
GET  /api/ping/status
GET  /api/v1/metrics/olt
GET  /api/v1/metrics/optical
GET  /api/v1/metrics/mikrotik
GET  /api/v1/anomalies/recent
GET  /api/v1/traffic/history         (gráficas del Resumen)
POST /api/clientes/vital/batch       (buscador y "Ver detalle")
```

Salvo `/api/auth/me`, todos vienen en el repo desde antes; si el producción está desactualizado, copia también `src/api/routes/traffic.py` y `src/api/routes/clientes.py` (no los hemos modificado).

## 2. Build en este host

```bash
export PATH=/tmp/opencode/node/bin:$PATH
cd /home/monitor/agente-monitor/frontend
npm run check                 # 0 errores, 0 warnings
npm run check:config          # round-trip de /api/tv/config sin perder campos
BASE_PATH= npm run build      # genera frontend/build/ para la raíz (servido en 80/443)

# Verificación del artefacto antes de copiar
grep -rho 'PUBLIC_DEMO_MODE:"[^"]*"' build/_app/immutable | sort -u   # -> "false"
grep -rho 'PUBLIC_API_BASE_URL:"[^"]*"' build/_app/immutable | sort -u # -> ""
grep -rEi 'X-API-Key: [A-Za-z0-9_-]{12,}|-----BEGIN' build/_app || true # -> vacío
```

Copiar solo el resultado:

```bash
rsync -av --delete /home/monitor/agente-monitor/frontend/build/ \
  usuario@host-produccion:/home/monitor/agente-monitor/frontend/build/
```

Si no hay `rsync`, basta `scp -r build host:/home/monitor/agente-monitor/frontend/`.

## 3. Servirlo desde FastAPI (recomendado, sin Nginx ni Node)

Añadir en `src/api/main.py`, después del `app.mount("/static", ...)`:

```python
from fastapi.responses import FileResponse

SPA_DIR = (BASE_DIR.parent.parent / "frontend" / "build").resolve()

@app.get("/app", include_in_schema=False)
async def spa_root():
    return FileResponse(SPA_DIR / "index.html")

@app.get("/app/{spa_path:path}", include_in_schema=False)
async def spa_assets(spa_path: str):
    """Archivos del build; cualquier otra ruta cae a index.html (SPA)."""
    root = SPA_DIR
    candidate = (root / spa_path).resolve()
    if candidate.is_file() and candidate.is_relative_to(root):
        return FileResponse(candidate)
    return FileResponse(root / "index.html")
```

`AuthMiddleware` solo exige key para `/api/*`, así que el HTML y los assets de `/app` son públicos; la página pide la key al entrar y las llamadas API la envían. Reiniciar:

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
systemctl --user restart agente-monitor-api.service
```

### Alternativa con Nginx (si ya hay Nginx delante)

```nginx
location = /app { return 301 /app/; }
location /app/ {
    alias /home/monitor/agente-monitor/frontend/build/;
    try_files $uri $uri/ /app/index.html;
}
location /api/ { proxy_pass http://127.0.0.1:8000; }
# Se conservan intactas /, /backbone y /olts (FastAPI).
```

## 4. Despliegue en puerto 80/443 (actual)

`frontend/scripts/serve-static.mjs` sirve la SPA en HTTPS (443) y redirige HTTP (80) a HTTPS. También proxya `/api/*` al backend FastAPI en `127.0.0.1:8000`, manteniendo mismo origen.

### Certificado temporal

Mientras se gestionan certificados reales, se usa un autofirmado local:

```bash
mkdir -p frontend/certs
openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -nodes \
  -keyout frontend/certs/dev.key -out frontend/certs/dev.crt \
  -subj '/CN=agente-monitor/O=AgenteMonitor/C=VE' \
  -addext 'subjectAltName=IP:172.16.126.2,IP:127.0.0.1,DNS:localhost'
```

> El navegador mostrará advertencia hasta instalar un certificado confiable. La URL ya responde por 443.

### Puertos privilegiados (80/443)

En Linux, puertos <1024 requieren privilegios. Opciones:

- **Servicio de sistema/root**: correr con `CAP_NET_BIND_SERVICE` o como root.
- **Servicio de usuario**: dar capability al binario Node (`sudo setcap 'cap_net_bind_service=+ep' /usr/bin/node`) o usar `authbind`/redirect iptables. `setcap` aplica al binario, no al script.

### Unidad systemd (usuario)

`~/.config/systemd/user/agente-monitor-dashboard.service`:

```ini
[Unit]
Description=Dashboard SvelteKit (SPA) en :80/:443 con proxy /api a FastAPI
After=agente-monitor.service
Wants=agente-monitor.service

[Service]
Type=simple
WorkingDirectory=/home/server/agente-monitor/frontend
ExecStart=/usr/bin/node /home/server/agente-monitor/frontend/scripts/serve-static.mjs --host 0.0.0.0 --port 80 --https-port 443 --cert certs/dev.crt --key certs/dev.key --api http://127.0.0.1:8000
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now agente-monitor-dashboard.service
```

Para desarrollo local sin privilegios: `node scripts/serve-static.mjs --port 5173 --api http://127.0.0.1:8000`.

## 5. Verificación en producción

```bash
curl -k -s -o /dev/null -w 'https root %{http_code}\n' https://127.0.0.1/
curl -s -o /dev/null -w 'http redirect %{http_code}\n' http://127.0.0.1/
curl -s -o /dev/null -w 'app root %{http_code}\n'  http://127.0.0.1:8000/app/
curl -s -o /dev/null -w 'app clients %{http_code}\n' http://127.0.0.1:8000/app/clients
curl -s -o /dev/null -w 'legacy %{http_code}\n' http://127.0.0.1:8000/
curl -s http://127.0.0.1:8000/api/auth/me                       # -> {"authenticated":true,"role":"admin"}
```

Comprobar en el navegador que no aparece el badge `DEMO` y que los valores coinciden con los del dashboard clásico, sin pasar por `/login`. Probar especialmente `/clients` (búsqueda múltiple y *Ver detalle*), las pantallas TV `/tv/backbone` y `/tv/olts`, y el tráfico del Resumen.

## 6. Corte y rollback

Mantén `/` como producción hasta la Fase 3. Para revertir, basta quitar las rutas `/app` (o el bloque Nginx) y reiniciar FastAPI: los HTML antiguos siguen intactos. Solo después de la ventana de observación se redirigen `/backbone` y `/olts` a `/app/...`, conservando `/legacy/` unos días (ver `SECURITY_BACKEND.md`, sección 6).
