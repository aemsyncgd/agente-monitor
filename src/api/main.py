# src/api/main.py
import os
import logging
import hashlib
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware


def _load_project_env() -> None:
    """Carga .env.ia/.env antes de importar módulos que leen el entorno.

    Sin esto, un arranque manual (`uvicorn src.api.main:app` sin `source
    .env.ia`) deja la API sin INFLUXDB_TOKEN y con la Redis por defecto, y el
    dashboard aparece vacío aunque los collectors sí estén escribiendo datos.
    Las variables ya presentes en el entorno tienen prioridad.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    root = Path(__file__).resolve().parents[2]
    for name in (".env.ia", ".env"):
        path = root / name
        if path.is_file():
            load_dotenv(path, override=False)


_load_project_env()

logger = logging.getLogger(__name__)

# Initialize ConfigManager before importing routes
from ..config_manager import init_config_manager
config_path = os.environ.get("CONFIG_PATH", "config/config_ia.yaml")
nodes_path = os.environ.get("NODES_PATH", "config/nodes.yaml")
init_config_manager(config_path, nodes_path)

# ── Auth & Security ──────────────────────────────────────────────────────────
from .auth import (
    AuthMiddleware,
    get_cors_origins,
    ALLOWED_ORIGINS,
)

# ── Rate Limiting ────────────────────────────────────────────────────────────
try:
    from slowapi import Limiter, _rate_limit_exceeded_handler
    from slowapi.util import get_remote_address
    from slowapi.errors import RateLimitExceeded

    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["120/minute"],
        storage_uri="memory://",
    )
    SLOWAPI_AVAILABLE = True
except ImportError:
    limiter = None
    SLOWAPI_AVAILABLE = False
    logger.warning("slowapi not installed — rate limiting disabled. Install: pip install slowapi")


# ── Security Headers Middleware ──────────────────────────────────────────────
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds security headers to all responses."""

    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        # HSTS — only if HTTPS is configured
        if os.environ.get("ENABLE_HSTS", "").lower() == "true":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


class NoCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
        return response


# ── App ──────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Monitoreo IA - Vidanet",
    description="Sistema de monitoreo inteligente para red FTTH",
    version="1.1.0",
)

# Rate limiter (if available)
if SLOWAPI_AVAILABLE:
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Middleware order matters: outermost = first applied to request
# 1. Security headers (outermost — always applied)
app.add_middleware(SecurityHeadersMiddleware)
# 2. Auth check (before routing)
app.add_middleware(AuthMiddleware)
# 3. No-cache for API responses
app.add_middleware(NoCacheMiddleware)

# CORS
cors_origins = get_cors_origins()
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
        allow_headers=["Content-Type", "Authorization"],
    )
    logger.info(f"CORS enabled for origins: {cors_origins}")
else:
    logger.info("CORS disabled — same-origin requests only")

# Paths
BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

# Mount static files
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        content = index_file.read_text(encoding="utf-8")
        content_hash = hashlib.md5(content.encode()).hexdigest()[:8]
        # Marca de versión visible en la cabecera: permite confirmar si el
        # navegador está mostrando esta versión o una copia vieja en caché.
        content = content.replace("__BUILD_HASH__", content_hash)
        # Cache-busting de las librerías locales (vendorizadas para que el
        # dashboard no dependa de CDNs externos y nunca quede en blanco).
        for asset in (
            "tailwind.js",
            "vue.global.prod.js",
            "apexcharts.min.js",
            "vis-network.min.js",
        ):
            content = content.replace(
                f'/static/vendor/{asset}"',
                f'/static/vendor/{asset}?v={content_hash}"',
            )
        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
                "X-Content-Type-Options": "nosniff",
            }
        )
    return HTMLResponse(content="<h1>Dashboard not found</h1>", status_code=404)


