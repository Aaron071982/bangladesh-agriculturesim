"""Envelope, error-format and middleware behaviour. No database required."""

from fastapi.testclient import TestClient

from app.main import create_app


def _assert_error(body: dict[str, object], code: str) -> dict[str, object]:
    assert set(body) == {"error"}
    err = body["error"]
    assert isinstance(err, dict)
    assert err["code"] == code
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["details"], list)
    assert err["request_id"]
    return err


def test_liveness_envelope(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/health/live")
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["service"] == "bdtwin-api"
    assert body["meta"]["api_version"] == "v1"
    assert body["meta"]["request_id"] == r.headers["x-request-id"]


def test_unknown_route_uses_error_envelope(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    _assert_error(r.json(), "not_found")


def test_method_not_allowed_uses_error_envelope(unit_client: TestClient) -> None:
    r = unit_client.post("/api/v1/health/live")
    assert r.status_code == 405
    _assert_error(r.json(), "method_not_allowed")


def test_invalid_enum_query_is_rejected(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/admin-units", params={"level": "province"})
    assert r.status_code == 422
    err = _assert_error(r.json(), "validation_error")
    details = err["details"]
    assert isinstance(details, list)
    assert details[0]["field"] == "query.level"


def test_out_of_range_pagination_is_rejected(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/datasets", params={"limit": 0})
    assert r.status_code == 422
    _assert_error(r.json(), "validation_error")


def test_malformed_code_path_is_rejected(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/admin-units/bad%20code;drop")
    assert r.status_code == 422
    _assert_error(r.json(), "validation_error")


def test_client_request_id_is_propagated(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/health/live", headers={"x-request-id": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"
    assert r.json()["meta"]["request_id"] == "abc-123"


def test_unsafe_request_id_is_replaced(unit_client: TestClient) -> None:
    r = unit_client.get("/api/v1/health/live", headers={"x-request-id": "bad id\n"})
    assert r.headers["x-request-id"] != "bad id\n"
    assert len(r.headers["x-request-id"]) == 32


def test_unhandled_exception_returns_generic_500() -> None:
    app = create_app()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/boom")
    assert r.status_code == 500
    err = _assert_error(r.json(), "internal_error")
    assert "secret" not in str(err["message"])


def test_openapi_is_versioned(unit_client: TestClient) -> None:
    spec = unit_client.get("/api/v1/openapi.json").json()
    assert all(p.startswith("/api/v1/") for p in spec["paths"])
