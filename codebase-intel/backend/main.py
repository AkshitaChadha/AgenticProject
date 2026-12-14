import asyncio
import os
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from architecture import router as architecture_router
from dependency_graph import router as dependency_graph_router
from repo_analysis import router as analysis_router
from safe_ingest import cleanup_expired_uploads, router as safe_ingest_router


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
