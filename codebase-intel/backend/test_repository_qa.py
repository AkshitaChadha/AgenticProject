import tempfile
import unittest
from pathlib import Path

from repository_qa import (
    GeneratedAnswer,
    LocalModelConfigurationError,
    answer_repository_question,
)


class RepositoryQuestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)
        (self.repository_root / "auth.py").write_text(
            "import hashlib\n\ndef hash_password(value):\n    return hashlib.sha256(value.encode()).hexdigest()\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_answers_from_evidence_and_returns_only_verified_source_ids(self) -> None:
        captured = {}

        def generate(question, evidence, model):
            captured.update(question=question, evidence=evidence, model=model)
            return GeneratedAnswer(
                answer="The function hashes the value with SHA-256.",
                cited_source_ids=["S1"],
                insufficient_evidence=False,
            )

        result = answer_repository_question(
            "a" * 32,
            self.repository_root,
            "Where is the password hashed?",
            generate=generate,
        )

        self.assertFalse(result.insufficient_evidence)
        self.assertEqual(result.citations[0].path, "auth.py")
        self.assertIn("hash_password", result.citations[0].snippet)
        self.assertEqual(captured["model"], "qwen2.5-coder:1.5b")
        self.assertEqual(captured["question"], "Where is the password hashed?")

    def test_rejects_cloud_model_tag(self) -> None:
        called = False

        def generate(*args):
            nonlocal called
            called = True
            raise AssertionError("cloud-tagged model must never be called")

        with self.assertRaises(LocalModelConfigurationError):
            answer_repository_question(
                "b" * 32,
                self.repository_root,
                "Where is the password hashed?",
                model="qwen2.5-coder:cloud",
                generate=generate,
            )
        self.assertFalse(called)

    def test_does_not_call_model_when_retrieval_has_no_evidence(self) -> None:
        called = False

        def generate(*args):
            nonlocal called
            called = True
            raise AssertionError("model should not be called")

        result = answer_repository_question(
            "c" * 32,
            self.repository_root,
            "Where is quantum encryption implemented?",
            generate=generate,
        )

        self.assertTrue(result.insufficient_evidence)
        self.assertEqual(result.citations, [])
        self.assertFalse(called)

    def test_drops_model_citations_not_in_retrieved_evidence(self) -> None:
        result = answer_repository_question(
            "d" * 32,
            self.repository_root,
            "Where is the password hashed?",
            generate=lambda *_: GeneratedAnswer(
                answer="Unsupported claim.",
                cited_source_ids=["S99"],
                insufficient_evidence=False,
            ),
        )

        self.assertTrue(result.insufficient_evidence)
        self.assertEqual(result.citations, [])


if __name__ == "__main__":
    unittest.main()
