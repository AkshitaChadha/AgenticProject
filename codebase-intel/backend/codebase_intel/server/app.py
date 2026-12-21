"""Authenticated single-run server for the bundled local dashboard."""

from __future__ import annotations

import hmac
import json
import threading
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from codebase_intel.cli import _cache_root


def create_local_app(root: Path, cached: dict, token: str, dashboard_origin: str) -> FastAPI:
    project_id = cached["project_id"]
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_security(request: Request, call_next):
        request_origin = request.headers.get("origin")
        if request_origin:
            if request_origin != dashboard_origin:
                return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        if request.method == "OPTIONS":
            return JSONResponse({}, status_code=204, headers={"Access-Control-Allow-Origin": dashboard_origin,
                "Access-Control-Allow-Headers": "Content-Type, X-Local-Token", "Access-Control-Allow-Methods": "GET, POST, OPTIONS"})
        if request.url.path.startswith("/api/"):
            provided = request.headers.get("x-local-token", "")
            if not hmac.compare_digest(provided, token):
                return JSONResponse({"detail": "Local session token required"}, status_code=401)
        response = await call_next(request)
        if request_origin and request_origin == dashboard_origin:
            response.headers["Access-Control-Allow-Origin"] = dashboard_origin
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Local-Token"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return response

    @app.get("/api/projects/{requested_id}")
    def get_project(requested_id: str):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        accepted = [item["path"] for item in cached["analysis"]["files"]]
        tree = []
        # Build a simple nested tree through the existing safe ZIP helper.
        from safe_ingest import _build_file_tree
        source_files = [item.relative_to(root).as_posix() for item in _accepted_files(root)]
        tree = [node.model_dump(mode="json") for node in _build_file_tree(source_files)]
        stats = root.stat()
        total = sum((root / path).stat().st_size for path in source_files if (root / path).is_file())
        return {
            "repository_id": project_id, "name": root.name, "path": str(root),
            "file_count": len(source_files), "python_file_count": len(cached["analysis"]["files"]),
            "extracted_size_bytes": total, "files": source_files, "tree": tree,
            "analysis": cached["analysis"], "dependencies": cached["dependencies"],
            "architecture": cached["architecture"],
        }

    @app.get("/api/projects/{requested_id}/analysis")
    def get_analysis(requested_id: str):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        data = dict(cached["analysis"])
        data["repository_id"] = project_id
        return data

    @app.get("/api/projects/{requested_id}/dependencies")
    def get_dependencies(requested_id: str):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        data = dict(cached["dependencies"])
        data["repository_id"] = project_id
        return data

    @app.get("/api/projects/{requested_id}/architecture")
    def get_architecture(requested_id: str):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        data = dict(cached["architecture"])
        data["repository_id"] = project_id
        return data

    @app.get("/api/projects/{requested_id}/symbols")
    def get_symbols(requested_id: str, q: str, kind: str = "all"):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        if kind not in {"all", "class", "function"} or not q.strip():
            raise HTTPException(422, "Invalid symbol query")
        matches = []
        for source in cached["analysis"]["files"]:
            for symbol_kind, key in (("class", "classes"), ("function", "functions")):
                if kind not in {"all", symbol_kind}:
                    continue
                for symbol in source[key]:
                    if q.casefold() in symbol["name"].casefold():
                        matches.append({"name": symbol["name"], "kind": symbol_kind, "path": source["path"], "line": symbol["line"]})
        return {"repository_id": project_id, "query": q, "kind": kind, "results": matches}

    @app.post("/api/projects/{requested_id}/questions")
    def ask_question(requested_id: str, body: dict):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        question = body.get("question")
        if not isinstance(question, str) or not question.strip() or len(question) > 500:
            raise HTTPException(422, "Question must contain 1 to 500 characters")
        from repository_qa import answer_repository_question
        try:
            return answer_repository_question(project_id, root, question).model_dump(mode="json")
        except Exception as exc:
            raise HTTPException(503, "The local Ollama model could not answer this request.") from exc

    @app.get("/api/projects/{requested_id}/files/{file_path:path}")
    def read_file(requested_id: str, file_path: str):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        accepted_paths = {item.relative_to(root).as_posix() for item in _accepted_files(root)}
        if file_path not in accepted_paths:
            raise HTTPException(404, "File not found")
        target = (root / Path(*file_path.split("/"))).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file() or target.is_symlink() or target.stat().st_size > 2 * 1024 * 1024:
            raise HTTPException(404, "File not found")
        try:
            return {"path": file_path, "content": target.read_text(encoding="utf-8")}
        except (OSError, UnicodeDecodeError) as exc:
            raise HTTPException(422, "File is not readable UTF-8 text") from exc

    @app.get("/projects/{requested_id}")
    @app.get("/projects/{requested_id}/")
    @app.get("/projects/{requested_id}/{page}")
    def dashboard(requested_id: str):
        if requested_id != project_id:
            raise HTTPException(404, "Project not found")
        static = Path(__file__).parent.parent / "static"
        index = static / "index.html"
        if not index.is_file():
            raise HTTPException(503, "Dashboard assets are missing; reinstall the package or rebuild the frontend.")
        return FileResponse(index)

    @app.get("/assets/{asset_path:path}")
    def assets(asset_path: str):
        static = Path(__file__).parent.parent / "static" / "assets"
        target = (static / asset_path).resolve()
        if not target.is_relative_to(static.resolve()) or not target.is_file():
            raise HTTPException(404, "Asset not found")
        return FileResponse(target)

    return app


def _accepted_files(root: Path):
    from codebase_intel.core.scan import scan_files
    return scan_files(root)


def run_server(root: Path, cached: dict, token: str, port: int) -> None:
    origin = f"http://127.0.0.1:{port}"
    uvicorn.run(create_local_app(root, cached, token, origin), host="127.0.0.1", port=port, log_level="warning")
