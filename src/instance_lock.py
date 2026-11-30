# src/instance_lock.py
"""Candados para evitar instancias duplicadas del mismo servicio.

Un segundo despliegue (otro proceso, contenedor u host) que comparta el token
del bot o la configuración de reportes puede duplicar envíos y provocar 409 en
Telegram. Hay dos niveles:

- `FileLock`: exclusión entre procesos del mismo host (fcntl).
- `RedisLock`: exclusión entre hosts que compartan Redis. Si Redis no está
  disponible se continúa sin lock distribuido (fail-open) pero se registra un
  warning, para no dejar el monitoreo sin reportes por una dependencia caída.
"""
import fcntl
import logging
import os
import socket
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[1]
LOCK_DIR = BASE_DIR / "data" / "locks"

_RELEASE_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


class FileLock:
    """Lock exclusivo por proceso usando `flock` sobre un archivo."""

    def __init__(self, name: str, directory: Optional[Path] = None):
        self.name = name
        self.path = Path(directory or LOCK_DIR) / f"{name}.lock"
        self._fh = None

    def acquire(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fh = open(self.path, "a+", encoding="utf-8")
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            holder = ""
            try:
                holder = self.path.read_text(encoding="utf-8").strip()
            except Exception:
                pass
            logger.error(
                f"Ya hay otra instancia de '{self.name}' en este host "
                f"({self.path}); titular: {holder or 'desconocido'}"
            )
            return False
        except Exception as e:
            logger.warning(f"No se pudo crear el lock '{self.name}': {e}")
            return True
        fh.seek(0)
        fh.truncate()
        fh.write(
            f"pid={os.getpid()} host={socket.gethostname()} "
            f"since={datetime.now().isoformat(timespec='seconds')}\n"
        )
        fh.flush()
        self._fh = fh
        logger.info(f"Lock de instancia adquirido: {self.path}")
        return True

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            self._fh.close()
        except Exception:
            pass
        finally:
            self._fh = None

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


class RedisLock:
    """Lock distribuido simple (SET NX EX) con liberación segura por token."""

    def __init__(self, name: str, redis_url: Optional[str] = None,
                 ttl: int = 600):
        self.name = name
        self.key = f"agente-monitor:lock:{name}"
        self.redis_url = redis_url or os.environ.get(
            "REDIS_URL", "redis://localhost:6379/0"
        )
        self.ttl = max(30, int(ttl))
        self.token = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex}"
        self._r = None

    def acquire(self) -> bool:
        try:
            import redis

            self._r = redis.Redis.from_url(self.redis_url, socket_timeout=5)
            self._r.ping()
            ok = self._r.set(self.key, self.token, nx=True, ex=self.ttl)
            if not ok:
                holder = self._r.get(self.key)
                logger.error(
                    f"Lock distribuido '{self.key}' en uso por "
                    f"{holder!r}; otra instancia está trabajando"
                )
                return False
            return True
        except Exception as e:
            logger.warning(
                f"Redis no disponible para el lock '{self.name}' ({e}); "
                "se continúa sin lock distribuido"
            )
            self._r = None
            return True

    def release(self) -> None:
        if self._r is None:
            return
        try:
            self._r.eval(_RELEASE_LUA, 1, self.key, self.token)
        except Exception:
            pass
        finally:
            self._r = None

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
