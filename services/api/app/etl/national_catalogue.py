"""Versioned national Copernicus GLO-30 catalogue snapshot (metadata only).

Preserves the pilot-era ``catalogue/products.json``. Writes a separate national
inventory file. No product bytes are downloaded.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.etl.copernicus import PRODUCT_TYPE, copernicus_root
from app.etl.dem_source import EXPECTED_PRODUCTS, official_dem_filename
from app.etl.fsutil import AcquisitionError
from app.etl.terrain_config import N20_E092_PRODUCT

NATIONAL_CATALOGUE_NAME = "national_inventory_2024_1.json"
NATIONAL_CATALOGUE_SCHEMA = "bdtwin.national_dem_catalogue.v1"
PILOT_CATALOGUE_NAME = "products.json"

# Land-intersecting cells from PostGIS ∩ COD-AB (docs/NATIONAL_TERRAIN_RESEARCH.md).
LAND_GRID_IDS: tuple[str, ...] = (
    "N20_E092",
    "N21_E089",
    "N21_E090",
    "N21_E091",
    "N21_E092",
    "N22_E088",
    "N22_E089",
    "N22_E090",
    "N22_E091",
    "N22_E092",
    "N23_E088",
    "N23_E089",
    "N23_E090",
    "N23_E091",
    "N23_E092",
    "N24_E088",
    "N24_E089",
    "N24_E090",
    "N24_E091",
    "N24_E092",
    "N25_E088",
    "N25_E089",
    "N25_E090",
    "N25_E091",
    "N25_E092",
    "N26_E088",
    "N26_E089",
)

# Full MD5 + product id + ContentLength from the 30-31 Oct 2026 CDSE catalogue walk
# recorded in docs/NATIONAL_TERRAIN_RESEARCH.md (complete digests).
CATALOGUE_ROWS: dict[str, dict[str, Any]] = {
    "N20_E087": {
        "product_id": "b14504bc-16cc-4cf8-83fa-09b91cc0a498",
        "content_length": 108980066,
        "md5": "4f52f640c105d5047cd3bf0ec5085262",
        "note": "buffer_edge_no_land",
    },
    "N20_E092": {
        "product_id": "a5862ed5-2d5b-4b6a-bb80-b0520473c012",
        "content_length": 110100654,
        "md5": "a5194f2d78c9796d921abf9320b83c6d",
        "blake3": "a790a3a114bd74d959595282c7362864caad9defe8ddfd561d056370d800dc62",
        "land_km2": 192.524,
        "note": "land",
    },
    "N21_E087": {
        "product_id": "4f299182-6da3-41a9-ba1a-3921ce57d0ae",
        "content_length": 109276197,
        "md5": "315af8f8605bdab1d39db8698f3ee09f",
        "note": "buffer_edge_no_land",
    },
    "N21_E088": {
        "product_id": "8557aa4d-0b45-44a7-a7eb-73cbd1b175f4",
        "content_length": 109521703,
        "md5": "e39b800972c0128e809078d575a50919",
        "note": "catalogue_no_land",
    },
    "N21_E089": {
        "product_id": "3e22bde1-ba24-4134-803f-72fcaf104c10",
        "content_length": 109369217,
        "md5": "478dab0b73757ab732430ae98a5e12bc",
        "land_km2": 2915.799,
        "note": "land",
    },
    "N21_E090": {
        "product_id": "cd03c787-bc86-4f50-8872-f6f723e1803d",
        "content_length": 109186572,
        "md5": "6b8b081184e9f304a5e77007b1d2725c",
        "land_km2": 1618.846,
        "note": "land",
    },
    "N21_E091": {
        "product_id": "ee7fb89d-bcf7-4ec3-8c6a-4d55ed72bd96",
        "content_length": 109274676,
        "md5": "d581196ee3dd453de75ceedab40bdd0d",
        "land_km2": 858.744,
        "note": "land",
    },
    "N21_E092": {
        "product_id": "09ba43b6-06c3-4145-b3ee-18d4ff5e4e89",
        "content_length": 110622515,
        "md5": "585e88eb2979b76702bd1d1ad30924c6",
        "land_km2": 5026.495,
        "note": "land_acquired",
    },
    "N22_E087": {
        "product_id": "58a195d7-989c-4652-b929-1beff133b016",
        "content_length": 109385881,
        "md5": "6d098615febd28add985956ca4e20174",
        "note": "buffer_edge_no_land",
    },
    "N22_E088": {
        "product_id": "6ae7dbed-2b59-4ed2-972a-4db2e685ce81",
        "content_length": 110005621,
        "md5": "a42ed92d14c4c4c0b006398d0cd2b5d1",
        "land_km2": 420.110,
        "note": "land",
    },
    "N22_E089": {
        "product_id": "93b78521-b039-4384-ad2c-356acbd5fbed",
        "content_length": 110871252,
        "md5": "384919e55ad44b8b9146d65bf54f55d4",
        "land_km2": 11215.389,
        "note": "land",
    },
    "N22_E090": {
        "product_id": "4998fccf-bb73-4156-9a0f-e4037cb0397c",
        "content_length": 110056493,
        "md5": "c784498ff7a04a7816e4a30bec2362ac",
        "land_km2": 11327.079,
        "note": "land",
    },
    "N22_E091": {
        "product_id": "d377fb2a-6d31-4208-b879-b37f1b65c5c0",
        "content_length": 109728260,
        "md5": "d79f827296aa20e4015bf12b1570e257",
        "land_km2": 7694.323,
        "note": "land",
    },
    "N22_E092": {
        "product_id": "463710d2-2564-47d3-9faa-a4ca67ee4856",
        "content_length": 110556664,
        "md5": "d489603faf259fff8c543a2e35bb78cd",
        "land_km2": 6025.467,
        "note": "land_acquired",
    },
    "N23_E087": {
        "product_id": "80892b0a-b8fa-43d9-a70e-64809e599782",
        "content_length": 109367053,
        "md5": "2380c3a612dfd1ae0869adf6b2b0ff04",
        "note": "buffer_edge_no_land",
    },
    "N23_E088": {
        "product_id": "d8c82815-e699-4265-9ef4-9e48040ed661",
        "content_length": 109611944,
        "md5": "80d43d51977378ddcd9dcf305024087a",
        "land_km2": 3058.691,
        "note": "land",
    },
    "N23_E089": {
        "product_id": "3e107b0d-9d89-486f-b102-6e4204ede15a",
        "content_length": 109601405,
        "md5": "313c2a03fd671f59506b086d8be77482",
        "land_km2": 11312.237,
        "note": "land",
    },
    "N23_E090": {
        "product_id": "201fd89c-7b3b-45cd-9fad-b00b63e2b01b",
        "content_length": 110092073,
        "md5": "2878123e119623f8805ac2dde5d7d399",
        "land_km2": 11312.237,
        "note": "land",
    },
    "N23_E091": {
        "product_id": "e2c7de3c-2c55-4b04-b432-53ff2624ce10",
        "content_length": 109467743,
        "md5": "bea94ea7948b4e1d9def2c98ca4dcaa5",
        "land_km2": 4519.374,
        "note": "land",
    },
    "N23_E092": {
        "product_id": "9c89efb5-e88f-47a4-a329-39001f99eb27",
        "content_length": 110281649,
        "md5": "7af153c1edc84e8e8c7ee2a42d22e49b",
        "land_km2": 2704.804,
        "note": "land",
    },
    "N24_E087": {
        "product_id": "8c7c97a2-5d86-4ef7-a2f2-863b65e691b3",
        "content_length": 109328862,
        "md5": "2d1c81023422a1de9212fd5a3eb5d1a4",
        "note": "buffer_edge_no_land",
    },
    "N24_E088": {
        "product_id": "2cc97d7a-40f0-4fe6-b99d-4febd6848630",
        "content_length": 109724437,
        "md5": "bf178c413d13bbfa3c6d934596ddd7b4",
        "land_km2": 7160.990,
        "note": "land",
    },
    "N24_E089": {
        "product_id": "5780c219-d58c-41e8-a185-01292757ade6",
        "content_length": 109908234,
        "md5": "ecc842a8d97e1545d62052816263fae4",
        "land_km2": 11226.611,
        "note": "land",
    },
    "N24_E090": {
        "product_id": "51e6b4ee-db61-4d2f-b165-eb793fd33e1a",
        "content_length": 109780701,
        "md5": "2b45d8b2c53364509348756f37a3d136",
        "land_km2": 11226.611,
        "note": "land",
    },
    "N24_E091": {
        "product_id": "9142beed-9e41-4def-833c-ec7076a229bc",
        "content_length": 109797111,
        "md5": "dd1231a71faa8bb0d2417fd7084cc793",
        "land_km2": 10083.588,
        "note": "land",
    },
    "N24_E092": {
        "product_id": "acfa73bd-e015-49aa-9977-d10a6a55e9e9",
        "content_length": 109708888,
        "md5": "29fdd46004348e50c2771753c4b201a5",
        "land_km2": 1897.116,
        "note": "land",
    },
    "N25_E087": {
        "product_id": "21032fb4-ae41-441d-b1b4-dc082c762fc3",
        "content_length": 109634641,
        "md5": "bfe91db6d0c8cd75ab2bc186f5ab801c",
        "note": "buffer_edge_no_land",
    },
    "N25_E088": {
        "product_id": "d62d177d-d7d6-4e9a-a455-40779e1c0717",
        "content_length": 109513611,
        "md5": "1c36d782d3f9cc4bde53ba6f8e1b3fcb",
        "land_km2": 5483.248,
        "note": "land",
    },
    "N25_E089": {
        "product_id": "2dc994a1-f503-4691-b521-aab1c0da7652",
        "content_length": 110008190,
        "md5": "9ca4e086ee66829b99c45af2c9a46362",
        "land_km2": 9914.287,
        "note": "land",
    },
    "N25_E090": {
        "product_id": "5a2ec45f-6982-4835-a1fc-9717ecb110d5",
        "content_length": 109596872,
        "md5": "750900bc97a597acbfcc8d80fcae2be8",
        "land_km2": 2076.532,
        "note": "land",
    },
    "N25_E091": {
        "product_id": "8c0c261f-5e2e-4355-b1f1-3e26d09055f8",
        "content_length": 109683865,
        "md5": "cf420415e5b2d820ff68aa9d73ee4a36",
        "land_km2": 1909.701,
        "note": "land",
    },
    "N25_E092": {
        "product_id": "63724dbd-33d5-4268-addb-c2d1d39deaa6",
        "content_length": 109515987,
        "md5": "94ab80183fa9b7fe5bda063cfc3a1dc9",
        "land_km2": 538.302,
        "note": "land",
    },
    "N26_E087": {
        "product_id": "9b158f75-9074-424a-996d-31d73499f3db",
        "content_length": 109675656,
        "md5": "7202644b335cf73f09a2079b515b57c6",
        "note": "buffer_edge_no_land",
    },
    "N26_E088": {
        "product_id": "88ff4243-0d70-40a8-831f-d97e6f9e8e18",
        "content_length": 109611092,
        "md5": "dfa7d0c28dbad9a3947c30aeae8aec39",
        "land_km2": 3122.404,
        "note": "land",
    },
    "N26_E089": {
        "product_id": "0b74c285-ca0f-424e-b623-79d321d863d7",
        "content_length": 110112985,
        "md5": "8596af4dd17013fc451fd3818007e9c0",
        "land_km2": 1120.583,
        "note": "land",
    },
    "N26_E090": {
        "product_id": "58ff93cc-9dd7-492b-aad0-45ffd25ab644",
        "content_length": 110205153,
        "md5": "ce05b28d0304b342042612d087a8389b",
        "note": "catalogue_no_land",
    },
    "N26_E091": {
        "product_id": "6e2c5a74-33bf-439e-8c89-89c7fa8984b4",
        "content_length": 109999085,
        "md5": "bc204c0e86ffd6cac11ea2d49bc11453",
        "note": "catalogue_no_land",
    },
    "N26_E092": {
        "product_id": "41f2203f-1a5b-4f52-b3d0-643070f70214",
        "content_length": 109833575,
        "md5": "fdb8455de996c01166b58b488fe6197a",
        "note": "catalogue_no_land",
    },
}


def national_catalogue_path(data_root: Path) -> Path:
    return copernicus_root(data_root) / "catalogue" / NATIONAL_CATALOGUE_NAME


def pilot_catalogue_path(data_root: Path) -> Path:
    return copernicus_root(data_root) / "catalogue" / PILOT_CATALOGUE_NAME


def build_national_catalogue_document() -> dict[str, Any]:
    cells: list[dict[str, Any]] = []
    for grid_id, row in sorted(CATALOGUE_ROWS.items()):
        acquired = grid_id in EXPECTED_PRODUCTS
        land = grid_id in LAND_GRID_IDS
        status = "complete_catalogue"
        missing: list[str] = []
        if "blake3" not in row and grid_id == "N20_E092":
            missing.append("blake3")
        if not land and row.get("note") in {"buffer_edge_no_land", "catalogue_no_land"}:
            status = "complete_catalogue_non_land"
        cell: dict[str, Any] = {
            "grid_id": grid_id,
            "product_id": row["product_id"],
            "edition": "2024_1",
            "product_type": PRODUCT_TYPE,
            "dataset": "COP-DEM_GLO-30-DGED",
            "content_length": row["content_length"],
            "checksums": {
                "md5": row["md5"],
                "blake3": row.get("blake3"),
            },
            "land_intersecting_bangladesh": land,
            "land_km2": row.get("land_km2"),
            "acquired_on_disk": acquired,
            "geotiff_sha256": EXPECTED_PRODUCTS[grid_id]["sha256"] if acquired else None,
            "dem_tif": EXPECTED_PRODUCTS[grid_id]["dem_tif"]
            if acquired
            else official_dem_filename(grid_id),
            "metadata_status": status,
            "missing_fields": missing,
            "note": row.get("note"),
            "sources": [
                "docs/NATIONAL_TERRAIN_RESEARCH.md (CDSE catalogue walk 2026-10-31)",
                "PostGIS COD-AB land intersection 2026-10-30",
            ],
        }
        if grid_id == "N20_E092":
            cell["districts"] = N20_E092_PRODUCT["districts"]
            cell["live_product_verified_at"] = "2026-10-31T04:12:00Z"
            cell["sources"].append("CDSE Products(id) live check 2026-10-31")
        cells.append(cell)

    land_cells = [c for c in cells if c["land_intersecting_bangladesh"]]
    return {
        "schema": NATIONAL_CATALOGUE_SCHEMA,
        "generated_at": datetime.now(UTC).isoformat(),
        "edition": "2024_1",
        "product_type": PRODUCT_TYPE,
        "dataset": "COP-DEM_GLO-30-DGED",
        "horizontal_crs": "EPSG:4326",
        "vertical_datum": "EGM2008 (EPSG:3855)",
        "licence": "COP-DEM-GLO-30-F",
        "pilot_catalogue_preserved_as": PILOT_CATALOGUE_NAME,
        "land_cell_count": len(land_cells),
        "catalogue_cell_count": len(cells),
        "acquired_grid_ids": sorted(EXPECTED_PRODUCTS),
        "missing_land_grid_ids": sorted(g for g in LAND_GRID_IDS if g not in EXPECTED_PRODUCTS),
        "retrieval": {
            "catalogue_walk_completed_at": "2026-10-31T03:51:33Z",
            "odata_count": 304,
            "latest_edition_cells_in_buffered_bbox": 38,
            "method": "enumerate_catalogue + $count confirmation; no $value download",
            "authoritative_doc": "docs/NATIONAL_TERRAIN_RESEARCH.md",
        },
        "cells": cells,
    }


def validate_national_catalogue(document: dict[str, Any]) -> None:
    if document.get("schema") != NATIONAL_CATALOGUE_SCHEMA:
        raise AcquisitionError("national catalogue schema mismatch")
    cells = document.get("cells")
    if not isinstance(cells, list) or not cells:
        raise AcquisitionError("national catalogue has no cells")
    land = [c for c in cells if c.get("land_intersecting_bangladesh")]
    if len(land) != 27:
        raise AcquisitionError(f"expected 27 land cells, found {len(land)}")
    for cell in land:
        if not cell.get("product_id") or not (cell.get("checksums") or {}).get("md5"):
            raise AcquisitionError(f"land cell {cell.get('grid_id')} missing product_id or md5")
        if cell.get("content_length") in (None, 0):
            raise AcquisitionError(f"land cell {cell.get('grid_id')} missing content_length")


def write_national_catalogue(data_root: Path, *, overwrite: bool = False) -> Path:
    """Write the national inventory beside the preserved pilot catalogue."""
    dest = national_catalogue_path(data_root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    pilot = pilot_catalogue_path(data_root)
    if dest.exists() and not overwrite:
        raise AcquisitionError(
            f"{dest} already exists; pass overwrite=True to replace the national snapshot only"
        )
    if not pilot.exists():
        # Do not invent the pilot file; warn via metadata only.
        pass
    document = build_national_catalogue_document()
    validate_national_catalogue(document)
    document["pilot_catalogue_present"] = pilot.is_file()
    dest.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return dest


def load_national_catalogue(data_root: Path) -> dict[str, Any]:
    path = national_catalogue_path(data_root)
    if not path.is_file():
        raise AcquisitionError(f"national catalogue missing: {path}")
    document = dict(json.loads(path.read_text(encoding="utf-8")))
    validate_national_catalogue(document)
    return document


def cell_record(data_root: Path, grid_id: str) -> dict[str, Any]:
    document = load_national_catalogue(data_root)
    for cell in document["cells"]:
        if cell.get("grid_id") == grid_id:
            return dict(cell)
    raise AcquisitionError(f"{grid_id} not found in national catalogue")
