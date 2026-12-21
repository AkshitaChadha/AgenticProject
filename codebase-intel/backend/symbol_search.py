"""Search parsed Python class and function names in an uploaded repository."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from repo_analysis import REPOSITORY_ID_PATTERN, analyze_repository
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


class SymbolSearchResult(BaseModel):
    name: str
    kind: Literal["class", "function"]
    path: str
    line: int


class SymbolSearchResponse(BaseModel):
    repository_id: str
    query: str
    kind: Literal["all", "class", "function"]
    total: int
    results: list[SymbolSearchResult]


def search_repository_symbols(
    repository_id: str,
    repository_root: Path,
    query: str,
    kind: Literal["all", "class", "function"] = "all",
) -> SymbolSearchResponse:
    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("Search query cannot be blank")

    needle = normalized_query.casefold()
    results: list[SymbolSearchResult] = []
    analysis = analyze_repository(repository_id, repository_root)
    for file in analysis.files:
        if file.error:
            continue
        if kind in {"all", "class"}:
            results.extend(
                SymbolSearchResult(name=symbol.name, kind="class", path=file.path, line=symbol.line)
                for symbol in file.classes
                if needle in symbol.name.casefold()
            )
        if kind in {"all", "function"}:
            results.extend(
                SymbolSearchResult(name=symbol.name, kind="function", path=file.path, line=symbol.line)
                for symbol in file.functions
                if needle in symbol.name.casefold()
            )

    results.sort(key=lambda item: (item.path.casefold(), item.line, item.kind, item.name.casefold()))
    return SymbolSearchResponse(
        repository_id=repository_id,
        query=normalized_query,
        kind=kind,
        total=len(results),
        results=results,
    )


@router.get("/repositories/{repository_id}/symbols", response_model=SymbolSearchResponse)
def get_repository_symbols(
    repository_id: str,
    q: str = Query(min_length=1, max_length=100, description="Case-insensitive class or function name search"),
    kind: Literal["all", "class", "function"] = "all",
) -> SymbolSearchResponse:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")

    try:
        return search_repository_symbols(repository_id, repository_root, q, kind)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
