"""FastAPI wrapper for deterministic architecture summaries."""

from fastapi import APIRouter, HTTPException

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.architecture_core import ArchitectureOverview, ComponentSummary, ReferencedFile, build_architecture_overview
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


@router.get("/repositories/{repository_id}/architecture", response_model=ArchitectureOverview)
def get_repository_architecture(repository_id: str) -> ArchitectureOverview:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    return build_architecture_overview(repository_id, repository_root)
