"""FastAPI wrapper around local symbol search."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.symbols import SymbolSearchResponse, SymbolSearchResult, search_repository_symbols
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


@router.get("/repositories/{repository_id}/symbols", response_model=SymbolSearchResponse)
def get_repository_symbols(repository_id: str, q: str = Query(min_length=1, max_length=100), kind: Literal["all", "class", "function"] = "all") -> SymbolSearchResponse:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    try:
        return search_repository_symbols(repository_id, repository_root, q, kind)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
