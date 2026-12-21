"""Local filesystem storage upload/download routes when STORAGE_BACKEND=local."""

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from api.constants import LOCAL_STORAGE_DIR

router = APIRouter(prefix="/storage/local", tags=["local-storage"])


def _safe_resolve(file_path: str) -> Path:
    base = Path(LOCAL_STORAGE_DIR).resolve()
    target = (base / file_path).resolve()
    if not str(target).startswith(str(base)):
        raise HTTPException(status_code=400, detail="Invalid storage path")
    return target


@router.put("/{file_path:path}")
async def upload_local_file(file_path: str, request: Request):
    """Accept direct PUT uploads (used instead of MinIO presigned PUT in local mode)."""
    target = _safe_resolve(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    body = await request.body()
    with open(target, "wb") as fh:
        fh.write(body)
    return {"status": "uploaded", "key": file_path, "size": len(body)}


@router.get("/{file_path:path}")
async def download_local_file(
    file_path: str,
    inline: bool = Query(default=False),
):
    """Serve files stored in local filesystem storage."""
    target = _safe_resolve(file_path)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    media_type = None
    lower_path = file_path.lower()
    if lower_path.endswith(".wav"):
        media_type = "audio/wav"
    elif lower_path.endswith(".mp3"):
        media_type = "audio/mpeg"
    elif lower_path.endswith(".txt"):
        media_type = "text/plain"
    elif lower_path.endswith(".md"):
        media_type = "text/markdown"
    elif lower_path.endswith(".csv"):
        media_type = "text/csv"
    elif lower_path.endswith(".json"):
        media_type = "application/json"
    elif lower_path.endswith(".pdf"):
        media_type = "application/pdf"
    elif lower_path.endswith(".docx"):
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    headers = {}
    if inline:
        headers["Content-Disposition"] = "inline"
    else:
        headers["Content-Disposition"] = f'attachment; filename="{os.path.basename(target)}"'

    return FileResponse(path=target, media_type=media_type, headers=headers)
