"""Settings from webapp/backend/.env (never from code). DB password and JWT secret live only there."""
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


def _need(name):
    v = os.getenv(name)
    if v is None or not v.strip() or v.strip().startswith("your-"):
        raise SystemExit(f"{name} is not set. Copy .env.example to .env in {BACKEND_DIR} and fill it in.")
    return v.strip()


@dataclass(frozen=True)
class Settings:
    dbHost: str
    dbPort: int
    dbName: str
    dbUser: str
    dbPassword: str
    jwtSecret: str
    dfRoot: Path
    configPath: Path
    lexiconPath: Path
    trainPath: Path
    method: str


def load():
    root = Path(os.getenv("DF_ROOT") or BACKEND_DIR.parents[1]).resolve()
    secret = os.getenv("JWT_SECRET", "").strip()
    if not secret or secret.startswith("paste-"):
        print("WARNING: JWT_SECRET not set in .env; using a random one (logins end when the server restarts).")
        secret = secrets.token_hex(32)
    rel = lambda name, default: (root / os.getenv(name, default).replace("\\", "/")).resolve()  # noqa: E731
    return Settings(
        dbHost=os.getenv("DB_HOST", "localhost"), dbPort=int(os.getenv("DB_PORT", "5432")),
        dbName=os.getenv("DB_NAME", "denguefusion"), dbUser=os.getenv("DB_USER", "postgres"),
        dbPassword=_need("DB_PASSWORD"), jwtSecret=secret, dfRoot=root,
        configPath=rel("DF_CONFIG", "config/frozenParams.json"),
        lexiconPath=rel("DF_LEXICON", "lexicon/bsclV1.csv"),
        trainPath=rel("DF_TRAIN", "data/dummy/splits/train.csv"),
        method=os.getenv("DF_METHOD", "P"))


settings = load()
