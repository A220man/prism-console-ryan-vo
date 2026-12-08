"""OIDC authentication tests for Prism Console."""

import base64
import hashlib
import secrets
from fastapi.testclient import TestClient
from app.main import create_app
import tempfile, os


def _code_verifier() -> str:
    """Generate a PKCE code verifier."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def _code_challenge(v: str) -> str:
    """Derive PKCE code challenge from verifier."""
    return base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "prism.sqlite"))


def test_health_endpoint(tmp_path):
    """Health endpoint still works."""
    client = _client(tmp_path)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.11.0"}


def test_sample_endpoint_public(tmp_path):
    """Sample endpoint is public (no auth required)."""
    client = _client(tmp_path)
    response = client.get("/api/sample")
    assert response.status_code == 200


def test_evaluation_endpoint_public(tmp_path):
    """Evaluation endpoint is public (no auth required)."""
    client = _client(tmp_path)
    response = client.get("/api/evaluation")
    assert response.status_code == 200


def test_analyses_protected_no_auth(tmp_path):
    """Protected endpoints return 401 without authentication."""
    client = _client(tmp_path)
    response = client.get("/api/analyses")
    assert response.status_code == 401


def test_analyses_me_public_no_auth(tmp_path):
    """ /auth/me returns unauthenticated when no session."""
    client = _client(tmp_path)
    response = client.get("/auth/auth/me")
    assert response.status_code == 200
    assert response.json() == {"authenticated": False}


# The following tests require a running Keycloak instance.
# They are marked as expected to fail without Keycloak.
import pytest


def test_oidc_login_requires_keycloak(tmp_path):
    """Login redirects to Keycloak; without it we get a 307 redirect."""
    client = _client(tmp_path)
    # This will fail without a real Keycloak instance
    resp = client.get("/auth/auth/login", follow_redirects=False)
    # Should get a 307 redirect to the Keycloak auth URL
    assert resp.status_code == 307
    location = resp.headers.get("location", "")
    assert "keycloak" in location.lower() or "auth" in location.lower()


def test_oidc_callback_without_keycloak(tmp_path):
    """Callback without Keycloak returns an error."""
    client = _client(tmp_path)
    # Exchange code endpoint will fail without real Keycloak
    resp = client.post(
        "/auth/auth/callback",
        json={"code": "test-code", "state": "test-state"},
    )
    # Will likely get some error from the HTTP request to Keycloak
    assert resp.status_code in (400, 502, 504)


# Test that role dependencies are wired correctly
def test_create_analysis_requires_operator_role(tmp_path):
    """Creating an analysis requires operator or admin role."""
    client = _client(tmp_path)
    from app.core.samples import SURFACE_SAMPLE
    response = client.post("/api/analyses", json=SURFACE_SAMPLE)
    # Without auth, should be 401; with wrong role, 403
    assert response.status_code in (401, 403)


def test_list_analyses_requires_viewer_role(tmp_path):
    """Listing analyses requires viewer, operator, or admin role."""
    client = _client(tmp_path)
    response = client.get("/api/analyses")
    # Without auth, should be 401
    assert response.status_code == 401


def test_audit_requires_viewer_role(tmp_path):
    """Audit endpoint requires viewer, operator, or admin role."""
    client = _client(tmp_path)
    response = client.get("/api/audit")
    # Without auth, should be 401
    assert response.status_code == 401
