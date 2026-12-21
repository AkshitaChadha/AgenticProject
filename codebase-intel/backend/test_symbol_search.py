import tempfile
import unittest
from pathlib import Path

from symbol_search import search_repository_symbols


class SymbolSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_searches_class_and_function_names_case_insensitively(self) -> None:
        (self.repository_root / "users.py").write_text(
            "class UserStore:\n    pass\n\ndef create_user():\n    pass\n",
            encoding="utf-8",
        )
        (self.repository_root / "broken.py").write_text("def invalid(:\n", encoding="utf-8")

        result = search_repository_symbols("a" * 32, self.repository_root, "USER")

        self.assertEqual(result.query, "USER")
        self.assertEqual(result.total, 2)
        self.assertEqual(
            [(item.name, item.kind, item.path, item.line) for item in result.results],
            [("UserStore", "class", "users.py", 1), ("create_user", "function", "users.py", 4)],
        )

    def test_kind_filter_and_blank_query(self) -> None:
        (self.repository_root / "sample.py").write_text(
            "class Worker:\n    def run_task(self):\n        pass\n", encoding="utf-8"
        )

        result = search_repository_symbols("b" * 32, self.repository_root, "run", "function")

        self.assertEqual(result.total, 1)
        self.assertEqual(result.results[0].name, "run_task")
        with self.assertRaises(ValueError):
            search_repository_symbols("b" * 32, self.repository_root, "   ")


if __name__ == "__main__":
    unittest.main()
