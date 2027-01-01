"""Response models for map metrics and unit profiles."""

from typing import Self

from pydantic import model_validator

from app.domain import AdminLevel, DataNature
from app.schemas.base import ApiModel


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
