"""FastAPI wrapper for evidence retrieval and citation verification."""

from fastapi import APIRouter, HTTPException, Query

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.evidence import CodeEvidence, EvidenceRequest, EvidenceResponse, retrieve_evidence, verify_citation
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


@router.post("/repositories/{repository_id}/evidence", response_model=EvidenceResponse)
def get_repository_evidence(repository_id: str, request: EvidenceRequest, limit: int = Query(default=8, ge=1, le=15)) -> EvidenceResponse:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    try:
        return retrieve_evidence(repository_id, repository_root, request.question, limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
