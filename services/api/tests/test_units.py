"""Pure unit tests: logging, domain vocabularies, manifest validation, health check logic."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine

from app.config import AppEnv, Settings
from app.domain import AdminLevel
from app.etl.manifest import BoundaryManifest
from app.logging_config import JsonFormatter, request_id_var
from app.main import create_app
from app.services import health
from app.services.auth import tokens_match
from app.services.geography import _parse_box2d

from .conftest import DEMO_MANIFEST


def test_json_formatter_includes_request_id_and_extras() -> None:
    token = request_id_var.set("rid-1")
    try:
        record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        record.dataset = "demo"
        out = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert out["message"] == "hello world"
    assert out["request_id"] == "rid-1"
    assert out["dataset"] == "demo"
    assert out["level"] == "INFO"


def test_admin_level_hierarchy() -> None:
    assert AdminLevel.DIVISION.parent_level is None
    assert AdminLevel.DISTRICT.parent_level is AdminLevel.DIVISION
    assert AdminLevel.UPAZILA.parent_level is AdminLevel.DISTRICT
    assert AdminLevel.UPAZILA.child_level is None


def test_cors_origins_parsed(unit_settings: Settings) -> None:
    s = Settings(database_url=str(unit_settings.database_url), CORS_ORIGINS="http://a, http://b ,")
    assert s.cors_origins == ["http://a", "http://b"]


def _manifest_dict() -> dict[str, object]:
    data: dict[str, object] = json.loads(DEMO_MANIFEST.read_text())
    return data


def test_demo_manifest_is_valid_and_resolves_paths() -> None:
    m = BoundaryManifest.load(DEMO_MANIFEST)
    assert m.is_demo is True
    assert m.code_system.value == "demo"
    assert [layer.level for layer in m.layers] == list(AdminLevel)
    assert all(layer.path.is_absolute() and layer.path.is_file() for layer in m.layers)


def test_manifest_reserves_demo_code_system() -> None:
    data = _manifest_dict()
    data["is_demo"] = False
    data["code_system"] = "demo"
    with pytest.raises(ValidationError, match="reserved"):
        BoundaryManifest.model_validate(data)


def test_manifest_verified_license_requires_evidence() -> None:
    data = _manifest_dict()
    data["dataset"]["license_status"] = "verified"  # type: ignore[index]
    with pytest.raises(ValidationError, match="license_verified_by"):
        BoundaryManifest.model_validate(data)


def test_manifest_rejects_layer_gaps() -> None:
    data = _manifest_dict()
    layers = data["layers"]
    assert isinstance(layers, list)
    data["layers"] = [layers[0], layers[2]]
    with pytest.raises(ValidationError, match="top-down"):
        BoundaryManifest.model_validate(data)


def test_manifest_requires_parent_field_below_division() -> None:
    data = _manifest_dict()
    layers = data["layers"]
    assert isinstance(layers, list)
    del layers[1]["parent_code_field"]
    with pytest.raises(ValidationError, match="parent_code_field"):
        BoundaryManifest.model_validate(data)


def test_manifest_rejects_unknown_fields(tmp_path: Path) -> None:
    data = _manifest_dict()
    data["unexpected"] = 1
    with pytest.raises(ValidationError):
        BoundaryManifest.model_validate(data)


def test_readiness_reports_unreachable_database(unit_settings: Settings) -> None:
    engine = create_engine(
        "postgresql+psycopg://x:y@127.0.0.1:1/none", connect_args={"connect_timeout": 1}
    )
    result = health.readiness(engine, unit_settings)
    assert result.status == "not_ready"
    by_name = {c.name: c for c in result.checks}
    assert by_name["database"].status == "error"
    assert by_name["redis"].status == "not_configured"
    assert by_name["object_storage"].status == "not_configured"
    assert by_name["data_volume"].status == "not_configured"


def test_readiness_reports_missing_configured_data_volume(
    unit_settings: Settings, tmp_path: Path
) -> None:
    missing = tmp_path / "not-the-external-disk"
    s = unit_settings.model_copy(
        update={
            "data_volume_uuid": "EEE2F25F-3236-361A-B097-6FFF7AF72E97",
            "data_root": missing,
        }
    )
    check = health.check_data_volume(s)
    assert check.status == "error"
    assert check.detail
    assert not missing.exists()


def test_readiness_reports_unreachable_redis(unit_settings: Settings) -> None:
    s = unit_settings.model_copy(update={"redis_url": "redis://127.0.0.1:1/0"})
    check = health.check_redis(s)
    assert check.status == "error"
    assert check.detail


def test_alembic_head_is_resolvable() -> None:
    assert health.alembic_head_revision()


def test_readiness_hides_internals_outside_local_envs(unit_settings: Settings) -> None:
    prod = unit_settings.model_copy(
        update={"app_env": AppEnv.PRODUCTION, "redis_url": "redis://127.0.0.1:1/0"}
    )
    check = health.check_redis(prod)
    assert check.status == "error"
    assert check.detail == "unavailable"


def test_api_docs_disabled_in_production(unit_settings: Settings) -> None:
    prod = unit_settings.model_copy(update={"app_env": AppEnv.PRODUCTION})
    with TestClient(create_app(prod)) as c:
        assert c.get("/api/docs").status_code == 404
        assert c.get("/api/v1/openapi.json").status_code == 404
        assert c.get("/api/v1/health/live").status_code == 200


def test_cors_allows_only_configured_origins_and_get(unit_settings: Settings) -> None:
    s = unit_settings.model_copy(update={"cors_origins_raw": "http://allowed.example"})
    with TestClient(create_app(s)) as c:
        ok = c.options(
            "/api/v1/health/live",
            headers={"Origin": "http://allowed.example", "Access-Control-Request-Method": "GET"},
        )
        assert ok.headers.get("access-control-allow-origin") == "http://allowed.example"
        post = c.options(
            "/api/v1/health/live",
            headers={"Origin": "http://allowed.example", "Access-Control-Request-Method": "POST"},
        )
        assert post.status_code == 400
        evil = c.get("/api/v1/health/live", headers={"Origin": "http://evil.example"})
        assert "access-control-allow-origin" not in evil.headers


def test_box2d_parser_round_trips_extent() -> None:
    assert _parse_box2d("BOX(88.0 20.5,92.6 26.638)") == [88.0, 20.5, 92.6, 26.638]
    assert _parse_box2d("box(-1.5e1 0,1 2)") == [-15.0, 0.0, 1.0, 2.0]
    assert _parse_box2d(None) is None
    assert _parse_box2d("POLYGON((0 0,1 0,1 1,0 1,0 0))") is None


def test_internal_token_compare_is_equality_only() -> None:
    assert tokens_match("local-dev-token", "local-dev-token") is True
    assert tokens_match("local-dev-token", "other") is False
    assert tokens_match("", "local-dev-token") is False
