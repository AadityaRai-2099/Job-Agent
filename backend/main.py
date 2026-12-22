"""FastAPI entry point.  Run:  uvicorn backend.main:create_app --factory --reload"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .database import init_db
from .routers import applications, auth, jobs, profile, resume_profiles, search
from .security import FieldCipher, LoginRateLimiter
from .services.gemini import GeminiClient, LLMClient
from .services.job_scraper import Scraper, make_subprocess_scraper

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def create_app(settings: Settings | None = None, llm: LLMClient | None = None, scraper: Scraper | None = None,
               background_runs: bool = True, sleep=None) -> FastAPI:
    settings = settings or load_settings()
    init_db(settings.db_path)
    for sub in ("uploads", "tailored_resumes"):
        (settings.storage_dir / sub).mkdir(parents=True, exist_ok=True)

    app = FastAPI(
        title="Job Application Agent",
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )
    app.state.settings = settings
    app.state.cipher = FieldCipher(settings.pii_encryption_key)
    if llm is None and settings.gemini_api_key and settings.gemini_model:
        llm = GeminiClient(settings.gemini_api_key, settings.gemini_model)
    app.state.llm = llm  # None until GEMINI_API_KEY and GEMINI_MODEL are both set
    app.state.scraper = scraper or make_subprocess_scraper(settings.scrape_timeout_seconds)
    app.state.background_runs = background_runs  # tests run searches inline for determinism
    app.state.sleep = sleep or time.sleep
    app.state.limiter = LoginRateLimiter(settings.login_max_attempts, settings.login_window_seconds)

    @app.middleware("http")
    async def origin_and_headers(request: Request, call_next):
        # CSRF defence in depth (cookie is SameSite=Strict): refuse state-changing requests from foreign origins.
        if request.method == "POST" and request.url.path == "/resume-profiles/upload":
            declared = request.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > settings.max_upload_bytes + 65536:
                return JSONResponse({"detail": {"error": "too_large", "message": "File too large"}}, status_code=413)
        origin = request.headers.get("origin")
        if request.method not in _SAFE_METHODS and origin and origin not in settings.allowed_origins:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(resume_profiles.router)
    app.include_router(search.router)
    app.include_router(jobs.router)
    app.include_router(applications.router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app
