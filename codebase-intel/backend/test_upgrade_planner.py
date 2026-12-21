import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from upgrade_planner import (
    GeneratedFinding,
    GeneratedPlan,
    GeneratedRecommendation,
    GeneratedRoadmapStep,
    plan_repository_change,
)


class UpgradePlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository_root = Path(self.temp_dir.name)
        (self.repository_root / "app.py").write_text(
            "from flask import Flask\n\napp = Flask(__name__)\n\n"
            "@app.get('/health')\ndef health_check():\n    return {'status': 'ok'}\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_graph_returns_separated_plan_with_verified_citations_and_activity(self) -> None:
        generated = GeneratedPlan(
            impact_summary="The current app uses Flask, so a framework integration should account for its existing entry point.",
            verified_findings=[
                GeneratedFinding(
                    finding="The app object is created with Flask in app.py.",
                    source_ids=["S1"],
                )
            ],
            recommendations=[
                GeneratedRecommendation(
                    recommendation="Review whether the new API framework should coexist with or replace Flask.",
                    source_ids=["S1"],
                )
            ],
            assumptions=["The request is a proposal; no migration has started."],
            roadmap=[
                GeneratedRoadmapStep(
                    title="Review the current API entry point",
                    description="Compare the existing Flask app with the proposed framework before changing routing.",
                    source_ids=["S1"],
                    risks=["Changing frameworks can affect existing routes."],
                )
            ],
        )

        with patch("upgrade_planner._generate_plan", return_value=generated):
            result = plan_repository_change(
                "a" * 32,
                self.repository_root,
                "Plan adding Django REST Framework to this Flask API",
            )

        self.assertEqual(result.verified_findings[0].citations[0].path, "app.py")
        self.assertEqual(result.recommendations[0].recommendation, generated.recommendations[0].recommendation)
        self.assertEqual(result.roadmap[0].citations[0].line_start, 1)
        self.assertFalse(result.insufficient_evidence)
        self.assertTrue(any("local Ollama" in item for item in result.activity_log))
        self.assertTrue(any("Rechecked every returned citation" in item for item in result.activity_log))

    def test_unverified_finding_citation_is_dropped(self) -> None:
        generated = GeneratedPlan(
            impact_summary="A proposed change needs a review of the current app.",
            verified_findings=[
                GeneratedFinding(finding="Unsupported detail", source_ids=["S99"])
            ],
        )

        with patch("upgrade_planner._generate_plan", return_value=generated):
            result = plan_repository_change(
                "b" * 32,
                self.repository_root,
                "Plan adding Django REST Framework to this Flask API",
            )

        self.assertEqual(result.verified_findings, [])

    def test_no_matching_evidence_skips_model_and_returns_cautious_result(self) -> None:
        with patch("upgrade_planner._generate_plan") as generate:
            result = plan_repository_change(
                "c" * 32,
                self.repository_root,
                "Plan adding quantum encryption",
            )

        generate.assert_not_called()
        self.assertTrue(result.insufficient_evidence)
        self.assertEqual(result.roadmap, [])
        self.assertIn("cannot identify", result.impact_summary)
        self.assertTrue(any("Stopped safely" in item for item in result.activity_log))


if __name__ == "__main__":
    unittest.main()
