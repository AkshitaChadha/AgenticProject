import tempfile
import unittest
from pathlib import Path

from evidence_retrieval import CodeEvidence, retrieve_evidence, verify_citation


class EvidenceRetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_retrieves_matching_snippet_with_verified_path_and_lines(self) -> None:
        source = "import hashlib\n\ndef hash_password(value):\n    return hashlib.sha256(value.encode()).hexdigest()\n"
        (self.repository_root / "auth.py").write_text(source, encoding="utf-8")

        result = retrieve_evidence("a" * 32, self.repository_root, "Where is password hashed?")

        self.assertGreater(result.evidence_count, 0)
        evidence = result.evidence[0]
        self.assertEqual(evidence.path, "auth.py")
        self.assertTrue(evidence.verified)
        self.assertTrue(verify_citation(self.repository_root, evidence))
        self.assertIn("hash_password", evidence.snippet)

    def test_returns_explicit_no_evidence_message_for_unmatched_terms(self) -> None:
        (self.repository_root / "app.py").write_text("def start():\n    return True\n", encoding="utf-8")

        result = retrieve_evidence("b" * 32, self.repository_root, "where is quantum encryption implemented")

        self.assertEqual(result.evidence, [])
        self.assertIn("Do not answer", result.no_evidence_message)

    def test_verifier_rejects_wrong_line_range_and_parent_path(self) -> None:
        (self.repository_root / "sample.py").write_text("def run(): pass\n", encoding="utf-8")
        wrong_line = CodeEvidence(
            path="sample.py", line_start=2, line_end=2, snippet="def run(): pass", matched_terms=["run"]
        )
        traversal = CodeEvidence(
            path="../outside.py", line_start=1, line_end=1, snippet="x", matched_terms=["x"]
        )

        self.assertFalse(verify_citation(self.repository_root, wrong_line))
        self.assertFalse(verify_citation(self.repository_root, traversal))

    def test_rejects_questions_without_searchable_terms(self) -> None:
        with self.assertRaises(ValueError):
            retrieve_evidence("c" * 32, self.repository_root, "What is it?")


if __name__ == "__main__":
    unittest.main()
