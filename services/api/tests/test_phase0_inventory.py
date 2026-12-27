"""Structural validation tests for Phase 0 research intake artifacts (PROV-08, PROV-09, CROP-02)."""

import json
from pathlib import Path

import pytest

INVENTORY_REL = "data/manifests/phase0_source_inventory.json"
CROSSWALK_REL = "data/manifests/prov08_district_crosswalk.json"

REQUIRED_MODULES = {"M01", "M02", "M03", "M04", "M05", "M06", "M07", "M08", "M09"}
ALLOWED_NATURES = {"observed", "estimated", "forecast", "scenario", "reference"}


def _repo_file(rel: str) -> Path:
    candidates = [p / rel for p in Path(__file__).resolve().parents if (p / rel).is_file()]
    if not candidates:
        pytest.skip(f"{rel} not mounted inside api container; covered by host & CI runs")
    return candidates[0]


def test_phase0_source_inventory_covers_modules_and_contract_fields() -> None:
    doc = json.loads(_repo_file(INVENTORY_REL).read_text(encoding="utf-8"))

    sources = doc["sources"]
    assert len(sources) >= 12
    covered_modules: set[str] = set()
    seen_ids: set[str] = set()

    for src in sources:
        sid = src["source_id"]
        assert sid not in seen_ids, f"Duplicate source_id: {sid}"
        seen_ids.add(sid)
        assert src["name"].strip()
        assert src["publisher"].strip()
        assert src["source_url"].startswith("https://")
        assert src["license_name"].strip()
        assert src["data_nature"] in ALLOWED_NATURES
        assert src["geographic_coverage"].strip()
        assert src["spatial_resolution"].strip()
        assert src["temporal_coverage"].strip()
        assert src["limitations"].strip()
        covered_modules.update(src["modules"])

    assert REQUIRED_MODULES.issubset(covered_modules)


def test_crop02_pilot_decision_has_contrasting_districts() -> None:
    doc = json.loads(_repo_file(INVENTORY_REL).read_text(encoding="utf-8"))
    pilot = doc["pilot_decision_crop02"]
    assert pilot["requirement_id"] == "CROP-02"
    assert pilot["pilot_crop"]["code"] == "rice_boro"
    districts = pilot["pilot_districts"]
    assert 2 <= len(districts) <= 4
    pcodes = {d["pcode"] for d in districts}
    assert len(pcodes) == len(districts)
    assert {"BD5064", "BD6090", "BD4087"}.issubset(pcodes)
    for d in districts:
        assert d["boro_seasons_verified"] >= 9
        lo, hi = d["boro_yield_range_t_ha"]
        assert 0 < lo < hi < 10


def test_prov08_crosswalk_covers_eight_divisions_and_required_aliases() -> None:
    doc = json.loads(_repo_file(CROSSWALK_REL).read_text(encoding="utf-8"))
    assert doc["requirement_id"] == "PROV-08"
    assert doc["target_boundary_version"] == "cod-ab-bgd-v03"
    assert len(doc["division_crosswalk"]) == 8
    div_codes = {d["pcode"] for d in doc["division_crosswalk"]}
    assert div_codes == {"BD10", "BD20", "BD30", "BD40", "BD45", "BD50", "BD55", "BD60"}

    aliases_by_pcode = {
        row["pcode"]: row["external_variants"] for row in doc["district_spelling_aliases_required"]
    }
    assert "Chapainawabganj" in aliases_by_pcode["BD5070"]
    assert "Jhalakathi" in aliases_by_pcode["BD1042"]
    assert (
        doc["dataset_join_audit"]["m02-mendeley-rice-district-panel"]["matched_after_aliases"] == 64
    )
