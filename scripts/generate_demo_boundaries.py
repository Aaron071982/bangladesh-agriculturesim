"""Generate the synthetic DEMO boundary fixture used for local development and tests.

The output is a regular rectangular grid. It is deliberately NOT real Bangladesh geography and
must never be presented as such. Re-run to regenerate:

    python scripts/generate_demo_boundaries.py
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "services/api/app/etl/fixtures/demo"

# Grid origin/extent in degrees (EPSG:4326). Chosen only so a future map view has something to
# frame; the rectangles have no relationship to real administrative boundaries.
LON0, LAT0 = 88.5, 21.5
DIV_W, DIV_H = 2.0, 4.0

DIVISIONS = ["A", "B"]
DISTRICTS_PER_DIVISION = 2
UPAZILAS_PER_DISTRICT = 2


def rect(x0: float, y0: float, w: float, h: float) -> dict[str, object]:
    ring = [[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h], [x0, y0]]
    return {"type": "Polygon", "coordinates": [[[round(x, 6), round(y, 6)] for x, y in ring]]}


def fc(features: list[dict[str, object]]) -> dict[str, object]:
    return {"type": "FeatureCollection", "features": features}


def main() -> None:
    divisions, districts, upazilas = [], [], []
    for di, d in enumerate(DIVISIONS):
        dx = LON0 + di * DIV_W
        div_code = f"DEMO-{d}"
        divisions.append(
            {
                "type": "Feature",
                "properties": {"code": div_code, "name": f"DEMO Division {d}"},
                "geometry": rect(dx, LAT0, DIV_W, DIV_H),
            }
        )
        dist_h = DIV_H / DISTRICTS_PER_DIVISION
        for ki in range(DISTRICTS_PER_DIVISION):
            dist_code = f"{div_code}{ki + 1}"
            y = LAT0 + ki * dist_h
            districts.append(
                {
                    "type": "Feature",
                    "properties": {
                        "code": dist_code,
                        "name": f"DEMO District {d}{ki + 1}",
                        "parent": div_code,
                    },
                    "geometry": rect(dx, y, DIV_W, dist_h),
                }
            )
            up_w = DIV_W / UPAZILAS_PER_DISTRICT
            for ui in range(UPAZILAS_PER_DISTRICT):
                upazilas.append(
                    {
                        "type": "Feature",
                        "properties": {
                            "code": f"{dist_code}-{ui + 1}",
                            "name": f"DEMO Upazila {d}{ki + 1}-{ui + 1}",
                            "parent": dist_code,
                        },
                        "geometry": rect(dx + ui * up_w, y, up_w, dist_h),
                    }
                )

    OUT.mkdir(parents=True, exist_ok=True)
    for name, feats in (
        ("divisions", divisions),
        ("districts", districts),
        ("upazilas", upazilas),
    ):
        (OUT / f"{name}.geojson").write_text(json.dumps(fc(feats), indent=1) + "\n")
    print(f"Wrote {len(divisions)}/{len(districts)}/{len(upazilas)} features to {OUT}")


if __name__ == "__main__":
    main()
