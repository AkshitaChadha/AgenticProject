import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from codebase_intel.server.app import create_local_app, run_server


class LocalServerSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "main.py").write_text("print('safe')\n", encoding="utf-8")
        self.cached = {"project_id": "a" * 32, "analysis": {"files": []}, "dependencies": {}, "architecture": {}}
        self.app = create_local_app(self.root, self.cached, "secret-token", "http://127.0.0.1:9000")
        self.client = TestClient(self.app)

    def tearDown(self):
        self.temp.cleanup()

    def test_api_requires_random_token(self):
        response = self.client.get(f"/api/projects/{'a' * 32}")
        self.assertEqual(response.status_code, 401)
        response = self.client.get(f"/api/projects/{'a' * 32}", headers={"X-Local-Token": "secret-token"})
        self.assertEqual(response.status_code, 200)

    def test_bad_origin_is_rejected(self):
        response = self.client.get(f"/api/projects/{'a' * 32}", headers={"Origin": "http://evil.example", "X-Local-Token": "secret-token"})
        self.assertEqual(response.status_code, 403)

    def test_dashboard_and_bundled_assets_are_served(self):
        page = self.client.get(f"/projects/{'a' * 32}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("/assets/", page.text)
        asset_path = page.text.split('src="')[1].split('"')[0]
        asset = self.client.get(asset_path)
        self.assertEqual(asset.status_code, 200)

    def test_file_content_is_available_only_for_accepted_file(self):
        headers = {"X-Local-Token": "secret-token"}
        ok = self.client.get(f"/api/projects/{'a' * 32}/files/main.py", headers=headers)
        self.assertEqual(ok.status_code, 200)
        self.assertIn("print", ok.json()["content"])
        secret = self.root / ".env"
        secret.write_text("SECRET=x", encoding="utf-8")
        bad = self.client.get(f"/api/projects/{'a' * 32}/files/.env", headers=headers)
        self.assertEqual(bad.status_code, 404)

    def test_server_binds_loopback_only(self):
        with patch("codebase_intel.server.app.uvicorn.run") as run:
            run_server(self.root, self.cached, "token", 8341)
        self.assertEqual(run.call_args.kwargs["host"], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
