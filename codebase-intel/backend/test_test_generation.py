import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_generation import (
    GeneratedTestFile,
    GeneratedTestSuite,
    generate_repository_tests,
)


class TestGenerationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_dir = Path(self.temp_dir.name) / ("a" * 32)
        self.repository_root = self.upload_dir / "files"
        self.repository_root.mkdir(parents=True)
        (self.repository_root / "service.py").write_text(
            "def normalize_name(name):\n    return name.strip().title()\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_generates_separate_test_file_with_verified_source_citation(self):
        generated = GeneratedTestSuite(files=[GeneratedTestFile(
            filename="test_service.py",
            content=(
                "import unittest\nfrom service import normalize_name\n\n"
                "class NormalizeNameTests(unittest.TestCase):\n"
                "    def test_strips_spaces_and_title_cases(self):\n"
                "        self.assertEqual(normalize_name('  ada lovelace  '), 'Ada Lovelace')\n"
            ),
            source_ids=["S1"],
        )])

        with patch("test_generation._generate_test_suite", return_value=generated):
            result = generate_repository_tests(
                "a" * 32,
                self.repository_root,
                "Generate a test for normalize_name",
            )

        self.assertFalse(result.insufficient_evidence)
        self.assertEqual(result.files[0].filename, "test_service.py")
        self.assertEqual(result.files[0].citations[0].path, "service.py")
        self.assertTrue((self.upload_dir / "generated-tests" / result.run_id / "test_service.py").is_file())
        self.assertEqual(
            (self.repository_root / "service.py").read_text(encoding="utf-8"),
            "def normalize_name(name):\n    return name.strip().title()\n",
        )
        self.assertTrue(any("local Ollama" in item for item in result.activity_log))

    def test_no_matching_evidence_skips_local_model(self):
        with patch("test_generation._generate_test_suite") as generate:
            result = generate_repository_tests(
                "b" * 32,
                self.repository_root,
                "Generate tests for quantum encryption",
            )

        generate.assert_not_called()
        self.assertTrue(result.insufficient_evidence)
        self.assertIsNone(result.run_id)
        self.assertEqual(result.files, [])

    def test_invalid_syntax_is_not_saved(self):
        generated = GeneratedTestSuite(files=[GeneratedTestFile(
            filename="test_service.py",
            content="def test_broken(:\n    pass\n",
            source_ids=["S1"],
        )])

        with patch("test_generation._generate_test_suite", return_value=generated):
            result = generate_repository_tests(
                "c" * 32,
                self.repository_root,
                "Generate a test for normalize_name",
            )

        self.assertTrue(result.insufficient_evidence)
        self.assertIsNone(result.run_id)
        self.assertEqual(result.files, [])
        self.assertFalse((self.upload_dir / "generated-tests").exists())

    def test_invalid_citation_ids_are_not_saved(self):
        generated = GeneratedTestSuite(files=[GeneratedTestFile(
            filename="test_service.py",
            content="import unittest\n",
            source_ids=["S99"],
        )])

        with patch("test_generation._generate_test_suite", return_value=generated):
            result = generate_repository_tests(
                "d" * 32,
                self.repository_root,
                "Generate a test for normalize_name",
            )

        self.assertTrue(result.insufficient_evidence)
        self.assertIsNone(result.run_id)
        self.assertEqual(result.files, [])


if __name__ == "__main__":
    unittest.main()
