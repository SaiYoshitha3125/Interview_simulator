import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from . import realtime
from .config import AUTO_SEED, CORS_ORIGINS, FRONTEND_DIST
from .db import engine, init_db
from .routers import admin, candidate, live, mentor, ml, platform, student
from .seed import migrate_data, seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    realtime.hub.set_loop(asyncio.get_running_loop())
    init_db()
    if AUTO_SEED:
        with Session(engine) as db:
            seed(db)
    with Session(engine) as db:
        migrate_data(db)
    yield


app = FastAPI(title="Adaptive Technical Interview Simulator", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(candidate.router)
app.include_router(student.router)
app.include_router(admin.router)
app.include_router(live.router)
app.include_router(ml.router)
app.include_router(platform.router)
app.include_router(mentor.router)


@app.get("/api/health")
def health():
    return {"ok": True}


if (Path(FRONTEND_DIST) / "assets").is_dir():  # production: serve the built React app from the same server
    app.mount("/assets", StaticFiles(directory=Path(FRONTEND_DIST) / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = Path(FRONTEND_DIST) / path
        return FileResponse(f if f.is_file() else Path(FRONTEND_DIST) / "index.html")
