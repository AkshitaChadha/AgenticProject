"""Run generated unittest files in a constrained local Docker container."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PYTHON_SANDBOX_IMAGE = "python:3.13.18-slim-bookworm"
MAX_TEST_RUNTIME_SECONDS = 30
MAX_CAPTURED_OUTPUT_BYTES = 64 * 1024
CONTAINER_MEMORY_LIMIT = "512m"
CONTAINER_CPU_LIMIT = "1.0"
CONTAINER_PROCESS_LIMIT = "64"
GENERATED_TEST_DIRECTORY_NAME = "generated-tests"
MAX_GENERATED_TEST_FILES = 10
MAX_GENERATED_TEST_FILE_BYTES = 32 * 1024

SandboxStatus = Literal["passed", "failed", "timed_out", "output_limit", "docker_unavailable", "docker_error"]


@dataclass(frozen=True)
class SandboxResult:
    status: SandboxStatus
    exit_code: int | None
    output: str


class SandboxConfigurationError(ValueError):
    pass


def _validate_workspace(repository_root: Path, tests_root: Path) -> tuple[Path, Path]:
    if repository_root.is_symlink() or tests_root.is_symlink():
        raise SandboxConfigurationError("Sandbox mount directories cannot be symbolic links")
    try:
        repository = repository_root.resolve(strict=True)
        tests = tests_root.resolve(strict=True)
    except OSError as exc:
        raise SandboxConfigurationError("The repository or generated test directory is missing") from exc
    if not repository.is_dir() or not tests.is_dir():
        raise SandboxConfigurationError("The repository and generated test paths must be directories")
    if repository.name != "files" or tests.parent.name != GENERATED_TEST_DIRECTORY_NAME:
        raise SandboxConfigurationError("Sandbox paths must use the managed upload workspace layout")
    if repository.parent != tests.parent.parent:
        raise SandboxConfigurationError("Repository source and generated tests must belong to the same upload")
    if not re.fullmatch(r"[a-f0-9]{32}", tests.name):
        raise SandboxConfigurationError("Generated test runs must use a random run ID")
    if "," in str(repository) or "," in str(tests):
        raise SandboxConfigurationError("Sandbox paths cannot contain commas")

    test_files = list(tests.glob("test_*.py"))
    if not test_files:
        raise SandboxConfigurationError("No generated test_*.py files were found")
    if len(test_files) > MAX_GENERATED_TEST_FILES:
        raise SandboxConfigurationError("Too many generated test files")
    for test_file in test_files:
        if test_file.is_symlink() or not test_file.is_file() or not test_file.resolve().is_relative_to(tests):
            raise SandboxConfigurationError("Generated tests must be regular files inside the test directory")
        if test_file.stat().st_size > MAX_GENERATED_TEST_FILE_BYTES:
            raise SandboxConfigurationError("A generated test file exceeds the size limit")
    return repository, tests


def _build_docker_command(
    docker_executable: str,
    repository_root: Path,
    tests_root: Path,
    container_name: str,
) -> list[str]:
    return [
        docker_executable,
        "run",
        "--pull=never",
        "--name",
        container_name,
        "--rm",
        "--init",
        "--network=none",
        f"--cpus={CONTAINER_CPU_LIMIT}",
        f"--memory={CONTAINER_MEMORY_LIMIT}",
        f"--memory-swap={CONTAINER_MEMORY_LIMIT}",
        f"--pids-limit={CONTAINER_PROCESS_LIMIT}",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--user=65534:65534",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--env=PYTHONDONTWRITEBYTECODE=1",
        "--env=HOME=/tmp",
        "--mount",
        f"type=bind,source={repository_root},target=/workspace/repository,readonly",
        "--mount",
        f"type=bind,source={tests_root},target=/workspace/tests,readonly",
        "--workdir=/workspace/repository",
        PYTHON_SANDBOX_IMAGE,
        "python",
        "-m",
        "unittest",
        "discover",
        "-s",
        "/workspace/tests",
        "-p",
        "test_*.py",
    ]


def _force_remove_container(docker_executable: str, container_name: str) -> None:
    try:
        subprocess.run(
            [docker_executable, "rm", "--force", container_name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def _capture_output(pipe, output: bytearray, overflow: threading.Event) -> None:
    while True:
        chunk = pipe.read(4096)
        if not chunk:
            return
        available = MAX_CAPTURED_OUTPUT_BYTES - len(output)
        if available > 0:
            output.extend(chunk[:available])
        if len(chunk) > max(available, 0):
            overflow.set()


def run_generated_tests(repository_root: Path, tests_root: Path) -> SandboxResult:
    """Run only unittest discovery with fixed, restrictive Docker options."""
    repository, tests = _validate_workspace(repository_root, tests_root)
    docker_executable = shutil.which("docker") or shutil.which("docker.exe")
    if not docker_executable:
        return SandboxResult(
            status="docker_unavailable",
            exit_code=None,
            output="Docker CLI was not found. Restart the backend after Docker Desktop installation.",
        )

    container_name = f"codebase-intel-tests-{uuid.uuid4().hex}"
    command = _build_docker_command(docker_executable, repository, tests, container_name)
    output = bytearray()
    overflow = threading.Event()
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            shell=False,
        )
    except OSError:
        return SandboxResult(
            status="docker_unavailable",
            exit_code=None,
            output="Docker could not be started. Confirm Docker Desktop is running and restart the backend.",
        )

    assert process.stdout is not None
    reader = threading.Thread(
        target=_capture_output,
        args=(process.stdout, output, overflow),
        daemon=True,
    )
    reader.start()
    deadline = time.monotonic() + MAX_TEST_RUNTIME_SECONDS
    stopped_status: Literal["timed_out", "output_limit"] | None = None

    while process.poll() is None:
        if overflow.is_set():
            stopped_status = "output_limit"
            break
        if time.monotonic() >= deadline:
            stopped_status = "timed_out"
            break
        time.sleep(0.05)

    if stopped_status is not None:
        _force_remove_container(docker_executable, container_name)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    else:
        process.wait()

    reader.join(timeout=2)
    output_text = output.decode("utf-8", errors="replace")
    if overflow.is_set():
        output_text += "\n[Output truncated at 64 KiB.]"
        if stopped_status is None:
            stopped_status = "output_limit"
    if stopped_status is not None:
        return SandboxResult(status=stopped_status, exit_code=process.returncode, output=output_text)

    if process.returncode == 0:
        return SandboxResult(status="passed", exit_code=0, output=output_text)
    if "pull access denied" in output_text.lower() or "image is not present locally" in output_text.lower():
        return SandboxResult(
            status="docker_error",
            exit_code=process.returncode,
            output="The pinned Python image is not available locally. Pull it manually, then retry.",
        )
    return SandboxResult(status="failed", exit_code=process.returncode, output=output_text)
