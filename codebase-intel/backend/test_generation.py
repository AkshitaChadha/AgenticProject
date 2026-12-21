"""FastAPI wrapper for locally generated repository test files."""

from fastapi import APIRouter, HTTPException

from codebase_intel.core.analysis import REPOSITORY_ID_PATTERN
from codebase_intel.core.test_generation import (
    GeneratedTestFile, GeneratedTestFileResult, GeneratedTestSuite, LocalModelConfigurationError,
    LocalModelRequestError, TestCitation, TestGenerationRequest, TestGenerationResponse,
    TestRunLimitError, _generate_test_suite, generate_repository_tests as _core_generate_repository_tests,
)
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


def generate_repository_tests(repository_id, repository_root, instruction):
    return _core_generate_repository_tests(repository_id, repository_root, instruction, generate_suite=_generate_test_suite)


@router.post("/repositories/{repository_id}/tests/generate", response_model=TestGenerationResponse)
def generate_tests_endpoint(repository_id: str, request: TestGenerationRequest) -> TestGenerationResponse:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")
    try:
        return generate_repository_tests(repository_id, repository_root, request.instruction, generate_suite=_generate_test_suite)
    except LocalModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LocalModelRequestError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TestRunLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
