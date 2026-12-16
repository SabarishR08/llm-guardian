"""Regression tests for public registration role assignment and admin RBAC."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.security import decode_access_token
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


def test_public_registration_grants_viewer_role_only(client: TestClient):
    email = _unique_email("viewer")
    r = client.post(
        "/api/auth/register",
        json={"name": "New Viewer", "email": email, "password": "strongpassword123"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["role"] == "viewer"
    claims = decode_access_token(body["access_token"])
    assert claims is not None
    assert claims["role"] == "viewer"


def test_registration_ignores_client_supplied_admin_role(client: TestClient):
    email = _unique_email("escalate")
    r = client.post(
        "/api/auth/register",
        json={
            "name": "Attacker",
            "email": email,
            "password": "strongpassword123",
            "role": "admin",
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["role"] == "viewer"
    claims = decode_access_token(body["access_token"])
    assert claims is not None
    assert claims["role"] == "viewer"


def test_newly_registered_viewer_cannot_access_admin_endpoints(client: TestClient):
    email = _unique_email("rbac")
    r = client.post(
        "/api/auth/register",
        json={"name": "Viewer User", "email": email, "password": "strongpassword123"},
    )
    assert r.status_code == 201
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    assert client.delete("/api/admin/cache", headers=headers).status_code == 403
    assert (
        client.put("/api/admin/compliance/mode", json={"mode": "strict"}, headers=headers).status_code
        == 403
    )
    assert (
        client.put(
            "/api/admin/compliance/thresholds",
            json={"sanitize": 30, "quarantine": 60, "block": 85},
            headers=headers,
        ).status_code
        == 403
    )


def test_demo_admin_retains_admin_role_and_access(client: TestClient):
    r = client.post(
        "/api/auth/login",
        json={"email": "demo@mcpguardian.dev", "password": "guardian"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["role"] == "admin"
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.delete("/api/admin/cache", headers=headers).status_code == 200
