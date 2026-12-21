"""Terminal interface for local, read-only repository intelligence."""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any

import httpx
import typer
from rich.console import Console
from rich.panel import Panel

from codebase_intel.core.scan import ScanLimitError, scan_files

app = typer.Typer(no_args_is_help=True, help="Inspect and ask questions about local codebases.")
DEFAULT_MODEL = "qwen2.5-coder:1.5b"


def _load_core():
    # Existing analyzers stay the single source of behavior for both the API and CLI.
    from architecture import build_architecture_overview
    from dependency_graph import build_dependency_graph
    from repo_analysis import analyze_repository
    return analyze_repository, build_dependency_graph, build_architecture_overview


def _cache_root(root: Path) -> Path:
    return root / ".codebase-intel"


def _save_analysis(root: Path, analysis: Any, graph: Any, overview: Any) -> str:
    import uuid
    cache = _cache_root(root)
    cache.mkdir(exist_ok=True)
    project_id = uuid.uuid5(uuid.NAMESPACE_URL, str(root.resolve())).hex
    payload = {
        "project_id": project_id,
        "root": str(root.resolve()),
        "analysis": analysis.model_dump(mode="json"),
        "dependencies": graph.model_dump(mode="json"),
        "architecture": overview.model_dump(mode="json"),
    }
    temporary = cache / "analysis.json.tmp"
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temporary.replace(cache / "analysis.json")
    typer.echo("Cache: .codebase-intel/ (add this folder to .gitignore)")
    return project_id


def _progress(message: str) -> None:
    typer.echo(f"[codebase-intel] {message}", err=True)


def _analysis_summary(root: Path, analysis: Any, overview: Any) -> dict[str, Any]:
    files = [file.model_dump(mode="json") for file in analysis.files]
    entries = []
    for file in analysis.files:
        for point in file.entry_points:
            entries.append({
                "path": file.path,
                "label": "Filename suggests" if point.confidence == "medium" else "Code indicates",
                "reason": point.reason,
                "line": point.line,
            })
    return {
        "project": root.name,
        "path": str(root.resolve()),
        "files": len(scan_files(root)),
        "python_files": analysis.file_count,
        "parsed": analysis.parsed_file_count,
        "issues": [{"path": f.path, "line": f.error_line, "message": f.error} for f in analysis.files if f.error],
        "entry_points": entries,
        "most_referenced": [item.model_dump(mode="json") for item in overview.most_referenced_files[:10]],
        "files_detail": files,
    }


def _print_analysis(data: dict[str, Any]) -> None:
    typer.echo(f"Project: {data['project']} ({data['path']})")
    typer.echo(f"Files: {data['files']} supported · {data['python_files']} Python · {data['parsed']} parsed · {len(data['issues'])} issues")
    typer.echo("\nEntry points:")
    if data["entry_points"]:
        for item in data["entry_points"]:
            typer.echo(f"  {item['label']}: {item['path']} — {item['reason']}")
    else:
        typer.echo("  No common entry-point signals found.")
    typer.echo("\nMost referenced files:")
    if data["most_referenced"]:
        for item in data["most_referenced"]:
            typer.echo(f"  {item['path']} — {item['referenced_by_count']} imports")
    else:
        typer.echo("  No internal import references found.")
    typer.echo("\nParse issues:")
    if data["issues"]:
        for item in data["issues"]:
            line = f":{item['line']}" if item["line"] else ""
            typer.echo(f"  {item['path']}{line}: {item['message']}")
    else:
        typer.echo("  None")


@app.command()
def doctor() -> None:
    """Check Python and the locally installed Ollama model."""
    typer.echo(f"Python {sys.version.split()[0]}: {'OK' if sys.version_info >= (3, 13) else 'needs Python 3.13+'}")
    model = os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)
    try:
        response = httpx.get("http://127.0.0.1:11434/api/tags", timeout=2.0, trust_env=False)
        response.raise_for_status()
        models = {item.get("name") for item in response.json().get("models", [])}
        typer.echo("Ollama: reachable")
        typer.echo(f"Model {model}: {'installed' if model in models else 'missing'}")
        if model not in models:
            typer.echo(f"Fix: ollama pull {model}")
            raise typer.Exit(1)
    except (httpx.HTTPError, ValueError):
        typer.echo("Ollama: unavailable")
        typer.echo("Fix: install Ollama, start the Ollama app, then run:")
        typer.echo(f"  ollama pull {model}")
        raise typer.Exit(1)


def _graph_text(graph: Any, format_name: str) -> str:
    if format_name == "mermaid":
        lines = ["graph TD"]
        for edge in graph.edges:
            source = "n" + str(abs(hash(edge.source)))
            target = "n" + str(abs(hash(edge.target)))
            label = edge.module.replace('"', "'")
            lines.append(f'  {source}["{edge.source}"] -->|"{label}"| {target}["{edge.target}"]')
        return "\n".join(lines)
    quote = lambda value: '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'
    lines = ["digraph dependencies {"]
    for edge in graph.edges:
        lines.append(f"  {quote(edge.source)} -> {quote(edge.target)};")
    lines.append("}")
    return "\n".join(lines)


def _dashboard_requested(ui: bool, no_ui: bool) -> bool:
    if no_ui:
        return False
    if ui:
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    return typer.confirm("Open the full dashboard in your browser?", default=True)


