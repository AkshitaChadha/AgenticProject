import tempfile
import unittest
from pathlib import Path

from repo_analysis import analyze_repository


class RepositoryAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_collects_imports_classes_and_functions_without_execution(self) -> None:
        (self.repository_root / "sample.py").write_text(
            "import json\nfrom .models import User\nfrom . import helpers\n\nclass Store:\n    pass\n\ndef load_data():\n    return json.loads('{}')\n",
            encoding="utf-8",
        )

        result = analyze_repository("a" * 32, self.repository_root)

        self.assertEqual(result.file_count, 1)
        self.assertEqual(result.parsed_file_count, 1)
        self.assertEqual(result.error_count, 0)
        self.assertEqual(
            [(item.module, item.line) for item in result.files[0].imports],
            [("json", 1), (".models", 2), (".helpers", 3)],
        )
        self.assertEqual([(item.name, item.line) for item in result.files[0].classes], [("Store", 5)])
        self.assertEqual([(item.name, item.line) for item in result.files[0].functions], [("load_data", 8)])

    def test_reports_syntax_error_and_continues_with_other_files(self) -> None:
        (self.repository_root / "broken.py").write_text("def unfinished(:\n", encoding="utf-8")
        (self.repository_root / "good.pyi").write_text("class User: ...\n", encoding="utf-8")
        (self.repository_root / "notes.md").write_text("not Python", encoding="utf-8")

        result = analyze_repository("b" * 32, self.repository_root)

        self.assertEqual(result.file_count, 2)
        self.assertEqual(result.parsed_file_count, 1)
        self.assertEqual(result.error_count, 1)
        broken = next(file for file in result.files if file.path == "broken.py")
        self.assertEqual(broken.error_line, 1)
        self.assertIn("invalid syntax", broken.error)
        stub = next(file for file in result.files if file.path == "good.pyi")
        self.assertEqual(stub.classes[0].name, "User")

    def test_skips_python_files_over_analysis_limit_with_a_file_error(self) -> None:
        from repo_analysis import MAX_ANALYSIS_FILE_BYTES

        (self.repository_root / "large.py").write_bytes(b"#" * (MAX_ANALYSIS_FILE_BYTES + 1))

        result = analyze_repository("c" * 32, self.repository_root)

        self.assertEqual(result.file_count, 1)
        self.assertEqual(result.parsed_file_count, 0)
        self.assertIn("2 MB analysis limit", result.files[0].error)

    def test_detects_main_guard_and_imported_fastapi_app(self) -> None:
        (self.repository_root / "worker.py").write_text(
            'def run(): pass\n\nif __name__ == "__main__":\n    run()\n',
            encoding="utf-8",
        )
        (self.repository_root / "api.py").write_text(
            "from fastapi import FastAPI as API\napp = API()\n",
            encoding="utf-8",
        )

        result = analyze_repository("d" * 32, self.repository_root)

        worker = next(file for file in result.files if file.path == "worker.py")
        self.assertEqual(worker.entry_points[0].kind, "script")
        self.assertEqual(worker.entry_points[0].line, 3)
        self.assertEqual(worker.entry_points[0].confidence, "high")
        api = next(file for file in result.files if file.path == "api.py")
        self.assertEqual(api.entry_points[0].kind, "web_app")
        self.assertIn("FastAPI", api.entry_points[0].reason)

    def test_conventional_filename_is_reported_as_medium_confidence(self) -> None:
        (self.repository_root / "main.py").write_text("print('hello')\n", encoding="utf-8")

        result = analyze_repository("e" * 32, self.repository_root)

        self.assertEqual(result.files[0].entry_points[0].kind, "conventional_name")
        self.assertEqual(result.files[0].entry_points[0].confidence, "medium")


if __name__ == "__main__":
    unittest.main()
