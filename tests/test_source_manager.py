import tempfile
import unittest
import subprocess
from pathlib import Path

from manager.source import SourceCatalog, safe_relative


class SourceManagerTests(unittest.TestCase):
    def test_local_source_search_and_batch_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "ChineseBQB"; library = root / "library"
            (source / "011Dog_狗BQB").mkdir(parents=True)
            (source / "011Dog_狗BQB" / "开心狗.gif").write_bytes(b"GIF89a")
            catalog = SourceCatalog(source)
            result = catalog.search("狗", 0, 60, library / "Imported_ChineseBQB")
            self.assertEqual((1, 1, True), (result["total"], result["local_total"], result["items"][0]["available_local"]))
            imported = catalog.import_many(["011Dog_狗BQB/开心狗.gif"], library / "Imported_ChineseBQB")
            self.assertEqual(["011Dog_狗BQB/开心狗.gif"], imported["imported"])
            self.assertTrue((library / "Imported_ChineseBQB" / "011Dog_狗BQB" / "开心狗.gif").is_file())

    def test_missing_worktree_blob_is_fetched_once_into_preview_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root / "ChineseBQB"; cache = root / "preview"
            image = source / "011Dog_狗BQB" / "预览狗.gif"
            image.parent.mkdir(parents=True); image.write_bytes(b"GIF89a-preview")
            subprocess.run(["git", "init", "-q", str(source)], check=True)
            subprocess.run(["git", "-C", str(source), "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", str(source), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(source), "add", "."], check=True)
            subprocess.run(["git", "-C", str(source), "commit", "-qm", "fixture"], check=True)
            image.unlink()
            catalog = SourceCatalog(source)
            payload = catalog.read("011Dog_狗BQB/预览狗.gif", allow_network=True, cache_root=cache)
            self.assertEqual(b"GIF89a-preview", payload)
            self.assertEqual(payload, (cache / "011Dog_狗BQB" / "预览狗.gif").read_bytes())
            result = catalog.search("预览", 0, 10, root / "library", cache)
            self.assertTrue(result["items"][0]["preview_cached"])
            self.assertEqual(1, result["preview_total"])

    def test_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            safe_relative("../outside.jpg")


if __name__ == "__main__":
    unittest.main()
