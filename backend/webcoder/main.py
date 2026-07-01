"""FastAPI application factory.

Mounts the API routers and serves the static frontend. The static mount is added
last so ``/api/*`` routes match before the catch-all static handler. Mirrors
RCALibrary's ``main.py``.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import __version__, extensions
from .api import routes_jobs, routes_meta
from .config import get_settings
from .errors import register_exception_handlers


def create_app() -> FastAPI:
    settings = get_settings()

    # Load plugins FIRST so their agent adapters / auth provider register before the
    # dependency singletons are built.
    if settings.plugins:
        extensions.load_plugins(settings.plugins.split(","))

    app = FastAPI(
        title="WebCoder",
        version=__version__,
        description="Agentic generation of network-configuration script repos.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.middleware("http")
    async def _revalidate_static(request: Request, call_next):
        """Make the browser revalidate static assets (via ETag) so UI edits show up."""
        response = await call_next(request)
        if not request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.include_router(routes_meta.router)
    app.include_router(routes_jobs.router)

    # Optional use-case static assets served at /ext (mounted before the root catch-all).
    if settings.frontend_ext_dir and settings.frontend_ext_dir.exists():
        app.mount("/ext", StaticFiles(directory=str(settings.frontend_ext_dir)), name="frontend-ext")

    # Serve the static frontend at the root (added last; /api/* already matched).
    if settings.frontend_dir.exists():
        app.mount("/", StaticFiles(directory=str(settings.frontend_dir), html=True), name="frontend")

    return app


app = create_app()
