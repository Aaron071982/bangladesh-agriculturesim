from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain import PublicationAudience


class AppEnv(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class LogFormat(StrEnum):
    JSON = "json"
    CONSOLE = "console"


def _settings_env_files() -> tuple[Path, ...]:
    """Host checkout `.env` plus a cwd `.env`. Never walk off the container root."""
    files: list[Path] = []
    here = Path(__file__).resolve()
    if len(here.parents) >= 4:
        files.append(here.parents[3] / ".env")
    files.append(Path(".env"))
    return tuple(files)


class Settings(BaseSettings):
    """Runtime configuration. All values come from environment variables; no secrets in code."""

    model_config = SettingsConfigDict(
        env_file=_settings_env_files(),
        extra="ignore",
    )

    app_env: AppEnv = AppEnv.DEVELOPMENT
    log_level: str = "INFO"
    log_format: LogFormat = LogFormat.JSON

    database_url: PostgresDsn
    ingest_database_url: PostgresDsn | None = Field(
        default=None,
        description=(
            "Optional database URL for write CLI commands (import, seed, ingest, governance). "
            "Allows the FastAPI server to run on a read-only DATABASE_URL (bdtwin_api) while "
            "operator CLI writes use bdtwin_ingest. Falls back to DATABASE_URL when unset."
        ),
    )
    redis_url: str | None = None
    object_storage_endpoint: str | None = Field(
        default=None, description="Base URL of the S3-compatible endpoint, e.g. http://minio:9000"
    )
    object_storage_access_key: str | None = None
    object_storage_secret_key: str | None = None
    object_storage_bucket: str | None = Field(default=None, description="Private artifacts bucket")
    data_root: Path = Field(
        default=Path("/data"),
        description="Host/container path for raw, processed and metadata spatial files",
    )
    host_data_root: Path | None = Field(
        default=None,
        description=(
            "Host directory bind-mounted at DATA_ROOT in Compose. On the host, processing "
            "uses this path when DATA_ROOT is the container path /data and is not a verified "
            "volume. Compose keeps DATA_ROOT=/data inside the API container."
        ),
    )
    data_volume_uuid: str | None = Field(
        default=None,
        description=(
            "Persistent Volume UUID of the geospatial data disk. When set, DATA_ROOT must "
            "contain a matching .volume-identity.json. A missing or different volume is a "
            "hard failure; the API will not create a replacement tree on another disk."
        ),
    )

    cors_origins_raw: str = Field(default="", alias="CORS_ORIGINS")
    health_check_timeout_seconds: float = 2.0
    spatial_audience: PublicationAudience = Field(
        default=PublicationAudience.PUBLIC,
        description="Audience of this deployment; only publications it allows are served",
    )
    cdse_username: str | None = Field(
        default=None,
        description="Copernicus Data Space Ecosystem username. Never log this value.",
    )
    cdse_password: str | None = Field(
        default=None,
        description="Copernicus Data Space Ecosystem password. Never log this value.",
    )
    internal_access_token: str | None = Field(
        default=None,
        description=(
            "When set on an internal-audience process, protected routes require "
            "Authorization: Bearer <token>. Empty or unset keeps the localhost-only "
            "trust model. Never a frontend (NEXT_PUBLIC_*) variable."
        ),
    )
    scenario_auth_required: bool = Field(
        default=False,
        description=(
            "When True (or outside development/test), scenario mutations require a valid "
            "Bearer token matching SCENARIO_AUTH_TOKEN or INTERNAL_ACCESS_TOKEN (SEC-07/08)."
        ),
    )
    scenario_auth_token: str | None = Field(
        default=None,
        description="Optional Bearer token authorizing scenario write mutations (never logged).",
    )
    rate_limit_enabled: bool = Field(
        default=False,
        description=(
            "Enable in-process sliding-window rate limiting (SEC-10). Automatically active in "
            "staging/production; opt-in on localhost development/test."
        ),
    )
    rate_limit_read_per_minute: int = Field(default=300, ge=1, le=100000)
    rate_limit_write_per_minute: int = Field(default=30, ge=1, le=10000)
    response_cache_enabled: bool = Field(
        default=True,
        description="Enable L1+Redis read-through cache for allowlisted GET routes (off in test).",
    )

    @property
    def effective_rate_limit_enabled(self) -> bool:
        return self.rate_limit_enabled or not self.is_local

    @field_validator(
        "data_volume_uuid",
        "host_data_root",
        "ingest_database_url",
        "scenario_auth_token",
        mode="before",
    )
    @classmethod
    def empty_optional_is_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value

    def resolved_data_root(self) -> Path:
        """Filesystem that holds raw/processed/scratch for this process.

        Compose sets DATA_ROOT=/data (the bind mount). Host CLI processes should not
        write to a missing /data or to the internal ./data tree when HOST_DATA_ROOT
        points at the verified external volume.
        """
        root = Path(self.data_root)
        identity = root / ".volume-identity.json"
        if root.is_dir() and (not (self.data_volume_uuid or "").strip() or identity.is_file()):
            return root
        if self.host_data_root is not None:
            return Path(self.host_data_root)
        return root

    @property
    def is_local(self) -> bool:
        """Development/test: diagnostics such as exception text may be returned to callers."""
        return self.app_env in {AppEnv.DEVELOPMENT, AppEnv.TEST}

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
