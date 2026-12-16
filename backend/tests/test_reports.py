"""Tests for CSV report export and formula injection sanitization."""

from __future__ import annotations

import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.api.reports import sanitize_csv_cell
from app.main import app
from app.schemas.events import GuardianEvent, ThreatCategory, Verdict
from app.services.event_store import store


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _auth(client: TestClient) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"email": "demo@mcpguardian.dev", "password": "guardian"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("=CMD|'/C calc'!A0", "'=CMD|'/C calc'!A0"),
        ("+1+1", "'+1+1"),
        ("-2+3", "'-2+3"),
        ("@SUM(1+1)", "'@SUM(1+1)"),
        ("\t=1+1", "'\t=1+1"),
        ("\r=1+1", "'\r=1+1"),
        ("\n=1+1", "'\n=1+1"),
        (" =1+1", "' =1+1"),
        ("  \t+1+1", "'  \t+1+1"),
        ("\uff1d1+1", "'\uff1d1+1"),
        ("\uff0b1+1", "'\uff0b1+1"),
        ("\uff0d1+1", "'\uff0d1+1"),
        ("\uff20SUM(1)", "'\uff20SUM(1)"),
        ("normal text", "normal text"),
        ("", ""),
        (None, ""),
        (-42, -42),
        (-3.14, -3.14),
        (0, 0),
        (95.5, 95.5),
    ],
)
def test_sanitize_csv_cell(raw, expected):
    assert sanitize_csv_cell(raw) == expected


def test_export_csv_requires_auth(client):
    r = client.get("/api/reports/export.csv")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_export_csv_neutralizes_formula_injection_and_preserves_csv_structure(client):
    event = GuardianEvent(
        id="evt-csv-inj-1",
        timestamp="2026-12-16T00:00:00Z",
        direction="inbound",
        source="=CMD|'/C calc'!A0",
        target="+evil@target",
        tool="-2+3",
        category=ThreatCategory.PROMPT_INJECTION,
        verdict=Verdict.BLOCK,
        severity="high",
        riskScore=92.5,
        latencyMs=12.3,
        explanation='@SUM(1,2), "quoted"\nline2',
        recommendedAction="Block request",
        preview='@SUM(1,2), "quoted"',
    )
    await store.add(event)

    hdr = _auth(client)
    r = client.get("/api/reports/export.csv?limit=50", headers=hdr)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")

    rows = list(csv.reader(io.StringIO(r.text)))
    matching = [row for row in rows if row and row[0] == "evt-csv-inj-1"]
    assert len(matching) == 1
    row = matching[0]
    assert row[3] == "'=CMD|'/C calc'!A0"
    assert row[4] == "'+evil@target"
    assert row[5] == "'-2+3"
    assert row[9] == "92.5"
    assert row[10] == "12.3"
    assert row[11] == '\'@SUM(1,2), "quoted"\nline2'
