from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app import __version__
from app.api.deps import AppSettings
from app.db.session import get_engine
from app.schemas.envelope import Envelope, ResponseMeta
from app.schemas.health import LivenessOut, ReadinessOut
from app.services import health

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=Envelope[LivenessOut], summary="Process liveness")
def live(settings: AppSettings) -> Envelope[LivenessOut]:
    """Returns 200 whenever the API process is running. Does not touch dependencies."""
    return Envelope(
        data=LivenessOut(
            service="bdtwin-api", version=__version__, environment=settings.app_env.value
        )
    )


@router.get(
    "/ready",
    response_model=Envelope[ReadinessOut],
    responses={503: {"model": Envelope[ReadinessOut], "description": "A dependency failed"}},
    summary="Dependency readiness",
)
def ready(settings: AppSettings) -> JSONResponse:
    """Checks the database (PostGIS + migrations at head), Redis and object storage."""
    result = health.readiness(get_engine(), settings)
    body = Envelope(data=result, meta=ResponseMeta()).model_dump(mode="json")
    return JSONResponse(status_code=200 if result.status == "ready" else 503, content=body)
