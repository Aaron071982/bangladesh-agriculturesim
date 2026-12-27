"""Explicit units for scientific variables.

Every numeric quantity in the platform carries a unit. Conversions are only allowed within the
same physical dimension; anything else is an error rather than a silent coercion.

Conversion factors are exact definitions (SI / international acre), not empirical values.
"""

from dataclasses import dataclass
from enum import StrEnum


class Dimension(StrEnum):
    AREA = "area"
    MASS = "mass"
    YIELD = "mass_per_area"
    LENGTH = "length"  # incl. precipitation depth
    TEMPERATURE = "temperature"
    DIMENSIONLESS = "dimensionless"


@dataclass(frozen=True)
class UnitDef:
    symbol: str
    dimension: Dimension
    to_base: float  # multiply by this to get the dimension's base unit
    description: str


# Base units: ha (area), t (mass), t/ha (yield), mm (length), degC (temperature), 1.
_ACRE_HA = 0.40468564224  # international acre, exact

UNITS: dict[str, UnitDef] = {
    u.symbol: u
    for u in [
        UnitDef("ha", Dimension.AREA, 1.0, "hectare"),
        UnitDef("km2", Dimension.AREA, 100.0, "square kilometre"),
        UnitDef("acre", Dimension.AREA, _ACRE_HA, "international acre"),
        UnitDef("t", Dimension.MASS, 1.0, "metric tonne"),
        UnitDef("kg", Dimension.MASS, 0.001, "kilogram"),
        UnitDef("t/ha", Dimension.YIELD, 1.0, "tonnes per hectare"),
        UnitDef("kg/ha", Dimension.YIELD, 0.001, "kilograms per hectare"),
        UnitDef("t/acre", Dimension.YIELD, 1.0 / _ACRE_HA, "tonnes per acre"),
        UnitDef("mm", Dimension.LENGTH, 1.0, "millimetre (e.g. precipitation depth)"),
        UnitDef("m", Dimension.LENGTH, 1000.0, "metre"),
        UnitDef("degC", Dimension.TEMPERATURE, 1.0, "degree Celsius"),
        UnitDef("1", Dimension.DIMENSIONLESS, 1.0, "dimensionless ratio"),
        UnitDef("%", Dimension.DIMENSIONLESS, 0.01, "percent"),
    ]
}


class UnitError(ValueError):
    pass


def get_unit(symbol: str) -> UnitDef:
    try:
        return UNITS[symbol]
    except KeyError as exc:
        raise UnitError(f"Unknown unit {symbol!r}. Known units: {sorted(UNITS)}") from exc


def convert(value: float, from_unit: str, to_unit: str) -> float:
    src, dst = get_unit(from_unit), get_unit(to_unit)
    if src.dimension is not dst.dimension:
        raise UnitError(
            f"Cannot convert {from_unit} ({src.dimension}) to {to_unit} ({dst.dimension})"
        )
    return value * src.to_base / dst.to_base


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str

    def __post_init__(self) -> None:
        get_unit(self.unit)

    def to(self, unit: str) -> "Quantity":
        return Quantity(convert(self.value, self.unit, unit), unit)
