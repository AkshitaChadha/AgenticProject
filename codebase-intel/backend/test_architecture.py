import tempfile
import unittest
from pathlib import Path

from architecture import build_architecture_overview


class ArchitectureOverviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_summarizes_areas_imports_and_entry_point_clues(self) -> None:
        package = self.repository_root / "pkg"
        scripts = self.repository_root / "scripts"
        package.mkdir()
        scripts.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "service.py").write_text("def serve(): pass\n", encoding="utf-8")
        (package / "api.py").write_text(
            "from pkg.service import serve\n", encoding="utf-8"
        )
        (scripts / "cli.py").write_text(
            'if __name__ == "__main__":\n    print("run")\n', encoding="utf-8"
        )

        overview = build_architecture_overview("a" * 32, self.repository_root)

        self.assertEqual(overview.python_file_count, 4)
        self.assertEqual(overview.parsed_file_count, 4)
        self.assertEqual(overview.issue_count, 0)
        self.assertEqual(overview.internal_import_count, 1)
        self.assertEqual(overview.likely_entry_points, ["scripts/cli.py"])
        self.assertEqual(overview.most_referenced_files[0].path, "pkg/service.py")
        self.assertEqual(
            [(component.name, component.file_count) for component in overview.components],
            [("pkg", 3), ("scripts", 1)],
        )

    def test_counts_python_parse_issues(self) -> None:
        (self.repository_root / "bad.py").write_text("def broken(:\n", encoding="utf-8")

        overview = build_architecture_overview("b" * 32, self.repository_root)

        self.assertEqual(overview.python_file_count, 1)
        self.assertEqual(overview.parsed_file_count, 0)
        self.assertEqual(overview.issue_count, 1)


if __name__ == "__main__":
    unittest.main()
