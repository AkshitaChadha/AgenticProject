"""FastAPI wrapper around the local Ollama repository Q&A workflow."""

from fastapi import APIRouter, HTTPException

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.qa import (
    AnswerCitation, GeneratedAnswer, LocalModelConfigurationError, LocalModelRequestError,
    NO_EVIDENCE_ANSWER, RepositoryAnswer, RepositoryQuestion, _ollama_model,
    _prompt, _request_local_model, answer_repository_question,
)
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


@router.post("/repositories/{repository_id}/questions", response_model=RepositoryAnswer)
def ask_repository_question(repository_id: str, request: RepositoryQuestion) -> RepositoryAnswer:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    try:
        return answer_repository_question(repository_id, repository_root, request.question)
    except LocalModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LocalModelRequestError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
