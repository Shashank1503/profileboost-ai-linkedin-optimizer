"""FastAPI application entrypoint."""

from __future__ import annotations

import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app import obs
from app.config import get_settings

# Noisy/irrelevant paths we don't record as pipeline request events.
_UNLOGGED_PATHS = {"/health", "/docs", "/openapi.json", "/favicon.ico"}

# Methods that can't change state, so they don't need the CSRF origin check.
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.db import init_db

    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_dirs()

    app = FastAPI(
        title="ProfileBoost AI",
        version="0.1.0",
        lifespan=lifespan,
    )

    # The Chrome extension calls the backend from its chrome-extension://<id>
    # origin. Extension IDs are exactly 32 chars in [a-p], so we match only that
    # shape rather than any chrome-extension URL. Localhost origins are excluded
    # by default so other local apps/pages can't reach this unauthenticated API;
    # opt in with ALLOW_LOCALHOST_CORS=true for local web dev.
    origin_patterns = [r"chrome-extension://[a-p]{32}"]
    if settings.allow_localhost_cors:
        origin_patterns += [r"http://localhost(:\d+)?", r"http://127\.0\.0\.1(:\d+)?"]
    origin_regex = "^(" + "|".join(origin_patterns) + ")$"
    allowed_origin = re.compile(origin_regex)

    # Innermost middleware (registered first): CSRF origin check + request
    # timing/logging. CORS blocks cross-origin *reads* but not the execution of
    # "simple" state-changing requests, so we additionally reject any unsafe
    # method whose Origin isn't our extension. Requests with no Origin (curl,
    # native clients) are allowed.
    @app.middleware("http")
    async def security_and_timing(request: Request, call_next):
        if request.method not in _SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and not allowed_origin.match(origin):
                return JSONResponse(
                    {"detail": "Cross-origin request forbidden"}, status_code=403
                )
        start = time.perf_counter()
        response = await call_next(request)
        path = request.url.path
        if path not in _UNLOGGED_PATHS and not path.startswith("/debug"):
            obs.log_event(
                "request",
                method=request.method,
                path=path,
                status=response.status_code,
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=origin_regex,
        allow_credentials=False,
        # Only the methods/headers the extension actually uses.
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    # Outermost middleware (registered last): reject untrusted Host headers
    # before anything else runs (DNS-rebinding defense).
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list
    )

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "llm_provider": settings.llm_provider,
            # safe_llm_model strips any ARN account id; never the raw model id.
            "llm_model": settings.safe_llm_model,
        }

    from app.routers import data, debug, intake, profile, recommendations

    app.include_router(profile.router)
    app.include_router(intake.router)
    app.include_router(recommendations.router)
    app.include_router(data.router)
    app.include_router(debug.router)

    return app


app = create_app()
