"""
FastAPI app. Run from webapp\\backend:  uvicorn app.main:app --port 8000
Serves the API under /api and the built React frontend (webapp/frontend/dist) at /.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import __version__
from app.db import engine
from app.engineService import service
from app.routes import phi, public

app = FastAPI(title="DengueFusion", version=__version__)
app.include_router(public.router)
app.include_router(phi.router)

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@app.on_event("startup")
def startup():
    with engine.connect() as c:
        c.execute(text("SELECT postgis_version()"))   # fails early if PostGIS is not enabled
    info = service().info()   # loads frozen params, lexicon, fits CCN on train
    print(f"G-MSTEF engine {info['engineVersion']} method {info['method']} frozen {info['frozenAt']} "
          f"(theta_low {info['thetaLow']}, theta_high {info['thetaHigh']}, E_min {info['eMin']}, phi {info['phi']})")


@app.get("/api/health")
def health():
    return {"ok": True, "engine": service().info()}


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "unknown API path")
        f = DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
