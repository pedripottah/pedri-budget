"""FastAPI application factory with CORS, API routes, and built React SPA fallback."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from pedri.api.routes import router as api_router


def get_web_dist_dir() -> Path:
    """Resolve the compiled React frontend directory."""
    env_dir = os.environ.get("PEDRI_WEB_DIST", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return Path(__file__).resolve().parents[3] / "web" / "dist"


def create_app(web_dist_dir: Path | None = None) -> FastAPI:
    """Create and configure the pedri FastAPI application."""
    dist_dir = (web_dist_dir or get_web_dist_dir()).resolve()

    fastapi_app = FastAPI(title="pedri", version="0.1.0")

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    fastapi_app.include_router(api_router, prefix="/api")

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        fastapi_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @fastapi_app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> Response:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")

        if full_path:
            candidate = (dist_dir / full_path).resolve()
            if candidate.is_relative_to(dist_dir) and candidate.is_file():
                return FileResponse(candidate)

        index_file = dist_dir / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)

        return JSONResponse(
            {"detail": "Web UI not built. Run 'npm run build' in web/."},
            status_code=503,
        )

    return fastapi_app


app = create_app()
