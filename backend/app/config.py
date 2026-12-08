import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}")
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
SANDBOX_MODE = os.getenv("SANDBOX_MODE", "subprocess")  # subprocess | docker
SANDBOX_IMAGE = os.getenv("SANDBOX_IMAGE", "python:3.11-slim")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))
AUTO_SEED = os.getenv("AUTO_SEED", "1") == "1"
ENGINE_VERSION = "rwf-1.0"


def _jwt_secret() -> str:
    env = os.getenv("JWT_SECRET")
    if env:
        return env
    f = DATA_DIR / "jwt_secret"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
    return f.read_text().strip()


JWT_SECRET = _jwt_secret()
