"""app.py — FastAPI app factory + lifespan + static mount (spec §1, §6).

- mounts web/dist at / when it exists (StaticFiles html=True) — prod single-port
- API routers from backend/api.py under /api
- CORS open for dev (vite :5173)
- run.sh: uvicorn backend.app:app --port 8330
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import paths, store

_DIST = paths.repo_root() / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init_db()
    yield
    # nothing to tear down: workers are subprocesses, sqlite is file-backed


def create_app() -> FastAPI:
    app = FastAPI(
        title="ForgeBench",
        version="0.1.0",
        description="AIO model training + testing dashboard",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # dev: vite on :5173
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from .api import router

    app.include_router(router)

    if _DIST.is_dir():
        index = _DIST / "index.html"

        # SPA fallback: unknown non-/api GET paths (e.g. /card/:id) -> index.html
        from starlette.exceptions import HTTPException as StarletteHTTPException

        @app.exception_handler(StarletteHTTPException)
        async def _spa_fallback(request, exc):
            name = PurePosixPath(request.url.path).name
            if (exc.status_code == 404 and request.method == "GET"
                    and not request.url.path.startswith("/api")
                    and "." not in name):
                return FileResponse(index)
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

        app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="web")
    else:
        @app.get("/", include_in_schema=False)
        async def _no_web():
            return {
                "app": "ForgeBench",
                "web": "web/dist not built — run.sh builds it, or use the API",
            }

    return app


app = create_app()