"""Create a small, evidence-based overview of an uploaded Python repository."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from dependency_graph import build_dependency_graph
from repo_analysis import REPOSITORY_ID_PATTERN, analyze_repository
from safe_ingest import UPLOAD_ROOT

router = APIRouter()


class ComponentSummary(BaseModel):
    name: str
    file_count: int
    parsed_file_count: int
    outgoing_imports: int
    incoming_imports: int


class ReferencedFile(BaseModel):
    path: str
    referenced_by_count: int


class ArchitectureOverview(BaseModel):
    repository_id: str
    summary: str
    python_file_count: int
    parsed_file_count: int
    issue_count: int
    internal_import_count: int
    components: list[ComponentSummary]
    likely_entry_points: list[str]
    most_referenced_files: list[ReferencedFile]


def build_architecture_overview(repository_id: str, repository_root: Path) -> ArchitectureOverview:
    analysis = analyze_repository(repository_id, repository_root)
    graph = build_dependency_graph(repository_id, repository_root, analysis)
    nodes_by_path = {node.path: node for node in graph.nodes}
    outgoing: Counter[str] = Counter(edge.source for edge in graph.edges)
    incoming: Counter[str] = Counter(edge.target for edge in graph.edges)

    component_paths: dict[str, list[str]] = {}
    for node in graph.nodes:
        parts = Path(node.path).parts
        component = parts[0] if len(parts) > 1 else "(repository root)"
        component_paths.setdefault(component, []).append(node.path)

    components = [
        ComponentSummary(
            name=name,
            file_count=len(paths),
            parsed_file_count=sum(nodes_by_path[path].parsed for path in paths),
            outgoing_imports=sum(outgoing[path] for path in paths),
            incoming_imports=sum(incoming[path] for path in paths),
        )
        for name, paths in component_paths.items()
    ]
    components.sort(key=lambda item: (-item.file_count, item.name.casefold()))

    entry_point_paths = sorted(
        {
            file.path
            for file in analysis.files
            if file.entry_points
        },
        key=str.casefold,
    )
    most_referenced = [
        ReferencedFile(path=path, referenced_by_count=count)
        for path, count in sorted(incoming.items(), key=lambda item: (-item[1], item[0].casefold()))[:5]
        if count > 0
    ]

    summary_parts = [
        f"Found {analysis.file_count} Python files; {analysis.parsed_file_count} parsed successfully"
        f" and {analysis.error_count} had issues.",
        f"Detected {len(components)} top-level code areas and {len(graph.edges)} internal file-to-file imports.",
    ]
    if entry_point_paths:
        summary_parts.append(f"Common entry-point clues appear in: {', '.join(entry_point_paths[:3])}.")
    else:
        summary_parts.append("No common entry-point clues were detected.")

    return ArchitectureOverview(
        repository_id=repository_id,
        summary=" ".join(summary_parts),
        python_file_count=analysis.file_count,
        parsed_file_count=analysis.parsed_file_count,
        issue_count=analysis.error_count,
        internal_import_count=len(graph.edges),
        components=components,
        likely_entry_points=entry_point_paths,
        most_referenced_files=most_referenced,
    )


@router.get("/repositories/{repository_id}/architecture", response_model=ArchitectureOverview)
def get_repository_architecture(repository_id: str) -> ArchitectureOverview:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")

    return build_architecture_overview(repository_id, repository_root)
