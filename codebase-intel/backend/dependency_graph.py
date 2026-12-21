"""FastAPI wrapper for static dependency graph construction."""

from fastapi import APIRouter, HTTPException

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.dependencies import DependencyEdge, DependencyGraph, DependencyNode, _module_index, _resolve_import, build_dependency_graph
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


@router.get("/repositories/{repository_id}/dependencies", response_model=DependencyGraph)
def get_repository_dependencies(repository_id: str) -> DependencyGraph:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    return build_dependency_graph(repository_id, repository_root)
