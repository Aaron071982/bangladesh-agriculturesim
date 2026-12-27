import math
from datetime import date

import pytest
from pydantic import ValidationError

from bdtwin_models.model_card import ModelCard
from bdtwin_models.units import Quantity, UnitError, convert


def test_area_conversions() -> None:
    assert convert(1, "km2", "ha") == 100
    assert math.isclose(convert(1, "acre", "ha"), 0.40468564224)
    assert math.isclose(convert(convert(123.4, "acre", "ha"), "ha", "acre"), 123.4)


def test_yield_conversions() -> None:
    assert math.isclose(convert(1500, "kg/ha", "t/ha"), 1.5)
    assert math.isclose(convert(1, "t/acre", "t/ha"), 1 / 0.40468564224)


def test_cross_dimension_conversion_is_rejected() -> None:
    with pytest.raises(UnitError, match="Cannot convert"):
        convert(1, "ha", "t")


def test_unknown_unit_is_rejected() -> None:
    with pytest.raises(UnitError, match="Unknown unit"):
        Quantity(1.0, "maund")


def test_quantity_to() -> None:
    assert Quantity(2.0, "t").to("kg") == Quantity(2000.0, "kg")


def _card(**kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "model_id": "m",
        "version": "1",
        "algorithm": "seasonal_naive",
        "output_nature": "forecast",
        "target": {"name": "yield", "unit": "t/ha", "source_dataset_slug": "x"},
        "features": [{"name": "lag1", "unit": "t/ha", "source_dataset_slug": "x"}],
        "training_start": date(2000, 1, 1),
        "training_end": date(2015, 1, 1),
        "split_strategy": "expanding_window",
        "metrics": [{"name": "MAE", "value": 0.1, "unit": "t/ha", "evaluation_period": "2016-20"}],
        "uncertainty_method": "residual bootstrap",
        "limitations": ["illustrative"],
    }
    return base | kw


def test_model_card_requires_limitations() -> None:
    with pytest.raises(ValidationError):
        ModelCard.model_validate(_card(limitations=[]))


def test_causal_claims_require_evidence() -> None:
    with pytest.raises(ValidationError, match="causal"):
        ModelCard.model_validate(_card(supports_causal_claims=True))
    assert ModelCard.model_validate(_card()).supports_causal_claims is False
