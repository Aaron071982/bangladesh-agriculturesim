from fastapi import APIRouter

from app.api.v1 import (
    admin_units,
    analytics,
    catalog,
    climate,
    crops,
    economics,
    forecasts,
    health,
    profiles,
    reports,
    scenarios,
    spatial,
    system,
    water,
)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(health.router)
api_v1.include_router(system.router)
api_v1.include_router(analytics.router)
api_v1.include_router(admin_units.router)
api_v1.include_router(profiles.router)
api_v1.include_router(catalog.router)
api_v1.include_router(spatial.router)
api_v1.include_router(crops.router)
api_v1.include_router(climate.router)
api_v1.include_router(forecasts.router)
api_v1.include_router(reports.router)
api_v1.include_router(economics.router)
api_v1.include_router(water.router)
api_v1.include_router(scenarios.router)
