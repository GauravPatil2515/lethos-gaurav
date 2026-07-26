"""
Flight log management API endpoints.
"""

from __future__ import annotations

import pathlib
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from config import config

router = APIRouter(prefix="/logs", tags=["logs"])

LOGS_DIR = config.logs.directory
LOGS_DIR.mkdir(parents=True, exist_ok=True)


def _safe_log_path(name: str) -> pathlib.Path | None:
    """Return an absolute path inside LOGS_DIR, or None if traversal detected."""
    if any(c in name for c in ("/", "\\", "\0")) or name.startswith("."):
        return None
    candidate = (LOGS_DIR / name).resolve()
    try:
        candidate.relative_to(LOGS_DIR.resolve())
    except ValueError:
        return None
    return candidate


@router.get("")
async def list_logs():
    """List all files in the logs/ directory sorted by modification time (newest first)."""
    entries = []
    for f in LOGS_DIR.iterdir():
        if not f.is_file():
            continue
        stat = f.stat()
        size = stat.st_size
        if size < 1024:
            size_human = f"{size} B"
        elif size < 1024 * 1024:
            size_human = f"{size / 1024:.1f} KB"
        elif size < 1024 * 1024 * 1024:
            size_human = f"{size / (1024 * 1024):.2f} MB"
        else:
            size_human = f"{size / (1024 * 1024 * 1024):.2f} GB"
        entries.append({
            "name": f.name,
            "size_bytes": size,
            "modified": stat.st_mtime,
            "size_human": size_human,
        })
    entries.sort(key=lambda e: e["modified"], reverse=True)
    return {"logs": entries}


@router.get("/{name}")
async def download_log(name: str):
    """Download a log file as an attachment. Rejects path-traversal attempts."""
    path = _safe_log_path(name)
    if path is None:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Log file not found")
    return FileResponse(
        path=str(path),
        filename=name,
        media_type="application/octet-stream",
    )


@router.delete("/{name}")
async def delete_log(name: str):
    """Delete a log file. Rejects path-traversal attempts."""
    path = _safe_log_path(name)
    if path is None:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Log file not found")
    try:
        path.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"result": "ok", "deleted": name}