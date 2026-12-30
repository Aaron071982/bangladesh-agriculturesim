from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import api_v1
from app.config import AppEnv, Settings, get_settings
from app.errors import register_error_handlers
from app.logging_config import configure_logging
from app.middleware import RequestContextMiddleware
from app.services.cache import ResponseCacheMiddleware

DESCRIPTION = """
REST API for the Bangladesh Agricultural Digital Twin (Phases 1-7: geospatial twin, crops,
climate, economics, water, food security, policy simulation laboratory, and operational
readiness).

Every value served by this API is traceable to a catalogued dataset. Records derived from
synthetic demonstration data carry `is_demo: true` and must never be presented as official data.
Geographic data are served only when a steward has published them for this deployment's
audience; publication is an operational approval, not government certification.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="Bangladesh Agricultural Digital Twin API",
        version=__version__,
        description=DESCRIPTION,
        # Interactive docs and the schema are published everywhere except production, where the
        # API surface is documented by the versioned contract in the repository instead.
        openapi_url=None if settings.app_env == AppEnv.PRODUCTION else "/api/v1/openapi.json",
        docs_url=None if settings.app_env == AppEnv.PRODUCTION else "/api/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    register_error_handlers(app)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET"],
            allow_headers=[
                "accept",
                "accept-language",
                "authorization",
                "content-type",
                "x-request-id",
            ],
            expose_headers=["x-request-id"],
        )
    app.add_middleware(ResponseCacheMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware, settings=settings)
    app.include_router(api_v1)
    return app
