"""FastAPI upload and retention wrapper around pure ZIP ingestion."""

from __future__ import annotations

import shutil
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from codebase_intel.core.ingest import (
    MAX_EXTRACTED_BYTES, MAX_FILES, MAX_UPLOAD_BYTES, READ_CHUNK_BYTES,
    FileTreeNode, UnsafeArchive, UploadResult, UploadTooLarge,
    _build_file_tree, _is_supported_text_file,
    _is_symlink, _safe_parts, _should_skip, extract_zip_archive,
)

router = APIRouter()
UPLOAD_TTL_SECONDS = 3 * 60 * 60
UPLOAD_ROOT = Path(__file__).parent / "data" / "uploads"


def _count_upload_chunk(current_size: int, chunk: bytes) -> int:
    new_size = current_size + len(chunk)
    if new_size > MAX_UPLOAD_BYTES:
        raise UploadTooLarge
    return new_size


def cleanup_expired_uploads(now: float | None = None) -> None:
    if not UPLOAD_ROOT.exists():
        return
    current_time = now if now is not None else time.time()
    for candidate in UPLOAD_ROOT.iterdir():
        try:
            if candidate.is_dir() and current_time - candidate.stat().st_mtime > UPLOAD_TTL_SECONDS:
                shutil.rmtree(candidate, ignore_errors=True)
        except OSError:
            continue


@router.post("/repositories/upload", response_model=UploadResult, status_code=201)
async def upload_repository(request: Request) -> UploadResult:
    declared_length: int | None = None
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            declared_length = int(raw_length)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header") from exc
        if declared_length < 0:
            raise HTTPException(status_code=400, detail="Invalid Content-Length header")
        if declared_length > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="ZIP upload exceeds the 10 MB limit")
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    upload_id = uuid.uuid4().hex
    upload_dir = UPLOAD_ROOT / upload_id
    upload_dir.mkdir()
    archive_path = upload_dir / ".incoming.zip"
    size = 0
    try:
        with archive_path.open("wb") as archive_file:
            async for chunk in request.stream():
                if not chunk:
                    continue
                size = _count_upload_chunk(size, chunk)
                archive_file.write(chunk)
        if declared_length is not None and size != declared_length:
            raise UnsafeArchive("Request size does not match Content-Length")
        result = await run_in_threadpool(extract_zip_archive, archive_path, upload_dir / "files")
        archive_path.unlink(missing_ok=True)
        return result
    except UploadTooLarge as exc:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise HTTPException(status_code=413, detail="ZIP upload exceeds the 10 MB limit") from exc
    except UnsafeArchive as exc:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise
