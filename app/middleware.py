"""HTTP middleware: request logging with a request id, and security headers on every response."""

import logging
import os
import re
import sys
import time
import uuid

from fastapi import FastAPI, Request

request_log = logging.getLogger("splitsmart.request")

# The app loads only its own files. /docs and /redoc load Swagger UI / ReDoc from a CDN, so the
# strict policy is not applied there (they show no user data).
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
DOC_PATHS = ("/docs", "/redoc")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")  # accept a caller's id only if it is safe to log


def configure_logging() -> None:
    """One line per request on stderr: `method path status duration request_id`.

    Only the path is logged: no query string, headers, cookies or bodies (no tokens or passwords).
    """
    logger = logging.getLogger("splitsmart")
    if logger.handlers:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(os.environ.get("SPLITSMART_LOG_LEVEL", "INFO").upper())
    logger.propagate = False


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if not request.url.path.startswith(DOC_PATHS):
            response.headers.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")  # balances and accounts are private
        return response

    # Added last, so it runs first (outermost) and also times the security-header middleware.
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            ms = (time.perf_counter() - start) * 1000
            request_log.exception("%s %s 500 %.1fms %s", request.method, request.url.path, ms, request_id)
            raise
        ms = (time.perf_counter() - start) * 1000
        level = logging.WARNING if response.status_code >= 500 else logging.INFO
        request_log.log(
            level, "%s %s %d %.1fms %s", request.method, request.url.path, response.status_code, ms, request_id
        )
        response.headers["X-Request-ID"] = request_id
        return response
