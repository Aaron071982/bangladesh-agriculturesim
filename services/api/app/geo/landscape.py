"""Descriptive landscape type from WorldCover 2021 shares.

This is a description of land cover, not an official agro-ecological zone. Land cover alone cannot
show hills, or tell a haor from a river, so the names do not claim to. The first matching rule
wins. Thresholds are percentages of the whole unit.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.etl.zonal import LandCoverResult

MIN_CLASSIFIED_PCT = 90.0
_EPSILON = 1e-9  # shares that should sum exactly to a threshold must still meet it


class LandscapeType(StrEnum):
    MANGROVE = "mangrove_coastal"
    BUILT_UP = "built_up"
    WATER_WETLAND = "water_wetland"
    TREE_COVER = "tree_cover"
    CROPLAND = "cropland"
    MIXED = "mixed"


@dataclass(frozen=True)
class LandscapeRule:
    type: LandscapeType
    classes: tuple[int, ...]  # WorldCover codes whose shares are added
    min_pct: float


DEFAULT_RULES: tuple[LandscapeRule, ...] = (
    LandscapeRule(LandscapeType.MANGROVE, (95,), 10.0),
    LandscapeRule(LandscapeType.BUILT_UP, (50,), 25.0),
    LandscapeRule(LandscapeType.WATER_WETLAND, (80, 90), 30.0),
    LandscapeRule(LandscapeType.TREE_COVER, (10,), 50.0),
    LandscapeRule(LandscapeType.CROPLAND, (40,), 50.0),
)


def classify_landscape(
    result: LandCoverResult, rules: Sequence[LandscapeRule] = DEFAULT_RULES
) -> tuple[LandscapeType | None, str | None]:
    """Return the type, or None and the reason there is none."""
    shares = result.shares_pct
    if shares is None:
        return None, "WorldCover 2021 has no classified cell in this unit."
    if result.classified_pct < MIN_CLASSIFIED_PCT - _EPSILON:
        return None, (
            f"WorldCover 2021 classifies only {result.classified_pct:.1f}% of this unit; "
            f"a type needs at least {MIN_CLASSIFIED_PCT:.0f}%."
        )
    for rule in rules:
        if sum(shares[code] for code in rule.classes) >= rule.min_pct - _EPSILON:
            return rule.type, None
    return LandscapeType.MIXED, None
