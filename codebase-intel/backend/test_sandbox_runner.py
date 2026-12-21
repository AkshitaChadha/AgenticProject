import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sandbox_runner import (
    MAX_CAPTURED_OUTPUT_BYTES,
    SandboxConfigurationError,
    _build_docker_command,
    run_generated_tests,
)


class FakeProcess:
    def __init__(self, output=b"Ran 1 test\nOK\n", return_code=0, running=False):
        self.stdout = io.BytesIO(output)
        self.returncode = None if running else return_code
        self._running = running
        self.killed = False

    def poll(self):
        return None if self._running else self.returncode

    def wait(self, timeout=None):
        self._running = False
        if self.returncode is None:
            self.returncode = 137 if self.killed else 0
        return self.returncode

    def kill(self):
        self.killed = True
        self._running = False
        self.returncode = 137


class SandboxRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp_dir.name) / ("a" * 32)
        self.repository_root = self.workspace / "files"
        self.tests_root = self.workspace / "generated-tests" / ("b" * 32)
        self.repository_root.mkdir(parents=True)
        self.tests_root.mkdir(parents=True)
        (self.repository_root / "math_utils.py").write_text("def add(a, b): return a + b\n", encoding="utf-8")
        (self.tests_root / "test_math_utils.py").write_text("import unittest\n", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_docker_command_has_fixed_offline_restrictions_and_read_only_mounts(self):
        command = _build_docker_command(
            "docker.exe", self.repository_root, self.tests_root, "codebase-intel-tests-example"
        )

        self.assertIn("--network=none", command)
        self.assertIn("--read-only", command)
        self.assertIn("--pull=never", command)
        self.assertIn("--cap-drop=ALL", command)
        self.assertIn("--memory=512m", command)
        self.assertEqual(
            command[-8:],
            ["python", "-m", "unittest", "discover", "-s", "/workspace/tests", "-p", "test_*.py"],
        )
        mounts = [command[index + 1] for index, arg in enumerate(command[:-1]) if arg == "--mount"]
        self.assertTrue(all(mount.endswith(",readonly") for mount in mounts))
        self.assertEqual(len(mounts), 2)

    def test_returns_passed_when_container_exits_zero(self):
        fake = FakeProcess()
        with patch("sandbox_runner.shutil.which", return_value="docker.exe"), patch(
            "sandbox_runner.subprocess.Popen", return_value=fake
        ):
            result = run_generated_tests(self.repository_root, self.tests_root)

        self.assertEqual(result.status, "passed")
        self.assertEqual(result.exit_code, 0)
        self.assertIn("Ran 1 test", result.output)

    def test_caps_captured_output(self):
        fake = FakeProcess(output=b"x" * (MAX_CAPTURED_OUTPUT_BYTES + 1))
        with patch("sandbox_runner.shutil.which", return_value="docker.exe"), patch(
            "sandbox_runner.subprocess.Popen", return_value=fake
        ):
            result = run_generated_tests(self.repository_root, self.tests_root)

        self.assertEqual(result.status, "output_limit")
        self.assertLessEqual(len(result.output.encode("utf-8")), MAX_CAPTURED_OUTPUT_BYTES + 100)

    def test_rejects_test_directory_outside_managed_upload_layout(self):
        unrelated = Path(self.temp_dir.name) / "other-tests"
        unrelated.mkdir()
        (unrelated / "test_bad.py").write_text("pass\n", encoding="utf-8")

        with self.assertRaises(SandboxConfigurationError):
            run_generated_tests(self.repository_root, unrelated)

    def test_reports_missing_docker_cli(self):
        with patch("sandbox_runner.shutil.which", return_value=None):
            result = run_generated_tests(self.repository_root, self.tests_root)

        self.assertEqual(result.status, "docker_unavailable")


if __name__ == "__main__":
    unittest.main()
