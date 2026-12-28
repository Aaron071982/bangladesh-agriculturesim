"""CLI entry points for Phase 4 (price forecasting) and Phase 5 (FAO-56 water/drought)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bdtwin_models.economics import PRICE_SEED, run_rice_price_forecast_suite
from bdtwin_models.water import (
    DEFAULT_IRRIGATION_EFFICIENCY,
    HEAT_STRESS_THRESHOLD_C,
    compute_district_water_and_drought,
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_water_cli(
    *,
    nasa_dir: Path,
    centroids_csv: Path,
    rice_panel_json: Path,
    output_json: Path,
) -> dict[str, Any]:
    """Compute 30-yr FAO-56 water balance, irrigation demand, and SPI-3/SPEI-3 for 64 districts."""
    panel = json.loads(rice_panel_json.read_text(encoding="utf-8"))
    area_by_district: dict[str, dict[tuple[str, str], float | None]] = defaultdict(dict)
    for row in panel.get("rice", []):
        area_by_district[str(row["admin_code"])][
            (str(row["crop_code"]), str(row["period_label"]))
        ] = float(row["area_ha"]) if row.get("area_ha") is not None else None

    centroids: list[tuple[str, str, float, float]] = []
    for line in centroids_csv.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        code, name, lat_s, lon_s = line.strip().split(",", 3)
        centroids.append((code.strip(), name.strip(), float(lat_s), float(lon_s)))

    monthly_all: list[dict[str, Any]] = []
    seasonal_all: list[dict[str, Any]] = []
    for code, _name, lat, _lon in sorted(centroids):
        payload = json.loads((nasa_dir / f"{code}.json").read_text(encoding="utf-8"))
        params = payload["properties"]["parameter"]
        monthly_recs, seasonal_recs = compute_district_water_and_drought(
            admin_code=code,
            latitude_deg=lat,
            monthly_nasa_params=params,
            harvested_area_by_crop_year=area_by_district.get(code, {}),
            irrigation_efficiency=DEFAULT_IRRIGATION_EFFICIENCY,
        )
        monthly_all.extend(monthly_recs)
        seasonal_all.extend(seasonal_recs)

    sums_file = nasa_dir.parent / "SHA256SUMS"
    checksums = {
        "nasa-power-30yr-1996-2025": _sha256_file(sums_file) if sums_file.exists() else "",
        "rice-climate-panel-v1": _sha256_file(rice_panel_json),
    }

    result: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "baseline_period": "1996-2025",
        "irrigation_efficiency": DEFAULT_IRRIGATION_EFFICIENCY,
        "heat_stress_threshold_c": HEAT_STRESS_THRESHOLD_C,
        "district_count": len(centroids),
        "dataset_checksums": checksums,
        "monthly_drought_records": monthly_all,
        "seasonal_irrigation_records": seasonal_all,
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result) + "\n", encoding="utf-8")
    return {
        "district_count": len(centroids),
        "monthly_drought_records": len(monthly_all),
        "seasonal_irrigation_records": len(seasonal_all),
        "output": str(output_json),
    }


def run_price_forecast_cli(
    *,
    wfp_csv: Path,
    output_json: Path,
    seed: int = PRICE_SEED,
) -> dict[str, Any]:
    """Aggregate WFP national monthly coarse rice retail prices and run MKT-03 forecasts."""
    buckets: dict[tuple[int, int], list[float]] = defaultdict(list)
    markets_seen: dict[tuple[int, int], set[str]] = defaultdict(set)
    districts_seen: set[str] = set()

    with wfp_csv.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if (
                row.get("commodity") != "Rice (coarse)"
                or row.get("pricetype") != "Retail"
                or row.get("currency") != "BDT"
            ):
                continue
            raw_price = row.get("price")
            raw_date = row.get("date", "")
            if not raw_price or len(raw_date) < 7:
                continue
            try:
                price_val = float(raw_price)
                yr = int(raw_date[:4])
                mo = int(raw_date[5:7])
            except ValueError:
                continue
            if price_val <= 0:
                continue
            unit = (row.get("unit") or "").strip().upper()
            if unit == "100 KG":
                price_val /= 100.0
            elif unit != "KG":
                continue
            buckets[(yr, mo)].append(price_val)
            markets_seen[(yr, mo)].add(row.get("market", ""))
            if row.get("admin2"):
                districts_seen.add(row["admin2"])

    monthly_series: list[dict[str, Any]] = []
    for yr, mo in sorted(buckets.keys()):
        vals = buckets[(yr, mo)]
        monthly_series.append(
            {
                "period_label": f"{yr:04d}-{mo:02d}",
                "year": yr,
                "month": mo,
                "value": round(sum(vals) / len(vals), 2),
                "market_count": len(markets_seen[(yr, mo)]),
            }
        )

    sha = _sha256_file(wfp_csv)
    suite = run_rice_price_forecast_suite(
        monthly_series,
        dataset_checksums={"wfp-food-prices-bgd": sha},
        seed=seed,
    )
    result: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "commodity_code": "rice_coarse",
        "commodity_name": "Rice (coarse)",
        "price_stage": "retail",
        "unit": "BDT/kg",
        "dataset_checksums": {"wfp-food-prices-bgd": sha},
        "series_metadata": {
            "n_months": len(monthly_series),
            "first_period": monthly_series[0]["period_label"] if monthly_series else None,
            "last_period": monthly_series[-1]["period_label"] if monthly_series else None,
            "reporting_district_count": len(districts_seen),
            "missing_district_note": (
                "Patuakhali (BD1078) has no WFP market observations and remains NULL."
            ),
        },
        "history": monthly_series[-60:],
        "models": suite["models"],
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return {
        "n_months": len(monthly_series),
        "models": [
            {
                "slug": m["slug"],
                "beats_baselines": m["beats_baselines"],
                "overall": m["backtest_metrics"]["overall"],
                "n_forecasts": len(m["forecasts"]),
            }
            for m in suite["models"]
        ],
        "output": str(output_json),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bdtwin-phase45")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_water = sub.add_parser("water")
    p_water.add_argument("--nasa-dir", type=Path, required=True)
    p_water.add_argument("--centroids", type=Path, required=True)
    p_water.add_argument("--rice-panel", type=Path, required=True)
    p_water.add_argument("--output", type=Path, required=True)

    p_price = sub.add_parser("price-forecasts")
    p_price.add_argument("--wfp-csv", type=Path, required=True)
    p_price.add_argument("--output", type=Path, required=True)
    p_price.add_argument("--seed", type=int, default=PRICE_SEED)

    args = parser.parse_args(argv)
    if args.cmd == "water":
        summary = run_water_cli(
            nasa_dir=args.nasa_dir,
            centroids_csv=args.centroids,
            rice_panel_json=args.rice_panel,
            output_json=args.output,
        )
    else:
        summary = run_price_forecast_cli(
            wfp_csv=args.wfp_csv,
            output_json=args.output,
            seed=args.seed,
        )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
