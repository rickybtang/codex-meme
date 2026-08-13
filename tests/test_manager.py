import tempfile
import unittest
from pathlib import Path

from manager.library import apply_ai_tags, build_manifest, move_assets_to_trash, read_json, tagging_queue, write_json_atomic


class ManagerTests(unittest.TestCase):
    def test_visual_tags_are_trusted_and_survive_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); library = root / "library"; library.mkdir()
            (library / "开心猫.gif").write_bytes(b"GIF89a")
            manifest_path = root / "manifest.json"
            manifest = build_manifest(library, manifest_path)
            self.assertEqual("inferred", manifest[0]["tagging"]["status"])
            updated, errors = apply_ai_tags(manifest, [{"id": manifest[0]["id"], "label": "猫开心鼓掌", "confidence": .93, "tags": {"subject": ["猫"], "emotion": ["开心"], "action": ["鼓掌"], "scene": ["完成"], "tone": ["轻松"], "format": ["GIF"]}}])
            self.assertEqual((1, []), (updated, errors)); write_json_atomic(manifest_path, manifest)
            refreshed = build_manifest(library, manifest_path)
            self.assertEqual("tagged", refreshed[0]["tagging"]["status"])
            self.assertEqual("ai-vision", refreshed[0]["tagging"]["source"])
            self.assertEqual(["鼓掌"], refreshed[0]["tags"]["action"])
            self.assertEqual([], tagging_queue(refreshed))

    def test_unknown_and_empty_results_do_not_mutate_manifest(self):
        manifest = [{"id": "known", "label": "x", "tags": {}, "tagging": {"status": "inferred"}}]
        updated, errors = apply_ai_tags(manifest, [{"id": "missing", "tags": {"emotion": ["开心"]}}, {"id": "known", "tags": {}}])
        self.assertEqual(0, updated); self.assertEqual(["unknown id: missing", "empty tags: known"], errors)
        self.assertEqual("inferred", manifest[0]["tagging"]["status"])

    def test_atomic_json_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / "value.json"
            write_json_atomic(target, {"中文": [1, 2]})
            self.assertEqual({"中文": [1, 2]}, read_json(target, None))

    def test_batch_delete_moves_to_recoverable_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); library = root / "library"; trash = root / "trash"
            image = library / "group" / "one.jpg"; image.parent.mkdir(parents=True); image.write_bytes(b"image")
            result = move_assets_to_trash(library.resolve(), [{"id": "one", "path": image.resolve().as_posix()}], ["one"], trash)
            self.assertFalse(image.exists())
            self.assertTrue(Path(result["moved"][0]["to"]).is_file())

    def test_batch_delete_prevalidates_before_moving(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); library = root / "library"; trash = root / "trash"
            image = library / "one.jpg"; image.parent.mkdir(parents=True); image.write_bytes(b"image")
            manifest = [{"id": "one", "path": image.resolve().as_posix()}, {"id": "missing", "path": (library / "missing.jpg").resolve().as_posix()}]
            with self.assertRaises(FileNotFoundError):
                move_assets_to_trash(library.resolve(), manifest, ["one", "missing"], trash)
            self.assertTrue(image.is_file())

if __name__ == "__main__":
    unittest.main()
