"""Command-line entry point to run deterministic Boro rice forecasting from a panel JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from bdtwin_models.forecasting import SEED, run_boro_forecast_suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bdtwin-models")
    parser.add_argument("panel", type=Path, help="Path to rice_climate_panel_v1.json")
    parser.add_argument("output", type=Path, help="Output path for forecasts JSON artifact")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)

    panel = json.loads(args.panel.read_text(encoding="utf-8"))
    result = run_boro_forecast_suite(panel, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    summary = [
        {
            "slug": m["slug"],
            "target": m["target_variable"],
            "is_baseline": m["is_baseline"],
            "beats_baselines": m["beats_baselines"],
            "overall": m["backtest_metrics"]["overall"],
            "n_forecasts": len(m["forecasts"]),
        }
        for m in result["models"]
    ]
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
