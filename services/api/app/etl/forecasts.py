"""Load validated model cards and forecasts produced by `bdtwin_models` into PostgreSQL."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import AdminUnit, BoundaryVersion, Crop, Forecast, ModelVersion
from app.domain import AdminLevel, DataNature, ForecastHorizonType
from app.etl.fsutil import AcquisitionError, sha256_file


def _parse_date(val: str) -> date:
    return date.fromisoformat(val)


def ingest_forecasts_artifact(
    session: Session,
    *,
    artifact_path: Path,
    boundary_version_code: str = "cod-ab-bgd-v03",
) -> dict[str, Any]:
    """Validate and idempotently upsert ModelVersion and Forecast rows from a JSON artifact."""
    if not artifact_path.is_file():
        raise AcquisitionError(f"Forecasts artifact not found at {artifact_path}")

    artifact_sha = sha256_file(artifact_path)
    payload = json.loads(artifact_path.read_text(encoding="utf-8"))
    models_data = payload.get("models")
    if not isinstance(models_data, list) or not models_data:
        raise AcquisitionError("Forecasts artifact contains no models")

    bv = session.scalars(
        select(BoundaryVersion).where(BoundaryVersion.code == boundary_version_code)
    ).one_or_none()
    if bv is None:
        raise AcquisitionError(f"Unknown boundary version '{boundary_version_code}'")

    districts = session.scalars(
        select(AdminUnit).where(
            AdminUnit.boundary_version_id == bv.id,
            AdminUnit.level == AdminLevel.DISTRICT,
        )
    ).all()
    unit_by_code = {d.code: d for d in districts}
    crops_by_code = {c.code: c for c in session.scalars(select(Crop)).all()}

    models_loaded = 0
    forecasts_loaded = 0

    for m in models_data:
        crop = crops_by_code.get(m["crop_code"])
        if crop is None:
            raise AcquisitionError(f"Unknown crop_code '{m['crop_code']}' in forecast artifact")

        mv = session.scalars(
            select(ModelVersion).where(ModelVersion.slug == m["slug"])
        ).one_or_none()
        mv_fields: dict[str, Any] = {
            "name": m["name"],
            "algorithm": m["algorithm"],
            "target_variable": m["target_variable"],
            "target_unit": m["target_unit"],
            "crop_id": crop.id,
            "training_start": _parse_date(m["training_start"]),
            "training_end": _parse_date(m["training_end"]),
            "split_strategy": m["split_strategy"],
            "horizon_type": ForecastHorizonType(m["horizon_type"]),
            "seed": int(m["seed"]),
            "is_baseline": bool(m["is_baseline"]),
            "beats_baselines": bool(m["beats_baselines"]),
            "artifact_uri": str(artifact_path),
            "model_card": m["model_card"],
            "backtest_metrics": m["backtest_metrics"],
            "dataset_checksums": {
                **m["dataset_checksums"],
                "forecast_artifact_sha256": artifact_sha,
            },
            "is_active": True,
            "is_demo": False,
        }
        if mv is None:
            mv = ModelVersion(slug=m["slug"], **mv_fields)
            session.add(mv)
            session.flush()
        else:
            for k, v in mv_fields.items():
                setattr(mv, k, v)
            session.flush()
        models_loaded += 1

        rows: list[dict[str, Any]] = []
        for f in m["forecasts"]:
            unit = unit_by_code.get(f["admin_code"])
            if unit is None:
                raise AcquisitionError(f"Unknown district code '{f['admin_code']}' in forecasts")
            l95 = float(f["lower_95"])
            l80 = float(f["lower_80"])
            pt = float(f["point_estimate"])
            u80 = float(f["upper_80"])
            u95 = float(f["upper_95"])
            if not (l95 <= l80 <= pt <= u80 <= u95):
                raise AcquisitionError(
                    f"Uncertainty ordering violated for {m['slug']} {f['admin_code']} "
                    f"{f['period_label']}"
                )
            rows.append(
                {
                    "model_version_id": mv.id,
                    "admin_unit_id": unit.id,
                    "crop_id": crop.id,
                    "variable_code": f["variable_code"],
                    "unit": f["unit"],
                    "period_label": f["period_label"],
                    "period_start": _parse_date(f["period_start"]),
                    "period_end": _parse_date(f["period_end"]),
                    "horizon_type": ForecastHorizonType(f["horizon_type"]),
                    "data_nature": DataNature(f["data_nature"]),
                    "point_estimate": pt,
                    "lower_80": l80,
                    "upper_80": u80,
                    "lower_95": l95,
                    "upper_95": u95,
                    "actual_value": float(f["actual_value"])
                    if f.get("actual_value") is not None
                    else None,
                    "is_backtest": bool(f["is_backtest"]),
                    "is_pilot_district": bool(f["is_pilot_district"]),
                    "is_demo": False,
                }
            )
        chunk_size = 1000
        for i in range(0, len(rows), chunk_size):
            chunk = rows[i : i + chunk_size]
            stmt = pg_insert(Forecast).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_forecasts_key",
                set_={
                    "point_estimate": stmt.excluded.point_estimate,
                    "lower_80": stmt.excluded.lower_80,
                    "upper_80": stmt.excluded.upper_80,
                    "lower_95": stmt.excluded.lower_95,
                    "upper_95": stmt.excluded.upper_95,
                    "actual_value": stmt.excluded.actual_value,
                    "is_pilot_district": stmt.excluded.is_pilot_district,
                },
            )
            session.execute(stmt)
        forecasts_loaded += len(rows)

    session.flush()
    return {
        "models_loaded": models_loaded,
        "forecasts_loaded": forecasts_loaded,
        "artifact_sha256": artifact_sha,
    }
