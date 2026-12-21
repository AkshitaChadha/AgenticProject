"""Search parsed Python class and function names in an uploaded repository."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN, analyze_repository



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




