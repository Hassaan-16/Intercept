"""REST routes for listing and fetching saved JSON event logs."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from intercept.api.runner import LOGS_DIR

router = APIRouter(prefix="/api/replays", tags=["replays"])


@router.get("")
def list_replays():
    """List saved JSON replay/event logs in ``logs/``."""
    items = []
    if LOGS_DIR.exists():
        for path in sorted(LOGS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            items.append({
                "filename": path.name,
                "size_bytes": path.stat().st_size,
            })
    return {"replays": items}


@router.get("/{filename}")
def get_replay(filename: str):
    """Return the contents of a saved JSON event log."""
    safe_name = Path(filename).name
    path = LOGS_DIR / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Replay '{safe_name}' not found")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
