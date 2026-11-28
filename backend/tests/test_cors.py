"""Tests for CORS configuration, preflight handling, and error response headers."""

from unittest.mock import patch
from starlette.testclient import TestClient

from app.main import create_app
from app.core.exceptions import MediaNotFoundError


def test_cors_options_preflight_localhost_5173():
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.options(
        "/api/v1/understanding/test-collection-id",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-request-id",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert resp.headers.get("access-control-allow-credentials") == "true"
    assert "POST" in resp.headers.get("access-control-allow-methods", "")


def test_cors_options_preflight_127_0_0_1_5173():
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.options(
        "/api/v1/understanding/test-collection-id",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert resp.headers.get("access-control-allow-credentials") == "true"


def test_cors_unallowed_origin_rejected():
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.options(
        "/api/v1/understanding/test-collection-id",
        headers={
            "Origin": "http://malicious-site.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in resp.headers


def test_cors_headers_present_on_app_error_404():
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get(
        "/api/v1/media/nonexistent-uuid",
        headers={"Origin": "http://localhost:5173"},
    )
    assert resp.status_code == 404
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert resp.headers.get("access-control-allow-credentials") == "true"
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "MEDIA_NOT_FOUND"


def test_cors_headers_present_on_unhandled_500():
    app = create_app()
    with patch("app.api.routes.media.repo.get_asset", side_effect=RuntimeError("Simulated DB failure")):
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get(
            "/api/v1/media/any-uuid",
            headers={"Origin": "http://localhost:5173"},
        )
        assert resp.status_code == 500
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert resp.headers.get("access-control-allow-credentials") == "true"
        body = resp.json()
        assert body["success"] is False
        assert body["error"]["code"] == "INTERNAL_ERROR"
        assert "x-request-id" in resp.headers
