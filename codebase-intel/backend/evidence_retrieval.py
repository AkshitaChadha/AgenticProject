"""Retrieve and verify small source snippets for repository-grounded answers."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from repo_analysis import (
    MAX_ANALYSIS_FILE_BYTES,
    REPOSITORY_ID_PATTERN,
    _python_files,
)
from safe_ingest import UPLOAD_ROOT

router = APIRouter()

MAX_QUESTION_CHARACTERS = 500
CONTEXT_LINES = 2
MAX_SNIPPET_CHARACTERS = 4_000
STOP_WORDS = {
    "a", "an", "and", "are", "at", "can", "could", "do", "does", "for", "from",
    "how", "in", "is", "it", "me", "of", "on", "or", "please", "the", "this",
    "to", "what", "when", "where", "which", "who", "why", "with", "would",
}
WORD_PATTERN = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


class EvidenceRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARACTERS)


class CodeEvidence(BaseModel):
    path: str
    line_start: int
    line_end: int
    snippet: str
    matched_terms: list[str]
    verified: Literal[True] = True


class EvidenceResponse(BaseModel):
    repository_id: str
    question: str
    evidence: list[CodeEvidence]
    evidence_count: int
    no_evidence_message: str | None = None


def _question_terms(question: str) -> list[str]:
    terms = [term.casefold() for term in WORD_PATTERN.findall(question)]
    return list(dict.fromkeys(term for term in terms if len(term) > 1 and term not in STOP_WORDS))


def verify_citation(repository_root: Path, evidence: CodeEvidence) -> bool:
    """Verify a relative source path and exact line range/snippet against disk."""
    relative_path = PurePosixPath(evidence.path)
    if relative_path.is_absolute() or ".." in relative_path.parts or not relative_path.parts:
        return False
    root = repository_root.resolve()
    source_path = repository_root.joinpath(*relative_path.parts)
    if source_path.is_symlink():
        return False
    try:
        resolved_path = source_path.resolve(strict=True)
        if not resolved_path.is_relative_to(root) or not resolved_path.is_file():
            return False
        if resolved_path.stat().st_size > MAX_ANALYSIS_FILE_BYTES:
            return False
        with resolved_path.open("rb") as source_file:
            source_bytes = source_file.read(MAX_ANALYSIS_FILE_BYTES + 1)
        if len(source_bytes) > MAX_ANALYSIS_FILE_BYTES:
            return False
        lines = source_bytes.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError, ValueError):
        return False

    if evidence.line_start < 1 or evidence.line_end < evidence.line_start or evidence.line_end > len(lines):
        return False
    return "\n".join(lines[evidence.line_start - 1 : evidence.line_end]) == evidence.snippet


def retrieve_evidence(
    repository_id: str,
    repository_root: Path,
    question: str,
    limit: int = 8,
) -> EvidenceResponse:
    terms = _question_terms(question)
    if not terms:
        raise ValueError("Add a code term or name to search for")

    candidates: list[tuple[int, str, int, list[str], list[str]]] = []
    for source_path in _python_files(repository_root):
        try:
            if source_path.stat().st_size > MAX_ANALYSIS_FILE_BYTES:
                continue
            with source_path.open("rb") as source_file:
                source_bytes = source_file.read(MAX_ANALYSIS_FILE_BYTES + 1)
            if len(source_bytes) > MAX_ANALYSIS_FILE_BYTES:
                continue
            text = source_bytes.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        lines = text.splitlines()
        relative_path = source_path.relative_to(repository_root).as_posix()
        path_words = {word.casefold() for word in WORD_PATTERN.findall(relative_path)}
        for index, line in enumerate(lines):
            code_words = {word.casefold() for word in WORD_PATTERN.findall(line)}
            hits = [
                term
                for term in terms
                if term in code_words or any(term in word for word in code_words)
            ]
            if not hits:
                continue
            score = sum(3 if term in code_words else 1 for term in hits)
            score += sum(1 for term in hits if term in path_words)
            start = max(0, index - CONTEXT_LINES)
            end = min(len(lines), index + CONTEXT_LINES + 1)
            snippet_lines = lines[start:end]
            if len("\n".join(snippet_lines)) > MAX_SNIPPET_CHARACTERS:
                continue
            candidates.append((score, relative_path, index + 1, hits, snippet_lines))

    candidates.sort(key=lambda item: (-item[0], item[1].casefold(), item[2]))
    selected: list[CodeEvidence] = []
    selected_ranges: dict[str, list[tuple[int, int]]] = {}
    for _score, path, match_line, hits, snippet_lines in candidates:
        start = max(1, match_line - CONTEXT_LINES)
        end = match_line + CONTEXT_LINES
        # The final lines of a file may make the context shorter.
        end = min(end, start + len(snippet_lines) - 1)
        if any(start <= previous_end and end >= previous_start
               for previous_start, previous_end in selected_ranges.get(path, [])):
            continue
        evidence = CodeEvidence(
            path=path,
            line_start=start,
            line_end=end,
            snippet="\n".join(snippet_lines),
            matched_terms=hits,
        )
        if not verify_citation(repository_root, evidence):
            continue
        selected.append(evidence)
        selected_ranges.setdefault(path, []).append((start, end))
        if len(selected) >= max(1, min(limit, 15)):
            break

    return EvidenceResponse(
        repository_id=repository_id,
        question=question,
        evidence=selected,
        evidence_count=len(selected),
        no_evidence_message=(
            "No matching Python code was found. Do not answer from unsupported assumptions."
            if not selected
            else None
        ),
    )


@router.post("/repositories/{repository_id}/evidence", response_model=EvidenceResponse)
def get_repository_evidence(
    repository_id: str,
    request: EvidenceRequest,
    limit: int = Query(default=8, ge=1, le=15),
) -> EvidenceResponse:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")

    try:
        return retrieve_evidence(repository_id, repository_root, request.question, limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
