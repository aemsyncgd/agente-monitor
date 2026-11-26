# tests/test_auth_noauth.py
"""La API no exige API key durante la fase de transición de autenticación.

Toda petición /api/* resuelve rol admin; no hay excepción por IP ni token.
"""
import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

import src.api.auth as auth_mod
from src.api.auth import AuthMiddleware, Role, require_role


def _make_app() -> FastAPI:
    app = FastAPI()

    @app.get("/health")
    async def health():
        return {"ok": True}

    @app.get("/api/v1/metrics/mikrotik")
    async def mikrotik():
        return {"ok": True}

    @app.post("/api/v1/metrics/mikrotik")
    async def mikrotik_write():
        return {"ok": True}

    @app.get("/api/auth/me")
    async def auth_me(request: Request):
        return {"authenticated": True, "role": getattr(request.state, "role", "none")}

    @app.get("/api/admin-check", dependencies=[Depends(require_role(Role.ADMIN))])
    async def admin_check():
        return {"ok": True}

    app.add_middleware(AuthMiddleware)
    return app


@pytest.fixture(autouse=True)
def auth_enabled(monkeypatch):
    """Fuerza la configuración antigua con key para demostrar el cambio."""
    monkeypatch.setattr(auth_mod, "API_KEY_ADMIN", "admin-key", raising=False)
    monkeypatch.setattr(auth_mod, "API_KEY_VIEWER", "", raising=False)
    monkeypatch.setattr(auth_mod, "API_KEY_OPERATOR", "", raising=False)
    monkeypatch.setattr(auth_mod, "TV_NOAUTH_NETWORKS", [], raising=False)


def _client() -> TestClient:
    return TestClient(_make_app())


def test_get_without_key_allowed():
    assert _client().get("/api/v1/metrics/mikrotik").status_code == 200


def test_write_without_key_allowed():
    assert _client().post("/api/v1/metrics/mikrotik").status_code == 200


def test_bogus_key_ignored():
    r = _client().get("/api/v1/metrics/mikrotik", headers={"X-API-Key": "basura"})
    assert r.status_code == 200


def test_auth_me_without_key():
    r = _client().get("/api/auth/me")
    assert r.status_code == 200
    assert r.json() == {"authenticated": True, "role": "admin"}


def test_require_role_still_works_without_key():
    assert _client().get("/api/admin-check").status_code == 200


def test_public_path_still_works():
    assert _client().get("/health").status_code == 200
