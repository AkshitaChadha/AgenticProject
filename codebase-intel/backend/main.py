import asyncio
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(Path(__file__).with_name(".env"))

# Graph runs stay local; do not upload prompts or repository snippets to LangSmith.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from architecture import router as architecture_router
from dependency_graph import router as dependency_graph_router
from evidence_retrieval import router as evidence_retrieval_router
from repo_analysis import router as analysis_router
from repository_qa import router as repository_qa_router
from safe_ingest import cleanup_expired_uploads, router as safe_ingest_router
from symbol_search import router as symbol_search_router
from test_generation import router as test_generation_router
from upgrade_planner import router as upgrade_planner_router


async def _expire_old_uploads() -> None:
    while True:
        await asyncio.sleep(15 * 60)
        await asyncio.to_thread(cleanup_expired_uploads)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(cleanup_expired_uploads)
    cleanup_task = asyncio.create_task(_expire_old_uploads())
    try:
        yield
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task


app = FastAPI(title="Codebase Intelligence API", lifespan=lifespan)
app.include_router(safe_ingest_router)
app.include_router(analysis_router)
app.include_router(dependency_graph_router)
app.include_router(architecture_router)
app.include_router(symbol_search_router)
app.include_router(evidence_retrieval_router)
app.include_router(repository_qa_router)
app.include_router(upgrade_planner_router)
app.include_router(test_generation_router)
frontend_origins = os.getenv(
    "FRONTEND_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip().rstrip("/") for origin in frontend_origins.split(",") if origin.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return a small response that confirms the API process is available."""
    return {"status": "ok"}
