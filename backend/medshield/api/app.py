"""FastAPI application factory."""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .. import __version__, sandbox
from ..config import settings
from ..detection.ner import ner_available
from ..formats.documents import tesseract_langs
from ..pipeline import default_engine
from ..security import logscrub
from ..security.auth import Principal
from ..security.keys import provider
from ..storage.db import init_db
from .deps import principal
from .routers import analyze, auth, documents, reviews, security, users, workspace

log = logging.getLogger("medshield")
BENCHMARK = Path(__file__).resolve().parents[2] / "benchmark" / "results" / "latest.json"
FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "dist"

CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'self'; object-src 'none'")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logscrub.install()
    init_db()
    from ..seed import has_documents, seed_accounts, seed_documents

    if settings().seed_demo:
        seed_accounts()
    threading.Thread(target=sandbox.warm, name="sandbox-warm", daemon=True).start()
    if settings().seed_demo and not has_documents():
        threading.Thread(target=seed_documents, name="seed-documents", daemon=True).start()
    default_engine()
    try:
        yield
    finally:
        sandbox.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(title="MedSecure API", version=__version__, lifespan=lifespan,
                  description="Detection-first PII protection for Indian medical records. No generative LLM.")
    app.add_middleware(CORSMiddleware, allow_origins=list(settings().allowed_origins), allow_credentials=True,
                       allow_methods=["GET", "POST"], allow_headers=["content-type", "x-csrf-token"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error rid=%s", rid)
            response = JSONResponse({"detail": "Internal error", "correlation_id": rid}, status_code=500)
        h = response.headers
        h["X-Request-ID"] = rid
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Content-Security-Policy"] = CSP
        if request.url.path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
            route = request.scope.get("route")
            log.info("request rid=%s route=%s status=%s duration_ms=%.0f", rid,
                     getattr(route, "path", "unmatched"), response.status_code,
                     (time.perf_counter() - started) * 1000)
        return response

    for r in (auth.router, analyze.router, documents.router, reviews.router, security.router, users.router, workspace.router):
        app.include_router(r)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/system")
    def system(p: Principal = Depends(principal)):
        return {
            "version": __version__,
            "detection_layers": default_engine().layers,
            "ner": "spaCy (discriminative, optional)" if ner_available() else "disabled",
            "generative_llm": False,
            "ocr_languages": tesseract_langs(),
            "key_provider": provider().name,
            "database": "postgresql (row-level security)" if settings().is_postgres else "sqlite",
            "sandbox": sandbox.status() | {"enabled": settings().sandbox},
            "session_minutes": settings().session_minutes,
            "stepup_minutes": settings().stepup_minutes,
        }

    @app.get("/api/benchmark")
    def benchmark(p: Principal = Depends(principal)):
        if not BENCHMARK.exists():
            return JSONResponse({"detail": "Run `python -m benchmark.run` to generate results"}, status_code=404)
        return json.loads(BENCHMARK.read_text())

    if FRONTEND.exists():
        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, "API endpoint not found")
            target = (FRONTEND / path).resolve()
            if path and target.is_file() and FRONTEND in target.parents:
                return FileResponse(target)
            return FileResponse(FRONTEND / "index.html")

    return app


app = create_app()
