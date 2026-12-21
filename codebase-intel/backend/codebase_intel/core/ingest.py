"""Bounded, defensive ZIP upload and extraction for Python repositories."""

from __future__ import annotations

import codecs
import shutil
import stat
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_BYTES = 50 * 1024 * 1024
MAX_FILES = 2_000
UPLOAD_TTL_SECONDS = 3 * 60 * 60
READ_CHUNK_BYTES = 64 * 1024

SKIP_DIRECTORY_NAMES = {".git", "node_modules", "venv", ".venv", "__pycache__"}
TEXT_EXTENSIONS = {
    ".py", ".pyi", ".md", ".rst", ".txt", ".toml", ".ini", ".cfg",
    ".conf", ".yaml", ".yml", ".json", ".xml", ".sql", ".sh", ".ps1",
    ".bat", ".cmd", ".js", ".jsx", ".ts", ".tsx", ".html", ".css",
    ".scss", ".sass", ".ipynb", ".gitignore", ".gitattributes",
    ".dockerignore", ".editorconfig",
}
TEXT_FILENAMES = {"readme", "license", "dockerfile", "makefile", ".gitignore"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".ppk"}
SECRET_NAMES = {
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials.json",
    "service-account.json",
}
WINDOWS_RESERVED_NAMES = {
    "con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


class UploadTooLarge(Exception):
    """The request body exceeded its byte limit."""


def _count_upload_chunk(current_size: int, chunk: bytes) -> int:
    """Increment the streamed body count and fail immediately past the cap."""
    new_size = current_size + len(chunk)
    if new_size > MAX_UPLOAD_BYTES:
        raise UploadTooLarge
    return new_size


class UnsafeArchive(Exception):
    """The archive is malformed or violates extraction limits."""


class FileTreeNode(BaseModel):
    name: str
    path: str
    kind: Literal["file", "directory"]
    children: list[FileTreeNode] = Field(default_factory=list)


class UploadResult(BaseModel):
    repository_id: str
    file_count: int
    python_file_count: int
    extracted_size_bytes: int
    files: list[str]
    tree: list[FileTreeNode]


@dataclass
class _TreeBuildNode:
    name: str
    path: str
    kind: Literal["file", "directory"]
    children: dict[str, _TreeBuildNode] = field(default_factory=dict)


def _build_file_tree(file_paths: list[str]) -> list[FileTreeNode]:
    """Turn accepted slash-separated paths into a sorted nested tree."""
    root = _TreeBuildNode(name="", path="", kind="directory")
    for file_path in file_paths:
        parts = file_path.split("/")
        parent = root
        for index, part in enumerate(parts):
            path = "/".join(parts[: index + 1])
            kind: Literal["file", "directory"] = "directory" if index < len(parts) - 1 else "file"
            key = part.casefold()
            child = parent.children.get(key)
            if child is None:
                child = _TreeBuildNode(name=part, path=path, kind=kind)
                parent.children[key] = child
            parent = child

    def to_models(parent: _TreeBuildNode) -> list[FileTreeNode]:
        ordered = sorted(
            parent.children.values(),
            key=lambda node: (node.kind != "directory", node.name.casefold()),
        )
        return [
            FileTreeNode(
                name=node.name,
                path=node.path,
                kind=node.kind,
                children=to_models(node) if node.kind == "directory" else [],
            )
            for node in ordered
        ]

    return to_models(root)


def _safe_parts(filename: str) -> tuple[str, ...]:
    """Validate a ZIP path using both POSIX and Windows path rules."""
    normalized = filename.replace("\\", "/")
    if not normalized or normalized.startswith("/") or "\x00" in normalized:
        raise UnsafeArchive("Archive contains an absolute or empty path")

    trimmed = normalized[:-1] if normalized.endswith("/") else normalized
    parts = tuple(PurePosixPath(trimmed).parts)
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise UnsafeArchive("Archive contains an unsafe path component")
    for part in parts:
        if any(char in part for char in '<>:"|?*') or part.endswith((" ", ".")):
            raise UnsafeArchive("Archive contains a path that is unsafe on Windows")
        if part.split(".", 1)[0].casefold() in WINDOWS_RESERVED_NAMES:
            raise UnsafeArchive("Archive contains a reserved Windows file name")
        if any(ord(char) < 32 for char in part):
            raise UnsafeArchive("Archive contains a control character in a path")
    return parts


def _should_skip(parts: tuple[str, ...]) -> bool:
    lowered = tuple(part.casefold() for part in parts)
    basename = lowered[-1]
    if any(part in SKIP_DIRECTORY_NAMES for part in lowered[:-1]):
        return True
    if basename.startswith(".env") or basename in SECRET_NAMES:
        return True
    if Path(basename).suffix in SECRET_SUFFIXES:
        return True
    return False


def _is_supported_text_file(parts: tuple[str, ...]) -> bool:
    basename = parts[-1].casefold()
    return basename in TEXT_FILENAMES or Path(basename).suffix in TEXT_EXTENSIONS


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return stat.S_ISLNK(mode)


def extract_zip_archive(archive_path: Path, output_dir: Path) -> UploadResult:
    """Extract only safe, likely-text files; enforce limits before and while copying."""
    output_dir.mkdir(parents=True, exist_ok=False)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            entries = archive.infolist()
            file_entries = [entry for entry in entries if not entry.is_dir()]
            if len(file_entries) > MAX_FILES:
                raise UnsafeArchive(f"Archive has more than {MAX_FILES} files")

            seen_paths: set[str] = set()
            planned: list[tuple[zipfile.ZipInfo, tuple[str, ...]]] = []
            declared_total = 0
            for info in entries:
                parts = _safe_parts(info.filename)
                if info.is_dir():
                    continue
                normalized_key = "/".join(parts).casefold()
                if normalized_key in seen_paths:
                    raise UnsafeArchive("Archive contains duplicate file paths")
                seen_paths.add(normalized_key)

                if info.flag_bits & 0x1:
                    raise UnsafeArchive("Password-protected ZIP files are not supported")
                if _is_symlink(info) or _should_skip(parts) or not _is_supported_text_file(parts):
                    continue
                if info.file_size < 0:
                    raise UnsafeArchive("Archive contains an invalid file size")
                declared_total += info.file_size
                if declared_total > MAX_EXTRACTED_BYTES:
                    raise UnsafeArchive("Archive expands beyond the 50 MB extraction limit")
                planned.append((info, parts))

            written_total = 0
            extracted: list[str] = []
            for info, parts in planned:
                target = output_dir.joinpath(*parts)
                resolved = target.resolve()
                root_resolved = output_dir.resolve()
                if not resolved.is_relative_to(root_resolved):
                    raise UnsafeArchive("Archive path escapes its extraction directory")
                target.parent.mkdir(parents=True, exist_ok=True)

                decoder = codecs.getincrementaldecoder("utf-8")("strict")
                file_written = 0
                is_text = True
                try:
                    with archive.open(info, "r") as source, target.open("xb") as destination:
                        while chunk := source.read(READ_CHUNK_BYTES):
                            if b"\x00" in chunk:
                                is_text = False
                                break
                            decoder.decode(chunk, final=False)
                            file_written += len(chunk)
                            written_total += len(chunk)
                            if written_total > MAX_EXTRACTED_BYTES:
                                raise UnsafeArchive("Archive expands beyond the 50 MB extraction limit")
                            destination.write(chunk)
                        if is_text:
                            decoder.decode(b"", final=True)
                except UnicodeDecodeError:
                    is_text = False
                except (NotImplementedError, RuntimeError, zipfile.BadZipFile, OSError) as exc:
                    raise UnsafeArchive("Archive contains a damaged or unsupported file") from exc

                if not is_text:
                    target.unlink(missing_ok=True)
                    written_total -= file_written
                    continue
                extracted.append("/".join(parts))

            return UploadResult(
                repository_id=output_dir.parent.name,
                file_count=len(extracted),
                python_file_count=sum(Path(name).suffix.lower() in {".py", ".pyi"} for name in extracted),
                extracted_size_bytes=written_total,
                files=sorted(extracted),
                tree=_build_file_tree(sorted(extracted)),
            )
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError) as exc:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise UnsafeArchive("The uploaded file is not a valid ZIP archive") from exc
    except Exception:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise



