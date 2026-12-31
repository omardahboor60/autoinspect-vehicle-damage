"""HTTP-level tests: health, readiness, system status, errors, CORS and headers."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.main import create_app
from tests.conftest import make_settings

PROBLEM = "application/problem+json"


class Payload(BaseModel):
    count: int


def test_health_ok(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["version"]
    assert res.headers["cache-control"] == "no-store"


def test_ready_when_migrated(client: TestClient) -> None:
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ready"
    assert {c["name"]: c["status"] for c in body["checks"]} == {
        "database": "ok",
        "migrations": "ok",
        "storage": "ok",
    }


def test_ready_without_database_does_not_create_it(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    db_file = settings.sqlite_path
    assert db_file is not None
    with TestClient(create_app(settings)) as client:
        res = client.get("/api/v1/health/ready")
        status = client.get("/api/v1/system/status").json()
    assert res.status_code == 503
    checks = {c["name"]: c for c in res.json()["checks"]}
    assert checks["database"]["status"] == "failed"
    assert "alembic upgrade head" in checks["database"]["detail"]
    assert status["database"]["reachable"] is False
    # The API never creates the database implicitly; only Alembic does.
    assert not db_file.exists()


def test_system_status_reports_no_available_ai(client: TestClient) -> None:
    res = client.get("/api/v1/system/status")
    assert res.status_code == 200
    body = res.json()
    assert body["api_version"] == "v1"
    assert body["database"] == {
        "dialect": "sqlite",
        "reachable": True,
        "migration_revision": body["database"]["migration_head"],
        "migration_head": body["database"]["migration_head"],
        "up_to_date": True,
    }
    stages = {s["key"]: s for s in body["pipeline"]}
    assert set(stages) == {
        "part_segmentation",
        "damage_segmentation",
        "association",
        "severity",
        "repair_cost",
        "report",
    }
    assert all(s["status"] != "available" for key, s in stages.items() if key != "report")
    assert all(s["model_version"] is None for s in stages.values())
    assert stages["severity"]["status"] == "not_calibrated"
    features = {f["key"]: f["state"] for f in body["features"]}
    assert features["authentication"] == "available"
    assert features["inspection_management"] == "available"
    assert features["image_upload"] == "available"
    assert features["automated_analysis"] == "unavailable"
    assert features["reports"] == "available"


def test_status_exposes_no_filesystem_paths(client: TestClient, tmp_path: Path) -> None:
    text = client.get("/api/v1/system/status").text
    assert str(tmp_path) not in text
    assert str(tmp_path).replace("\\", "/") not in text
    assert "test.db" not in text


def test_unknown_route_is_problem_json(client: TestClient) -> None:
    res = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "req-12345678"})
    assert res.status_code == 404
    assert res.headers["content-type"].startswith(PROBLEM)
    body = res.json()
    assert body["code"] == "NOT_FOUND"
    assert body["status"] == 404
    assert body["request_id"] == "req-12345678"
    assert res.headers["x-request-id"] == "req-12345678"


def test_method_not_allowed(client: TestClient) -> None:
    res = client.post("/api/v1/health")
    assert res.status_code == 405
    assert res.json()["code"] == "METHOD_NOT_ALLOWED"


def test_every_request_is_logged_without_private_values(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO", logger="autoinspect.http")
    client.get("/api/v1/inspections%0Afake", params={"q": "private text"})
    [record] = [r for r in caplog.records if r.name == "autoinspect.http"]
    line = record.getMessage()
    assert line.startswith("GET /api/v1/inspections") and " 404 " in line and "request_id=" in line
    assert "private" not in line and "\n" not in line


def test_api_description_marks_private_endpoints(client: TestClient) -> None:
    spec = client.get("/api/v1/openapi.json").json()
    assert spec["components"]["securitySchemes"]["Session"]["in"] == "cookie"
    assert spec["paths"]["/api/v1/inspections"]["get"]["security"] == [{"Session": []}]
    assert "security" not in spec["paths"]["/api/v1/health"]["get"]


def test_malformed_request_id_is_replaced(client: TestClient) -> None:
    res = client.get("/api/v1/health", headers={"X-Request-ID": "<script>"})
    assert res.headers["x-request-id"] != "<script>"
    assert len(res.headers["x-request-id"]) == 32


def test_validation_error_does_not_echo_input(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path))

    @app.post("/api/v1/_test/items")
    def _item(payload: Payload) -> dict[str, int]:
        return {"count": payload.count}

    with TestClient(app) as client:
        res = client.post("/api/v1/_test/items", json={"count": "SECRET-VALUE"})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["errors"][0]["loc"] == ["body", "count"]
    assert "SECRET-VALUE" not in res.text


def test_unhandled_error_is_generic(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path))

    @app.get("/api/v1/_test/boom")
    def _boom() -> None:
        raise RuntimeError("internal detail C:\\secret\\path")

    with TestClient(app, raise_server_exceptions=False) as client:
        res = client.get("/api/v1/_test/boom")
    assert res.status_code == 500
    body = res.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert "secret" not in res.text
    assert "Traceback" not in res.text


def test_cors_allows_only_configured_origin(client: TestClient) -> None:
    allowed = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    denied = client.get("/api/v1/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in denied.headers
    preflight = client.options(
        "/api/v1/health",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert preflight.status_code == 400


def test_security_headers(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["referrer-policy"] == "no-referrer"


def test_openapi_and_docs_available(client: TestClient) -> None:
    spec = client.get("/api/v1/openapi.json")
    assert spec.status_code == 200
    paths = set(spec.json()["paths"])
    assert {"/api/v1/health", "/api/v1/health/ready", "/api/v1/system/status"} <= paths
    assert {
        "/api/v1/auth/login",
        "/api/v1/vehicles",
        "/api/v1/inspections",
        "/api/v1/inspections/{inspection_id}/images/{image_id}/content",
        "/api/v1/inspections/{inspection_id}/analysis",
    } <= paths
    assert client.get("/docs").status_code == 200


def test_private_routes_require_a_session_and_uploads_are_not_static(client: TestClient) -> None:
    for path in ("/api/v1/inspections", "/api/v1/vehicles", "/api/v1/auth/me"):
        res = client.get(path)
        assert res.status_code == 401, path
        assert res.json()["code"] == "UNAUTHENTICATED"
    for path in ("/uploads/anything.jpg", "/data/uploads/anything.jpg", "/api/v1/images"):
        assert client.get(path).status_code == 404, path
