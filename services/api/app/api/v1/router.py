from fastapi import APIRouter

from app.api.v1 import admin_units, catalog, climate, crops, forecasts, health, reports, spatial

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(health.router)
api_v1.include_router(admin_units.router)
api_v1.include_router(catalog.router)
api_v1.include_router(spatial.router)
api_v1.include_router(crops.router)
api_v1.include_router(climate.router)
api_v1.include_router(forecasts.router)
api_v1.include_router(reports.router)
