"""FastAPI wrapper for the web-independent core Python analyzer."""

from pathlib import Path

from fastapi import APIRouter, HTTPException

from codebase_intel.core.analysis import (
    MAX_ANALYSIS_FILE_BYTES, REPOSITORY_ID_PATTERN, EntryPointInfo, ImportInfo,
    PythonFileAnalysis, RepositoryAnalysis, SymbolInfo, _analyze_file,
    _assignment_values, _is_main_guard, _python_files, _syntax_error,
    analyze_repository,
)
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


@router.get("/repositories/{repository_id}/analysis", response_model=RepositoryAnalysis)
def get_repository_analysis(repository_id: str) -> RepositoryAnalysis:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    return analyze_repository(repository_id, repository_root)
