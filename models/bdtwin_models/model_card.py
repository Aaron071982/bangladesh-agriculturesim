"""Model card contract. No model may be registered or served without a complete card.

The fields mirror the project quality gate: features, target, training period, split strategy,
metrics, uncertainty and limitations must be documented, and causal claims are opt-in only with
cited identification evidence.
"""

from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OutputNature(StrEnum):
    ESTIMATED = "estimated"
    FORECAST = "forecast"
    SCENARIO = "scenario"


class SplitStrategy(StrEnum):
    CHRONOLOGICAL_HOLDOUT = "chronological_holdout"
    EXPANDING_WINDOW = "expanding_window"
    ROLLING_WINDOW = "rolling_window"
    BLOCKED_TEMPORAL_CV = "blocked_temporal_cv"


class Variable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    unit: str = Field(min_length=1)
    source_dataset_slug: str


class Metric(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str  # e.g. "MAE"
    value: float
    unit: str = Field(min_length=1)
    evaluation_period: str


class ModelCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str
    version: str
    algorithm: str
    output_nature: OutputNature
    target: Variable
    features: list[Variable] = Field(min_length=1)
    training_start: date
    training_end: date
    split_strategy: SplitStrategy
    metrics: list[Metric] = Field(min_length=1)
    uncertainty_method: str = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)
    supports_causal_claims: bool = False
    causal_identification_evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.training_end <= self.training_start:
            raise ValueError("training_end must be after training_start")
        if self.supports_causal_claims and not self.causal_identification_evidence:
            raise ValueError("supports_causal_claims requires cited causal_identification_evidence")
        return self