@app.api_route("/backbone", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def backbone_dashboard():
    backbone_file = STATIC_DIR / "backbone.html"
    if backbone_file.exists():
        content = backbone_file.read_text(encoding="utf-8")
        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
    return HTMLResponse(content="<h1>Backbone Dashboard not found</h1>", status_code=404)


@app.api_route("/olts", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def olts_dashboard():
    olts_file = STATIC_DIR / "olts.html"
    if olts_file.exists():
        content = olts_file.read_text(encoding="utf-8")
        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
    return HTMLResponse(content="<h1>OLTs Dashboard not found</h1>", status_code=404)


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": "monitoreo-ia",
        "version": "1.1.0"
    }


@app.get("/api/auth/me")
async def auth_me(request: Request):
    """Estado de sesión para compatibilidad: sin autenticación por key, todas las sesiones resuelven rol admin."""
    return {
        "authenticated": True,
        "role": getattr(request.state, "role", "none"),
    }


# ── Import & register routes ─────────────────────────────────────────────────
from .routes import metrics, anomalies, health as health_route, nodes, devices, agent, ping, reporte, agent_llm, tv, tv_screens, agent_ops, traffic, clientes, incidents
from .routes import syslog as syslog_routes

app.include_router(metrics.router, prefix="/api/v1/metrics", tags=["metrics"])
app.include_router(anomalies.router, prefix="/api/v1/anomalies", tags=["anomalies"])
app.include_router(health_route.router, prefix="/api/v1/health", tags=["health"])
app.include_router(nodes.router, tags=["nodes"])
app.include_router(devices.router, tags=["devices"])
app.include_router(agent.router, tags=["agent"])
app.include_router(ping.router, tags=["ping"])
app.include_router(reporte.router, tags=["reporte"])
app.include_router(agent_llm.router, tags=["agent-llm"])
app.include_router(tv.router, tags=["tv"])
app.include_router(tv_screens.router, tags=["tv-screens"])
app.include_router(agent_ops.router, tags=["agent-operations"])
app.include_router(traffic.router, tags=["traffic"])
app.include_router(clientes.router, tags=["clientes"])
app.include_router(syslog_routes.router, prefix="/api/v1/syslog", tags=["syslog"])
app.include_router(incidents.router, prefix="/api/v1/incidents", tags=["incidents"])

# ── Startup log ──────────────────────────────────────────────────────────────
@app.on_event("startup")
async def _log_security_status():
    rate_status = "ENABLED" if SLOWAPI_AVAILABLE else "DISABLED (slowapi not installed)"
    cors_status = f"origins={ALLOWED_ORIGINS}" if ALLOWED_ORIGINS else "disabled (same-origin only)"

    logger.info("=== Security Status ===")
    logger.info("  Authentication: DISABLED (sin API key, fase de transición)")
    logger.info(f"  Rate limiting: {rate_status}")
    logger.info(f"  CORS: {cors_status}")
    logger.info("  Security headers: ENABLED")
    logger.warning(
        "  ⚠ La API está abierta para lectura y escritura. "
        "Se activará la autenticación nueva cuando esté disponible."
    )
    logger.info("======================")

    try:
        from .influx_helper import set_status_window
        from ..config_ia import load_config_ia
        _ia_cfg = load_config_ia(os.environ.get("CONFIG_PATH", "config/config_ia.yaml"))
        set_status_window(_ia_cfg.ping_monitor.status_window_minutes)
        logger.info(f"Status window set to {_ia_cfg.ping_monitor.status_window_minutes} min")
    except Exception as e:
        logger.warning(f"Could not load ping config for status window: {e}")

    # Precalienta las consultas pesadas de Influx para que el primer request real
    # no pague el "golpe frío" de disco, y refresca antes de que venza la caché.
    try:
        import asyncio
        from .influx_helper import run_influx, get_active_device_ips, get_optical_power

        async def _prewarm_dash_cache():
            # Espera breve a que Influx esté listo tras un reinicio.
            await asyncio.sleep(5)
            while True:
                try:
                    await run_influx(get_active_device_ips)
                except Exception as e:
                    logger.warning(f"Prewarm active_device_ips: {e}")
                try:
                    await run_influx(get_optical_power, None, None, False)
                except Exception as e:
                    logger.warning(f"Prewarm optical_power: {e}")
                # Refrescar antes del vencimiento del cache (_DASH_TTL=45s).
                await asyncio.sleep(35)

        asyncio.create_task(_prewarm_dash_cache())
        logger.info("Prewarm de caché Influx iniciado (active_device_ips + optical_power, cada 35s)")
    except Exception as e:
        logger.warning(f"No se pudo iniciar prewarm de caché Influx: {e}")

@app.get("/newdesign", response_class=HTMLResponse)
async def newdesign():
    index_file = STATIC_DIR / "newdesign.html"
    if index_file.exists():
        content = index_file.read_text(encoding="utf-8")
        content_hash = hashlib.md5(content.encode()).hexdigest()[:8]
        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return HTMLResponse("Not Found", status_code=404)


@app.get("/rediseno", response_class=HTMLResponse)
async def rediseno():
    """Mockup temporal del rediseño de Incidencias (no forma parte del panel)."""
    mock_file = STATIC_DIR / "rediseno.html"
    if mock_file.exists():
        content = mock_file.read_text(encoding="utf-8")
        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return HTMLResponse("Not Found", status_code=404)


@app.get("/logs", response_class=HTMLResponse)
async def logs_mockup():
    """Mockup temporal de la seccion Logs (no forma parte del panel)."""
    mock_file = STATIC_DIR / "logs-mockup.html"
    if mock_file.exists():
        content = mock_file.read_text(encoding="utf-8")
        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return HTMLResponse("Not Found", status_code=404)

