"""Read Python source as syntax trees without executing repository code."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from safe_ingest import UPLOAD_ROOT

router = APIRouter()
MAX_ANALYSIS_FILE_BYTES = 2 * 1024 * 1024
REPOSITORY_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class SymbolInfo(BaseModel):
    name: str
    line: int


class ImportInfo(BaseModel):
    module: str
    line: int


class EntryPointInfo(BaseModel):
    kind: Literal["script", "web_app", "conventional_name"]
    reason: str
    confidence: Literal["high", "medium"]
    line: int | None = None


class PythonFileAnalysis(BaseModel):
    path: str
    imports: list[ImportInfo]
    classes: list[SymbolInfo]
    functions: list[SymbolInfo]
    entry_points: list[EntryPointInfo]
    error: str | None = None
    error_line: int | None = None


class RepositoryAnalysis(BaseModel):
    repository_id: str
    file_count: int
    parsed_file_count: int
    error_count: int
    files: list[PythonFileAnalysis]


def _python_files(repository_root: Path) -> list[Path]:
    """Find extracted Python source files without following symlinks."""
    root = repository_root.resolve()
    files = [
        path
        for pattern in ("*.py", "*.pyi")
        for path in repository_root.rglob(pattern)
        if not path.is_symlink() and path.resolve().is_relative_to(root)
    ]
    return sorted(files, key=lambda path: path.relative_to(repository_root).as_posix().casefold())


def _syntax_error(path: str, message: str, line: int | None = None) -> PythonFileAnalysis:
    return PythonFileAnalysis(
        path=path,
        imports=[],
        classes=[],
        functions=[],
        entry_points=[],
        error=message,
        error_line=line,
    )


def _analyze_file(repository_root: Path, source_path: Path) -> PythonFileAnalysis:
    relative_path = source_path.relative_to(repository_root).as_posix()
    try:
        if source_path.stat().st_size > MAX_ANALYSIS_FILE_BYTES:
            return _syntax_error(relative_path, "Skipped: Python file exceeds the 2 MB analysis limit")
        source_bytes = source_path.read_bytes()
    except OSError as exc:
        return _syntax_error(relative_path, f"Could not read file: {exc.strerror or 'I/O error'}")

    if len(source_bytes) > MAX_ANALYSIS_FILE_BYTES:
        return _syntax_error(relative_path, "Skipped: Python file exceeds the 2 MB analysis limit")

    try:
        source = source_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return _syntax_error(relative_path, "Skipped: file is not valid UTF-8 text")

    try:
        tree = ast.parse(source, filename=relative_path)
    except SyntaxError as exc:
        return _syntax_error(relative_path, exc.msg, exc.lineno)

    nodes = sorted(ast.walk(tree), key=lambda node: (getattr(node, "lineno", 0), getattr(node, "col_offset", 0)))
    imports: list[ImportInfo] = []
    classes: list[SymbolInfo] = []
    functions: list[SymbolInfo] = []
    entry_points: list[EntryPointInfo] = []
    filename_kinds = {
        "main.py": "Application-style filename",
        "app.py": "Application-style filename",
        "server.py": "Server-style filename",
        "manage.py": "Django-style management filename",
        "wsgi.py": "WSGI server filename",
        "asgi.py": "ASGI server filename",
        "cli.py": "Command-line interface filename",
        "run.py": "Runner-style filename",
        "__main__.py": "Python package launch filename",
    }
    filename_reason = filename_kinds.get(source_path.name.casefold())
    if filename_reason:
        entry_points.append(
            EntryPointInfo(kind="conventional_name", reason=filename_reason, confidence="medium")
        )

    imported_framework_names: dict[str, str] = {}
    module_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in {"fastapi", "flask", "starlette"}:
            for alias in node.names:
                if alias.name in {"FastAPI", "Flask", "Starlette"}:
                    imported_framework_names[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in {"fastapi", "flask", "starlette"}:
                    module_aliases[alias.asname or alias.name] = alias.name

        if isinstance(node, ast.If) and _is_main_guard(node.test):
            entry_points.append(
                EntryPointInfo(
                    kind="script",
                    reason='Contains an `if __name__ == "__main__"` launch guard',
                    confidence="high",
                    line=node.lineno,
                )
            )
        for target, value in _assignment_values(node):
            if not isinstance(target, ast.Name) or not isinstance(value, ast.Call):
                continue
            constructor = value.func
            constructor_name = (
                imported_framework_names.get(constructor.id)
                if isinstance(constructor, ast.Name)
                else None
            )
            module_constructor = False
            if isinstance(constructor, ast.Attribute) and isinstance(constructor.value, ast.Name):
                imported_module = module_aliases.get(constructor.value.id)
                if imported_module and constructor.attr in {"FastAPI", "Flask", "Starlette"}:
                    constructor_name = constructor.attr
                    module_constructor = True
            known_framework_constructor = constructor_name in {"FastAPI", "Flask", "Starlette"}
            if known_framework_constructor and (constructor_name is not None or module_constructor):
                entry_points.append(
                    EntryPointInfo(
                        kind="web_app",
                        reason=f"Creates a {constructor_name} application in `{target.id}`",
                        confidence="high",
                        line=value.lineno,
                    )
                )

    for node in nodes:
        if isinstance(node, ast.Import):
            imports.extend(ImportInfo(module=alias.name, line=node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            relative_prefix = "." * node.level
            if node.module is None and node.level:
                imports.extend(
                    ImportInfo(module=f"{relative_prefix}{alias.name}", line=node.lineno)
                    for alias in node.names
                )
            else:
                imports.append(ImportInfo(module=f"{relative_prefix}{node.module or ''}", line=node.lineno))
        elif isinstance(node, ast.ClassDef):
            classes.append(SymbolInfo(name=node.name, line=node.lineno))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(SymbolInfo(name=node.name, line=node.lineno))

    return PythonFileAnalysis(
        path=relative_path,
        imports=imports,
        classes=classes,
        functions=functions,
        entry_points=entry_points,
    )


def _is_main_guard(test: ast.expr) -> bool:
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 or len(test.comparators) != 1:
        return False
    left, right = test.left, test.comparators[0]
    return (
        isinstance(test.ops[0], ast.Eq)
        and (
            isinstance(left, ast.Name)
            and left.id == "__name__"
            and isinstance(right, ast.Constant)
            and right.value == "__main__"
            or isinstance(right, ast.Name)
            and right.id == "__name__"
            and isinstance(left, ast.Constant)
            and left.value == "__main__"
        )
    )


def _assignment_values(node: ast.AST) -> list[tuple[ast.expr, ast.expr]]:
    if isinstance(node, ast.Assign):
        return [(target, node.value) for target in node.targets]
    if isinstance(node, ast.AnnAssign):
        return [(node.target, node.value)] if node.value is not None else []
    return []


def analyze_repository(repository_id: str, repository_root: Path) -> RepositoryAnalysis:
    """Parse every extracted Python file, returning file-level errors as data."""
    source_paths = _python_files(repository_root)
    files = [_analyze_file(repository_root, path) for path in source_paths]
    error_count = sum(file.error is not None for file in files)
    return RepositoryAnalysis(
        repository_id=repository_id,
        file_count=len(files),
        parsed_file_count=len(files) - error_count,
        error_count=error_count,
        files=files,
    )


@router.get("/repositories/{repository_id}/analysis", response_model=RepositoryAnalysis)
def get_repository_analysis(repository_id: str) -> RepositoryAnalysis:
    if not REPOSITORY_ID_PATTERN.fullmatch(repository_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    repository_root = UPLOAD_ROOT / repository_id / "files"
    if not repository_root.is_dir():
        raise HTTPException(status_code=404, detail="Repository not found or upload has expired")

    return analyze_repository(repository_id, repository_root)
