import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import safe_ingest
from safe_ingest import UploadTooLarge, UnsafeArchive, extract_zip_archive


class SafeZipExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.archive_path = self.root / "repository.zip"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_archive(self, members: dict[str, bytes]) -> None:
        with zipfile.ZipFile(self.archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in members.items():
                archive.writestr(name, content)

    def test_extracts_text_and_skips_secrets_caches_and_binaries(self) -> None:
        self.make_archive({
            "project/app.py": b"print('hello')\n",
            "README.md": b"Sample repository\n",
            ".env": b"API_KEY=not-for-llm\n",
            "node_modules/pkg/index.py": b"ignored\n",
            "image.png": b"\x89PNG\x00binary",
        })
        output_dir = self.root / "uploads" / "random-id" / "files"

        result = extract_zip_archive(self.archive_path, output_dir)

        self.assertEqual(result.files, ["README.md", "project/app.py"])
        self.assertEqual(result.python_file_count, 1)
        self.assertEqual(
            [(node.name, node.kind) for node in result.tree],
            [("project", "directory"), ("README.md", "file")],
        )
        self.assertEqual(result.tree[0].children[0].path, "project/app.py")
        self.assertEqual((output_dir / "project" / "app.py").read_bytes(), b"print('hello')\n")
        self.assertFalse((output_dir / ".env").exists())

    def test_rejects_zip_slip_paths(self) -> None:
        self.make_archive({"../../outside.py": b"not written"})
        output_dir = self.root / "uploads" / "random-id" / "files"

        with self.assertRaises(UnsafeArchive):
            extract_zip_archive(self.archive_path, output_dir)

        self.assertFalse((self.root / "outside.py").exists())
        self.assertFalse(output_dir.exists())

    def test_rejects_more_than_the_file_limit(self) -> None:
        self.make_archive({f"file_{index}.py": b"" for index in range(safe_ingest.MAX_FILES + 1)})
        output_dir = self.root / "uploads" / "random-id" / "files"

        with self.assertRaises(UnsafeArchive):
            extract_zip_archive(self.archive_path, output_dir)

        self.assertFalse(output_dir.exists())

    def test_streamed_upload_limit_is_checked_per_chunk(self) -> None:
        with patch.object(safe_ingest, "MAX_UPLOAD_BYTES", 10):
            self.assertEqual(safe_ingest._count_upload_chunk(0, b"1234567890"), 10)
            with self.assertRaises(UploadTooLarge):
                safe_ingest._count_upload_chunk(8, b"123")


if __name__ == "__main__":
    unittest.main()
