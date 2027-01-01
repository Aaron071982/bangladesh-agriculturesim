"""Controlled vocabularies shared by the database models and API schemas.

Stored as VARCHAR + CHECK constraints (not native PG enums) so adding a value is a simple,
reviewable migration.
"""

from enum import StrEnum


class AdminLevel(StrEnum):
    DIVISION = "division"
    DISTRICT = "district"
    UPAZILA = "upazila"

    @property
    def parent_level(self) -> "AdminLevel | None":
        return {
            AdminLevel.DIVISION: None,
            AdminLevel.DISTRICT: AdminLevel.DIVISION,
            AdminLevel.UPAZILA: AdminLevel.DISTRICT,
        }[self]

    @property
    def child_level(self) -> "AdminLevel | None":
        return {
            AdminLevel.DIVISION: AdminLevel.DISTRICT,
            AdminLevel.DISTRICT: AdminLevel.UPAZILA,
            AdminLevel.UPAZILA: None,
        }[self]


class DataNature(StrEnum):
    """Epistemic status of a dataset. Must be shown to users alongside any value."""

    OBSERVED = "observed"
    ESTIMATED = "estimated"
    FORECAST = "forecast"
    SCENARIO = "scenario"
    REFERENCE = "reference"  # e.g. administrative boundaries, code lists


class LicenseStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    RESTRICTED = "restricted"
    REJECTED = "rejected"


class TemporalResolution(StrEnum):
    STATIC = "static"
    DAILY = "daily"
    MONTHLY = "monthly"
    SEASONAL = "seasonal"
    ANNUAL = "annual"
    IRREGULAR = "irregular"


class LayerTemporalType(StrEnum):
    """How a map layer relates to time. Static and reference-year layers must not grow a
    time slider that implies a series that does not exist."""

    STATIC = "static"
    REFERENCE_YEAR = "reference_year"
    TIME_SERIES = "time_series"
    FORECAST = "forecast"
    SCENARIO = "scenario"


class IngestionStatus(StrEnum):
    PLANNED = "planned"
    REGISTERED = "registered"
    INGESTING = "ingesting"
    INGESTED = "ingested"
    FAILED = "failed"
    DEPRECATED = "deprecated"


class IngestionRunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class VariableValueType(StrEnum):
    NUMERIC = "numeric"
    CATEGORICAL = "categorical"
    TEXT = "text"
    GEOMETRY = "geometry"


# --- Spatial data governance (Phase 2) -------------------------------------------------------


class AssuranceMilestone(StrEnum):
    """Independent assurance states of a dataset. They are never inferred from one another:
    e.g. `approved_public` does not imply `government_certified`."""

    ACQUIRED = "acquired"
    METADATA_INSPECTED = "metadata_inspected"
    LICENSE_REVIEWED = "license_reviewed"
    TECHNICALLY_VALIDATED = "technically_validated"
    APPROVED_INTERNAL = "approved_internal"
    APPROVED_PUBLIC = "approved_public"
    GOVERNMENT_CERTIFIED = "government_certified"


class GovernanceAction(StrEnum):
    GRANT = "grant"
    REVOKE = "revoke"


class AccessClassification(StrEnum):
    OPEN = "open"
    RESTRICTED = "restricted"  # requires agency approval; never served without it
    CONFIDENTIAL = "confidential"


class UsePermission(StrEnum):
    PERMITTED = "permitted"
    CONDITIONAL = "conditional"
    NOT_PERMITTED = "not_permitted"
    UNKNOWN = "unknown"


class PublicationAudience(StrEnum):
    """Who may receive a published layer. Audience is a process setting (`SPATIAL_AUDIENCE`).
    When `INTERNAL_ACCESS_TOKEN` is set on an internal process, protected routes also require
    a matching Bearer token. Frontend environment variables never grant this audience."""

    INTERNAL = "internal"
    PUBLIC = "public"

    def allows(self, publication: "PublicationAudience") -> bool:
        return self is PublicationAudience.INTERNAL or publication is PublicationAudience.PUBLIC

    @property
    def visible(self) -> list["PublicationAudience"]:
        """Publication audiences this deployment may serve."""
        return [a for a in PublicationAudience if self.allows(a)]


class PublicationStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


