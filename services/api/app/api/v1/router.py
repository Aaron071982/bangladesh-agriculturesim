from fastapi import APIRouter

from app.api.v1 import admin_units, catalog, health, spatial

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(health.router)
api_v1.include_router(admin_units.router)
api_v1.include_router(catalog.router)
api_v1.include_router(spatial.router)
