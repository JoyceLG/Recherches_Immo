"""Application FastAPI : API sous /api et front Vue compilé servi en statique."""

from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from recherches_immo import __version__
from recherches_immo.api.routers import (
    admin_settings,
    auth,
    geo,
    health,
    jobs,
    listings,
    properties,
    searches,
    sources,
    users,
)
from recherches_immo.core.config import get_settings
from recherches_immo.core.logging import configure_logging

CSRF_HEADER = "X-Requested-With"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

CSP = (
    "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; connect-src 'self'; font-src 'self' data:; frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'"
)


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Protection CSRF : un en-tête personnalisé ne peut pas être envoyé par un autre site
        # sans pré-vérification CORS (refusée, aucune origine externe n'est autorisée).
        if (
            request.url.path.startswith("/api/")
            and request.method not in _SAFE_METHODS
            and not request.headers.get(CSRF_HEADER)
        ):
            return JSONResponse({"detail": "En-tête de requête manquant."}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if not request.url.path.startswith("/api/docs"):
            response.headers.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        docs_url="/api/docs" if settings.is_dev else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.is_dev else None,
    )
    app.add_middleware(SecurityMiddleware)
    for module in (
        health,
        auth,
        users,
        sources,
        searches,
        listings,
        properties,
        jobs,
        geo,
        admin_settings,
    ):
        app.include_router(module.router, prefix="/api")

    static_dir = Path(settings.static_dir)
    if (static_dir / "index.html").is_file():
        _mount_spa(app, static_dir)
    return app


def _mount_spa(app: FastAPI, static_dir: Path) -> None:
    if (static_dir / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")
    index = static_dir / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(static_dir.resolve()):
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