class LayerKind(StrEnum):
    VECTOR = "vector"
    RASTER = "raster"
    TERRAIN = "terrain"
    BASEMAP = "basemap"


class LayerCategory(StrEnum):
    ADMINISTRATIVE = "administrative"
    BASEMAP = "basemap"
    HYDROLOGY = "hydrology"
    LAND_COVER = "land_cover"
    TERRAIN = "terrain"
    AGRICULTURE = "agriculture"
    SOIL = "soil"
    WATER = "water"
    CLIMATE = "climate"
    SIMULATION = "simulation"


class AssetKind(StrEnum):
    COG = "cog"
    PMTILES = "pmtiles"
    TERRAIN_TILESET = "terrain_tileset"


class AssetRole(StrEnum):
    CLASSIFICATION = "classification"
    CONTINUOUS = "continuous"
    DEM = "dem"
    HILLSHADE = "hillshade"
    BASEMAP = "basemap"
    QUANTIZED_MESH = "quantized_mesh"


class CodeSystem(StrEnum):
    OCHA_PCODE = "ocha_pcode"
    BBS_GEOCODE = "bbs_geocode"
    SOURCE_NATIVE = "source_native"
    DEMO = "demo"


class AliasType(StrEnum):
    OFFICIAL = "official"
    ALTERNATE_SPELLING = "alternate_spelling"
    HISTORICAL = "historical"


class QaSeverity(StrEnum):
    PASS = "pass"  # noqa: S105 - not a password
    WARNING = "warning"
    FAIL = "fail"


class QualityStatus(StrEnum):
    NOT_ASSESSED = "not_assessed"
    PASSED = "passed"
    PASSED_WITH_WARNINGS = "passed_with_warnings"
    FAILED = "failed"


class RunStage(StrEnum):
    STAGED = "staged"
    PUBLISHED = "published"
    REJECTED = "rejected"
    FAILED = "failed"


# --- Agricultural intelligence & forecasting (Phase 3) ---------------------------------------


class CropSeason(StrEnum):
    BORO = "boro"
    AMAN = "aman"
    AUS = "aus"
    RABI = "rabi"
    KHARIF_1 = "kharif_1"
    KHARIF_2 = "kharif_2"
    ANNUAL = "annual"


class ObservationQualityFlag(StrEnum):
    OK = "ok"
    VERIFIED_CORRECTION = "verified_correction"
    FLAGGED_REVIEW = "flagged_review"
    MISSING = "missing"


class ForecastHorizonType(StrEnum):
    NEAR_TERM_2026_2028 = "near_term_2026_2028"
    MEDIUM_TERM_2029_2031 = "medium_term_2029_2031"
    SCENARIO_2032_2035 = "scenario_2032_2035"


# --- Economics, water, environment & soil (Phases 4 & 5) -------------------------------------


class PriceStage(StrEnum):
    FARM_GATE = "farm_gate"
    PRODUCER_NATIONAL = "producer_national"
    WHOLESALE = "wholesale"
    RETAIL = "retail"


class HazardType(StrEnum):
    FLOOD_EXPOSURE = "flood_exposure"
    DROUGHT = "drought"
    HEAT_STRESS = "heat_stress"
    SALINITY = "salinity"


class SuitabilityClass(StrEnum):
    HIGH = "high"
    MODERATE = "moderate"
    MARGINAL = "marginal"
    UNSUITABLE = "unsuitable"
    INCOMPLETE_DATA = "incomplete_data"


# --- Policy laboratory, food security, RBAC & audit (Phase 6) --------------------------------


class UserRole(StrEnum):
    """Blueprint §3 persona roles for role-based access control (SEC-08)."""

    PUBLIC_VIEWER = "public_viewer"
    POLICY_ANALYST = "policy_analyst"
    DATA_STEWARD = "data_steward"
    SYSTEM_ADMIN = "system_admin"


class ScenarioScope(StrEnum):
    """`single` is one district or the country as one unit; `all_districts` runs each alone."""

    SINGLE = "single"
    ALL_DISTRICTS = "all_districts"


class SimulationRunKind(StrEnum):
    SINGLE = "single"
    BATCH = "batch"  # parent of one run per district
    DISTRICT = "district"  # one district of a batch


class SimulationRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
