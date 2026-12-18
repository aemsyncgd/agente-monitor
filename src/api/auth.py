# src/api/auth.py
"""
Authorization for the monitoring API.

Durante la transición al nuevo sistema de autenticación no se exige API key:
toda petición /api/* resuelve rol admin. El rol se guarda en request.state.role
para que las dependencias de ruta (require_role) sigan funcionando sin cambios.

ADVERTENCIA: esto deja la API abierta para lectura y escritura. Es temporal y
será sustituido por el nuevo sistema de autenticación.
"""
import logging
import os
from typing import Set

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

# Paths that NEVER require authentication
PUBLIC_PATHS: Set[str] = {
    "/health",
    "/api/v1/health/",
    "/api/v1/health/collectors",
    "/api/v1/health/ai",
    "/api/v1/health/pipeline",
    "/docs",
    "/openapi.json",
    "/redoc",
}

# Paths that require admin role (destructive write operations)
ADMIN_PATHS: Set[str] = {
    "/api/nodes/",           # POST create node
    "/api/agent/instructions",  # POST create instruction
}

# Paths that are deprecated
DEPRECATED_PREFIXES: tuple = ()


# ── Role definitions ─────────────────────────────────────────────────────────

class Role:
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
    NONE = "none"


# ── Auth Middleware ───────────────────────────────────────────────────────────

class AuthMiddleware(BaseHTTPMiddleware):
    """
    Sin autenticación por key: toda petición /api/* recibe el rol admin.

    Los paths públicos y los que no empiezan por /api/ pasan sin cambios.
    La excepción temporal de IPs para las pantallas TV ya no es necesaria.
    """

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # Exempt public paths
        if path in PUBLIC_PATHS or path.startswith("/static") or path == "/":
            return await call_next(request)

        # Only /api/* paths go through the (temporary) authorization step
        if path.startswith("/api/"):
            request.state.role = Role.ADMIN

        return await call_next(request)


# ── Rate Limiting ────────────────────────────────────────────────────────────

# Rate limit categories with their limits (requests per window)
RATE_LIMITS = {
    "default": "120/minute",
    "chat": "10/minute",           # LLM chat is expensive
    "test_device": "5/minute",     # Runs ping/SNMP — abuse risk
    "generate_report": "3/minute", # Sends to Telegram
    "write_config": "20/minute",   # Config mutations
}


def get_rate_limit_key(request: Request) -> str:
    """Return the rate limit category for a given request."""
    path = request.url.path

    if path == "/api/agent/llm/chat":
        return "chat"
    if path == "/api/devices/test":
        return "test_device"
    if path == "/api/reporte/generate":
        return "generate_report"
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        return "write_config"
    return "default"


# ── CORS ─────────────────────────────────────────────────────────────────────

def get_cors_origins() -> list:
    """Return configured CORS origins. Empty list = same-origin only."""
    return ALLOWED_ORIGINS


# ── Route-level dependencies ─────────────────────────────────────────────────

def require_role(min_role: str):
    """
    FastAPI dependency factory for role-based access control.

    Usage:
        @router.post("/something", dependencies=[Depends(require_role(Role.ADMIN))])
        async def create_thing(): ...

        @router.get("/something", dependencies=[Depends(require_role(Role.VIEWER))])
        async def read_thing(): ...
    """
    role_hierarchy = {
        Role.ADMIN: 3,
        Role.OPERATOR: 2,
        Role.VIEWER: 1,
        Role.NONE: 0,
    }

    async def _check(request: Request):
        current_role = getattr(request.state, "role", Role.NONE)
        if role_hierarchy.get(current_role, 0) < role_hierarchy.get(min_role, 0):
            raise HTTPException(
                status_code=403,
                detail=f"Role '{min_role}' or higher required. Current role: '{current_role}'.",
            )

    return _check