@app.command()
def analyze(
    path: Path = typer.Argument(Path("."), exists=True, file_okay=False, readable=True),
    json_output: bool = typer.Option(False, "--json"),
    format: str = typer.Option("", "--format", help="Print dependency graph as mermaid or dot."),
    ui: bool = typer.Option(False, "--ui"),
    no_ui: bool = typer.Option(False, "--no-ui"),
) -> None:
    """Analyze a project folder without executing or changing its source files."""
    root = path.resolve()
    try:
        scanned = scan_files(root)
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2)
    if not scanned:
        typer.echo("No supported text files found.", err=True)
        raise typer.Exit(1)
    _progress(f"scanning {len(scanned)} supported files")
    analyze_repository, build_dependency_graph, build_architecture_overview = _load_core()
    analysis = analyze_repository("local", root)
    graph = build_dependency_graph("local", root, analysis)
    overview = build_architecture_overview("local", root)
    _save_analysis(root, analysis, graph, overview)
    data = _analysis_summary(root, analysis, overview)
    if format:
        if format not in {"mermaid", "dot"}:
            typer.echo("--format must be mermaid or dot", err=True)
            raise typer.Exit(2)
        _print_analysis(data)
        typer.echo("\nDependency graph:")
        typer.echo(_graph_text(graph, format))
    elif json_output:
        typer.echo(json.dumps(data, indent=2))
    else:
        _print_analysis(data)
    if format:
        return
    if _dashboard_requested(ui, no_ui):
        serve_project(root)


@app.command()
def ask(
    question: str,
    path: Path = typer.Option(Path("."), "--path", exists=True, file_okay=False),
    json_output: bool = typer.Option(False, "--json"),
    verbose: bool = typer.Option(False, "--verbose", help="Show retrieval and citation-check progress."),
) -> None:
    """Ask the local model a question grounded in verified source."""
    files = scan_files(path.resolve())
    if verbose:
        _progress(f"retrieving evidence from {len(files)} accepted files")
    from evidence_retrieval import retrieve_evidence, verify_citation
    from repository_qa import answer_repository_question
    evidence = retrieve_evidence("local", path.resolve(), question)
    if verbose:
        for item in evidence.evidence:
            _progress(f"tool: retrieve · file read: {item.path}:{item.line_start}-{item.line_end}")
    result = answer_repository_question("local", path.resolve(), question)
    if verbose:
        _progress("tool: local Ollama answer")
    citation_checks = []
    for item in result.citations:
        is_verified = verify_citation(path.resolve(), item)
        citation_checks.append((item, is_verified))
        if verbose:
            state = "verified" if is_verified else "rejected"
            _progress(f"citation {state}: {item.path}:{item.line_start}-{item.line_end}")
    verified = sum(is_verified for _, is_verified in citation_checks)
    rejected = len(citation_checks) - verified
    payload = {"answer": result.answer, "citations": [item.model_dump(mode="json") for item in result.citations], "verified_citations": verified, "rejected_citations": rejected, "insufficient_evidence": result.insufficient_evidence}
    if json_output:
        typer.echo(json.dumps(payload, indent=2))
    else:
        console = Console()
        console.print(Panel(result.answer, title="Repository answer", border_style="cyan", padding=(1, 2)))
        if citation_checks:
            console.print("\n[bold]Sources[/bold]")
            for citation, is_verified in citation_checks:
                marker = "[green]✓ verified[/green]" if is_verified else "[red]× rejected[/red]"
                console.print(f"  {marker}  {citation.path}:{citation.line_start}-{citation.line_end}")
        console.print(f"\n[green]{verified} verified[/green] · [red]{rejected} rejected[/red]")


@app.command()
def plan(
    change: str,
    path: Path = typer.Option(Path("."), "--path", exists=True, file_okay=False),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Create a local, evidence-backed change plan."""
    scan_files(path.resolve())
    from upgrade_planner import plan_repository_change
    _progress("tool: retrieve evidence")
    result = plan_repository_change("local", path.resolve(), change)
    for item in result.activity_log:
        _progress(item)
    for finding in result.verified_findings:
        for cite in finding.citations:
            _progress(f"citation verified: {cite.path}:{cite.line_start}-{cite.line_end}")
    if json_output:
        typer.echo(result.model_dump_json(indent=2))
        return
    typer.echo(result.impact_summary)
    typer.echo("\nVerified findings:")
    for item in result.verified_findings:
        typer.echo(f"- {item.finding} " + ", ".join(f"{cite.path}:{cite.line_start}-{cite.line_end}" for cite in item.citations))
    typer.echo("\nRecommendations:")
    for item in result.recommendations:
        typer.echo(f"- {item.recommendation}")
    typer.echo("\nAssumptions:")
    for item in result.assumptions:
        typer.echo(f"- {item}")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def serve_project(root: Path) -> None:
    """Start a loopback-only dashboard server for the analyzed project."""
    try:
        payload = json.loads((_cache_root(root) / "analysis.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        typer.echo(f"Run `codebase-intel analyze {root}` first: {exc}", err=True)
        raise typer.Exit(2)
    port = _free_port()
    token = os.urandom(32).hex()
    url = f"http://127.0.0.1:{port}/projects/{payload['project_id']}#token={token}"
    typer.echo(f"Dashboard: {url}")
    typer.echo("Press Ctrl+C to stop")
    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    from codebase_intel.server.app import run_server
    run_server(root, payload, token, port)


@app.command()
def serve(path: Path = typer.Argument(Path("."), exists=True, file_okay=False)) -> None:
    """Open the dashboard for a project already analyzed by this tool."""
    serve_project(path.resolve())


def main() -> None:
    app()
