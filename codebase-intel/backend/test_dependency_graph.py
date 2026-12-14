import tempfile
import unittest
from pathlib import Path

from dependency_graph import build_dependency_graph


class DependencyGraphTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_maps_absolute_and_relative_imports_to_project_files(self) -> None:
        package = self.repository_root / "pkg"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "main.py").write_text(
            "from . import helpers\nfrom pkg.models import User\nimport json\n",
            encoding="utf-8",
        )
        (package / "helpers.py").write_text("def help_user(): pass\n", encoding="utf-8")
        (package / "models.py").write_text("class User: pass\n", encoding="utf-8")

        graph = build_dependency_graph("a" * 32, self.repository_root)

        self.assertEqual(len(graph.nodes), 4)
        self.assertEqual(
            [(edge.source, edge.target, edge.line) for edge in graph.edges],
            [("pkg/main.py", "pkg/helpers.py", 1), ("pkg/main.py", "pkg/models.py", 2)],
        )
        self.assertEqual(graph.unresolved_import_count, 1)

    def test_keeps_syntax_error_files_as_unparsed_nodes(self) -> None:
        (self.repository_root / "broken.py").write_text("def bad(:\n", encoding="utf-8")

        graph = build_dependency_graph("b" * 32, self.repository_root)

        self.assertEqual([(node.path, node.parsed) for node in graph.nodes], [("broken.py", False)])
        self.assertEqual(graph.edges, [])


if __name__ == "__main__":
    unittest.main()
