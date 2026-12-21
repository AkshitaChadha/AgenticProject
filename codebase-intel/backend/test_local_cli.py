import tempfile
import unittest
import os
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from codebase_intel.cli import app
from codebase_intel.core.scan import ScanLimitError, scan_files


class LocalCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "main.py").write_text("def run():\n    return 1\n", encoding="utf-8")
        self.runner = CliRunner()

    def tearDown(self):
        self.temp.cleanup()

    def test_analyze_caches_only_in_hidden_cache_and_json_is_valid(self):
        result = self.runner.invoke(app, ["analyze", str(self.root), "--json", "--no-ui"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertTrue((self.root / ".codebase-intel" / "analysis.json").is_file())
        self.assertFalse((self.root / "main.py").read_text(encoding="utf-8").startswith("#"))
        self.assertIn('"entry_points"', result.output)

    def test_scan_skips_secrets_junk_and_symlinks(self):
        (self.root / ".env").write_text("SECRET=x", encoding="utf-8")
        (self.root / "id_ed25519").write_text("private", encoding="utf-8")
        (self.root / "junk.bin").write_bytes(b"\x00")
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "bad.py").write_text("x=1", encoding="utf-8")
        self.assertEqual([p.name for p in scan_files(self.root)], ["main.py"])

    @unittest.skipIf(os.name == "nt", "Windows prohibits HTML tag characters in file names")
    def test_html_file_names_are_returned_as_plain_data(self):
        weird = self.root / "<script>alert(1)</script>.py"
        weird.write_text("value = 1\n", encoding="utf-8")
        result = self.runner.invoke(app, ["analyze", str(self.root), "--json", "--no-ui"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("<script>alert(1)</script>.py", result.output)

    def test_nonexistent_or_invalid_path_is_rejected(self):
        result = self.runner.invoke(app, ["analyze", str(self.root / "missing"), "--no-ui"])
        self.assertNotEqual(result.exit_code, 0)

    def test_graph_formats(self):
        result = self.runner.invoke(app, ["analyze", str(self.root), "--format", "dot", "--no-ui"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("digraph dependencies", result.output)
        mermaid = self.runner.invoke(app, ["analyze", str(self.root), "--format", "mermaid"])
        self.assertEqual(mermaid.exit_code, 0, mermaid.output)
        self.assertIn("Dependency graph:", mermaid.output)

    def test_scan_limit(self):
        with patch("codebase_intel.core.scan.MAX_FILES", 1):
            (self.root / "other.py").write_text("x=2", encoding="utf-8")
            with self.assertRaises(ScanLimitError):
                scan_files(self.root)

    def test_scan_total_size_limit(self):
        with patch("codebase_intel.core.scan.MAX_TOTAL_BYTES", 1):
            with self.assertRaises(ScanLimitError):
                scan_files(self.root)

    def test_doctor_reports_local_model(self):
        response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"models": [{"name": "qwen2.5-coder:1.5b"}]})
        with patch("codebase_intel.cli.httpx.get", return_value=response):
            result = self.runner.invoke(app, ["doctor"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Ollama: reachable", result.output)

    def test_ask_command_returns_answer_and_citation_counts(self):
        answer = SimpleNamespace(answer="Insufficient evidence.", citations=[], insufficient_evidence=True)
        with patch("repository_qa.answer_repository_question", return_value=answer):
            result = self.runner.invoke(app, ["ask", "where is login", "--path", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("0 verified, 0 rejected", result.output)

    def test_plan_command_reports_separated_sections(self):
        from upgrade_planner import PlannerResponse
        planned = PlannerResponse(repository_id="local", change_request="add search", impact_summary="Local plan.", verified_findings=[], recommendations=[], assumptions=["Unknown"], roadmap=[], evidence_count=0, insufficient_evidence=True, activity_log=["tool used"])
        with patch("upgrade_planner.plan_repository_change", return_value=planned):
            result = self.runner.invoke(app, ["plan", "add search", "--path", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Verified findings", result.output)
        self.assertIn("Assumptions", result.output)

    def test_serve_command_uses_existing_cache(self):
        (self.root / ".codebase-intel").mkdir()
        (self.root / ".codebase-intel" / "analysis.json").write_text("{}", encoding="utf-8")
        with patch("codebase_intel.cli.serve_project") as serve:
            result = self.runner.invoke(app, ["serve", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        serve.assert_called_once()

    def test_analyze_ui_flag_opens_dashboard(self):
        with patch("codebase_intel.cli.serve_project") as serve:
            result = self.runner.invoke(app, ["analyze", str(self.root), "--ui"])
        self.assertEqual(result.exit_code, 0, result.output)
        serve.assert_called_once()

    def test_piped_analyze_does_not_prompt_or_open_ui(self):
        with patch("codebase_intel.cli.serve_project") as serve:
            result = self.runner.invoke(app, ["analyze", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn("Open the full dashboard", result.output)
        serve.assert_not_called()

    def test_interactive_confirmation_appears_only_on_tty(self):
        from codebase_intel.cli import _dashboard_requested
        tty = SimpleNamespace(isatty=lambda: True)
        with patch("codebase_intel.cli.sys.stdin", tty), patch("codebase_intel.cli.sys.stdout", tty), patch("codebase_intel.cli.typer.confirm", return_value=True) as confirm:
            self.assertTrue(_dashboard_requested(False, False))
        confirm.assert_called_once_with("Open the full dashboard in your browser?", default=True)

    def test_frontend_uses_escaped_text_rendering(self):
        app_source = (Path(__file__).parents[1] / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")
        self.assertNotIn("dangerouslySetInnerHTML", app_source)
        self.assertIn("<code>{openFile.content}</code>", app_source)


if __name__ == "__main__":
    unittest.main()
