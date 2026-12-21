"""FastAPI wrapper around the local evidence-based planning workflow."""

from fastapi import APIRouter, HTTPException

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.planner import (
    GeneratedFinding, GeneratedPlan, GeneratedRecommendation, GeneratedRoadmapStep,
    LocalModelConfigurationError, LocalModelRequestError, PlanCitation, PlanFinding,
    PlanRecommendation, PlanRequest, PlanRoadmapStep, PlannerResponse,
    _citation_map, _generate_plan, _valid_citations, plan_repository_change as _core_plan_repository_change,
)
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


def plan_repository_change(repository_id, repository_root, change_request):
    return _core_plan_repository_change(repository_id, repository_root, change_request, generate_plan=_generate_plan)


@router.post("/repositories/{repository_id}/plans", response_model=PlannerResponse)
def create_repository_plan(repository_id: str, request: PlanRequest) -> PlannerResponse:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    try:
        return plan_repository_change(repository_id, repository_root, request.change_request)
    except LocalModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LocalModelRequestError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
