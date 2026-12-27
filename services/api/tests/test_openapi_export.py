import json
from pathlib import Path

import pytest

from app.cli import export_openapi, main

CONTRACT = "apps/web/src/lib/api/generated/openapi.json"


def test_export_needs_no_database_and_is_deterministic(tmp_path: Path) -> None:
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    export_openapi(first)
    assert main(["export-openapi", str(second)]) == 0
    assert first.read_bytes() == second.read_bytes()


def test_serialised_defaults_are_required_in_schema(tmp_path: Path) -> None:
    out = tmp_path / "openapi.json"
    export_openapi(out)
    schemas = json.loads(out.read_text())["components"]["schemas"]
    assert set(schemas["ResponseMeta"]["required"]) == {"request_id", "api_version", "generated_at"}
    assert "HTTPValidationError" not in schemas, "422 responses must use the error envelope"


def test_committed_contract_is_current(tmp_path: Path) -> None:
    candidates = [p / CONTRACT for p in Path(__file__).resolve().parents if (p / CONTRACT).exists()]
    if not candidates:
        pytest.skip("frontend contract not mounted (api container); `make openapi-check` covers it")
    committed = candidates[0]
    out = tmp_path / "openapi.json"
    export_openapi(out)
    assert out.read_text() == committed.read_text(), "run `make openapi`"
