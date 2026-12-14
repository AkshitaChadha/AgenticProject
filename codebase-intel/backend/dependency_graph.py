"""Build a file-level dependency graph from parsed Python imports."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from repo_analysis import REPOSITORY_ID_PATTERN, RepositoryAnalysis, analyze_repository
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


class DependencyNode(BaseModel):
    path: str
    parsed: bool


class DependencyEdge(BaseModel):
    source: str
    target: str
    module: str
    line: int


class DependencyGraph(BaseModel):
    repository_id: str
    nodes: list[DependencyNode]
    edges: list[DependencyEdge]
    unresolved_import_count: int


def _module_index(paths: list[str]) -> tuple[dict[str, str], set[str]]:
    modules: dict[str, str] = {}
    packages: set[str] = set()
    for relative_path in paths:
        source_path = Path(relative_path)
        if source_path.name in {"__init__.py", "__init__.pyi"}:
            parts = source_path.parent.parts
            packages.add(".".join(parts))
        else:
            parts = (*source_path.parent.parts, source_path.stem)
        if parts:
            modules.setdefault(".".join(parts), relative_path)
    return modules, packages


def _resolve_import(
    source_path: str,
    module: str,
    module_index: dict[str, str],
    packages: set[str],
) -> str | None:
    if module.startswith("."):
        source = Path(source_path)
        package_parts = list(source.parent.parts)
        if not package_parts or ".".join(package_parts) not in packages:
            return None
        level = len(module) - len(module.lstrip("."))
        if level > len(package_parts):
            return None
        base_parts = package_parts[: len(package_parts) - level + 1]
        suffix = module.lstrip(".")
        parts = [*base_parts, *suffix.split(".")] if suffix else base_parts
        resolved_name = ".".join(part for part in parts if part)
    else:
        resolved_name = module
    return module_index.get(resolved_name)


def build_dependency_graph(
    repository_id: str,
    repository_root: Path,
    analysis: RepositoryAnalysis | None = None,
) -> DependencyGraph:
    analysis = analysis or analyze_repository(repository_id, repository_root)
    module_index, packages = _module_index([file.path for file in analysis.files])
    parsed_paths = {file.path for file in analysis.files if file.error is None}
    nodes = [DependencyNode(path=file.path, parsed=file.error is None) for file in analysis.files]
    edges: list[DependencyEdge] = []
    unresolved_import_count = 0
    for file in analysis.files:
        if file.error:
            continue
        for imported in file.imports:
            target = _resolve_import(file.path, imported.module, module_index, packages)
            if target is None:
                unresolved_import_count += 1
            elif target in parsed_paths:
                edges.append(
                    DependencyEdge(
                        source=file.path,
                        target=target,
                        module=imported.module,
                        line=imported.line,
                    )
                )
    return DependencyGraph(
        repository_id=repository_id,
        nodes=nodes,
        edges=edges,
        unresolved_import_count=unresolved_import_count,
    )


@router.get("/repositories/{repository_id}/dependencies", response_model=DependencyGraph)
def get_repository_dependencies(repository_id: str) -> DependencyGraph:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")

    return build_dependency_graph(repository_id, repository_root)
