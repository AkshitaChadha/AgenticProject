"""Read supported repository files without following links or executing code."""

from __future__ import annotations

import os
from pathlib import Path

SKIP_DIRS = {".git", ".hg", ".svn", "venv", ".venv", "env", ".env", ".codebase-intel", "node_modules", "__pycache__"}
SKIP_NAMES = {"credentials", "credentials.json", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".ppk", ".secret"}
TEXT_EXTENSIONS = {
    ".py", ".pyi", ".md", ".rst", ".txt", ".toml", ".ini", ".cfg", ".conf",
    ".yaml", ".yml", ".json", ".xml", ".sql", ".sh", ".ps1", ".bat", ".cmd",
    ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss", ".sass", ".ipynb",
    ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig",
}
TEXT_NAMES = {"readme", "license", "dockerfile", "makefile", ".gitignore"}
MAX_FILES = 2_000
MAX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024


class ScanLimitError(ValueError):
    """A project exceeds the supported read-only scan limits."""


def is_skipped_path(path: Path) -> bool:
    name = path.name.casefold()
    return (
        name.startswith(".env")
        or name in SKIP_NAMES
        or path.suffix.casefold() in SECRET_SUFFIXES
        or any(part.casefold() in SKIP_DIRS for part in path.parts)
    )


def scan_files(root: Path) -> list[Path]:
    """Return accepted regular files while refusing symlinks and enforcing caps."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Project path is not a directory: {root}")
    found: list[Path] = []
    total = 0
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        dirnames[:] = [
            name for name in sorted(dirnames, key=str.casefold)
            if name.casefold() not in SKIP_DIRS and not name.casefold().startswith(".venv-") and not (current_path / name).is_symlink()
        ]
        for name in sorted(filenames, key=str.casefold):
            path = current_path / name
            if path.is_symlink() or is_skipped_path(path):
                continue
            if name.casefold() not in TEXT_NAMES and path.suffix.casefold() not in TEXT_EXTENSIONS:
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_BYTES and path.suffix.casefold() not in {".py", ".pyi"}:
                continue
            found.append(path)
            total += size
            if len(found) > MAX_FILES:
                raise ScanLimitError(f"Project contains more than {MAX_FILES} supported files")
            if total > MAX_TOTAL_BYTES:
                raise ScanLimitError("Supported project files exceed the 50 MB scan limit")
    return sorted(found, key=lambda item: item.relative_to(root).as_posix().casefold())

