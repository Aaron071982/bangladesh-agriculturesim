"""Response models for map metrics and unit profiles."""

from datetime import datetime
from typing import Self

from pydantic import Field, model_validator

from app.domain import AdminLevel, DataNature
from app.schemas.analytics import EarlyWarningAlertOut
from app.schemas.base import ApiModel
from app.schemas.geography import AdminUnitOut


class SourcedValueOut(ApiModel):
    """A value with its source, or the reason there is none."""

    value: float | str | None = None
    unit: str | None = None
    period: str | None = None
    data_nature: DataNature | None = None
    dataset_slug: str | None = None
    note: str | None = None
    null_reason: str | None = None

    @model_validator(mode="after")
    def _sourced_or_explained(self) -> Self:
        if self.value is None:
            if not self.null_reason:
                raise ValueError("a missing value needs a reason")
            return self
        if self.null_reason:
            raise ValueError("a value cannot also have a null reason")
        if not (self.unit and self.period and self.data_nature and self.dataset_slug):
            raise ValueError("a value needs its source: unit, period, data nature and dataset")
        return self


class MapMetricOut(ApiModel):
    id: str
    label_en: str
    label_bn: str
    unit: str
    diverging: bool = Field(description="Signed values, to be read against zero")
    levels: list[AdminLevel]
    group: str
    data_nature: DataNature
    dataset_slug: str
    citation: str | None
    note_en: str
    note_bn: str
    available_periods: list[str]


class MapMetricCatalogueOut(ApiModel):
    boundary_version: str
    metrics: list[MapMetricOut]


class MapMetricValuesOut(ApiModel):
    """Every unit of the level is a key of `values`; each null one has a `null_reasons` entry."""

    metric_id: str
    boundary_version: str
    level: AdminLevel
    period: str | None
    available_periods: list[str]
    unit: str
    data_nature: DataNature
    dataset_slug: str
    citation: str | None
    is_demo: bool
    values: dict[str, float | None]
    null_reasons: dict[str, str]


class ProfileItemOut(SourcedValueOut):
    """One labelled, sourced value of a unit profile."""

    id: str
    label_en: str
    label_bn: str
    note_bn: str | None = None


class ProfilePointOut(ApiModel):
    period: str
    value: float | None = Field(description="NULL is a gap in the source, never zero")


class ProfileSeriesOut(ApiModel):
    id: str
    label_en: str
    label_bn: str
    unit: str
    data_nature: DataNature
    dataset_slug: str
    points: list[ProfilePointOut]


class ProfileSectionOut(ApiModel):
    items: list[ProfileItemOut]
    series: list[ProfileSeriesOut] = Field(default_factory=list)
    null_reason: str | None = Field(default=None, description="Why the whole section is empty")


class ProfileAlertsOut(ApiModel):
    items: list[EarlyWarningAlertOut]
    null_reason: str | None = None


class ProfileRunOut(ApiModel):
    run_id: int
    scenario_slug: str
    scenario_name: str
    crop_code: str
    target_period: str
    finished_at: datetime | None


class ProfileSimulationsOut(ApiModel):
    runs: list[ProfileRunOut]
    null_reason: str | None = None


class DistrictSectionsOut(ApiModel):
    """Everything that is only held by district."""

    crops: ProfileSectionOut
    climate: ProfileSectionOut
    drought_heat: ProfileSectionOut
    flood: ProfileSectionOut
    soil: ProfileSectionOut
    prices: ProfileSectionOut
    alerts: ProfileAlertsOut
    simulations: ProfileSimulationsOut


class ProfileIdentityOut(AdminUnitOut):
    area: ProfileItemOut


class ProfileAncestorOut(ApiModel):
    level: AdminLevel
    code: str
    name_en: str
    name_bn: str | None


class ParentDistrictOut(ApiModel):
    code: str
    name_en: str
    name_bn: str | None
    sections: DistrictSectionsOut


class ProfileSourceOut(ApiModel):
    dataset_slug: str
    title: str
    citation: str | None
    license_name: str | None
    source_url: str | None
    data_nature: DataNature
    is_demo: bool


class UnitProfileOut(DistrictSectionsOut):
    """A unit's own facts; an upazila's district figures sit only under `parent_district`."""

    boundary_version: str
    identity: ProfileIdentityOut
    hierarchy: list[ProfileAncestorOut]
    landscape: ProfileSectionOut
    parent_district: ParentDistrictOut | None
    sources: list[ProfileSourceOut]
