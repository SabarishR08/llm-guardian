"""Report generation & export."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.deps import get_current_user
from app.schemas.auth import User
from app.services.event_store import store

router = APIRouter(prefix="/api/reports", tags=["reports"])

# Formula triggers: ASCII =, +, -, @, tab, CR, LF and full-width equivalents.
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def sanitize_csv_cell(value: object) -> object:
    """Neutralize CSV formula injection by prefixing dangerous string values with `'`.

    Note: Leading-apostrophe mitigation prevents formula execution on initial
    open in spreadsheet applications, but re-saving a CSV in some tools may
    strip the apostrophe.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = "" if value is None else str(value)
    if not text:
        return ""
    stripped = text.lstrip(" \t\r\n")
    if text[0] in _CSV_FORMULA_PREFIXES or (stripped and stripped[0] in _CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


@router.get("/summary")
async def summary(_: User = Depends(get_current_user)) -> dict[str, object]:
    stats = await store.stats()
    events = await store.recent(300)
    categories: dict[str, int] = {}
    for e in events:
        if e.category.value != "benign":
            categories[e.category.value] = categories.get(e.category.value, 0) + 1
    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "window": "last 24h",
        "stats": stats.model_dump(),
        "topCategories": sorted(
            ({"category": k, "count": v} for k, v in categories.items()),
            key=lambda x: x["count"],
            reverse=True,
        ),
    }


@router.get("/export.csv")
async def export_csv(
    limit: int = Query(500, ge=1, le=1000),
    _: User = Depends(get_current_user),
) -> StreamingResponse:
    events = await store.recent(limit)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "timestamp", "direction", "source", "target", "tool", "category", "verdict", "severity", "riskScore", "latencyMs", "explanation"]
    )
    for e in events:
        writer.writerow(
            [
                sanitize_csv_cell(v)
                for v in (
                    e.id,
                    e.timestamp,
                    e.direction,
                    e.source,
                    e.target,
                    e.tool or "",
                    e.category.value,
                    e.verdict.value,
                    e.severity,
                    e.riskScore,
                    e.latencyMs,
                    e.explanation,
                )
            ]
        )
    buf.seek(0)
    filename = f"guardian-events-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
