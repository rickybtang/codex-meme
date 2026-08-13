import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "codex-meme-tag" / "scripts" / "tagging_state.py"
SPEC = importlib.util.spec_from_file_location("codex_meme_tagging_state", SCRIPT)
tagging_state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tagging_state)


class TaggingSkillTests(unittest.TestCase):
    def manifest(self):
        return [
            {"id": "pending", "path": "/tmp/pending.jpg", "enabled": True, "tags": {}, "tagging": {"status": "inferred", "source": "filename"}},
            {"id": "tagged", "path": "/tmp/tagged.gif", "enabled": True, "tags": {"format": ["GIF"]}, "tagging": {"status": "tagged", "source": "ai-vision"}},
            {"id": "manual", "path": "/tmp/manual.png", "enabled": False, "tags": {"emotion": ["开心"]}, "tagging": {"status": "corrected", "source": "manual"}},
        ]

    def test_status_and_pending_queue(self):
        report = tagging_state.status_report(self.manifest())
        self.assertEqual((3, 1, 1, 1), (report["total"], report["pending"], report["ai_tagged"], report["corrected"]))
        queue = tagging_state.build_queue(self.manifest(), 20, [], False)
        self.assertEqual(["pending"], [item["id"] for item in queue])

    def test_retry_protects_manual_corrections(self):
        with self.assertRaises(SystemExit):
            tagging_state.build_queue(self.manifest(), 20, ["manual"], False)
        queue = tagging_state.build_queue(self.manifest(), 20, ["manual"], True)
        self.assertEqual("manual", queue[0]["id"])

    def test_apply_is_atomic_on_validation_errors(self):
        manifest = self.manifest()
        updated, errors = tagging_state.apply_results(manifest, [
            {"id": "pending", "tags": {"subject": ["猫"], "emotion": ["开心"]}},
            {"id": "missing", "tags": {"subject": ["猫"]}},
        ], False)
        self.assertEqual(0, updated)
        self.assertEqual(["unknown id: missing"], errors)
        self.assertEqual("inferred", manifest[0]["tagging"]["status"])

    def test_apply_trusted_visual_tags(self):
        manifest = self.manifest()
        updated, errors = tagging_state.apply_results(manifest, [{
            "id": "pending", "label": "开心猫", "confidence": 0.94,
            "tags": {"subject": ["猫"], "emotion": ["开心"], "action": ["挥手"], "scene": ["完成"], "tone": ["轻松"], "format": ["JPG"]},
        }], False)
        self.assertEqual((1, []), (updated, errors))
        self.assertEqual("ai-vision", manifest[0]["tagging"]["source"])
        self.assertEqual(["开心"], manifest[0]["tags"]["emotion"])

    def test_atomic_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            tagging_state.write_json_atomic(path, self.manifest())
            self.assertEqual(3, len(tagging_state.load_manifest(path)))

    def test_apply_cli_does_not_require_queue_only_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            results_path = root / "results.json"
            tagging_state.write_json_atomic(manifest_path, self.manifest())
            results_path.write_text(json.dumps([{
                "id": "pending", "label": "开心猫", "tags": {
                    "subject": ["猫"], "emotion": ["开心"], "format": ["JPG"]
                }
            }]), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--manifest", str(manifest_path), "apply", str(results_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(0, completed.returncode, completed.stderr)
            self.assertEqual("tagged", tagging_state.load_manifest(manifest_path)[0]["tagging"]["status"])

    def test_complete_check_is_a_hard_completion_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / "manifest.json"
            tagging_state.write_json_atomic(manifest_path, self.manifest())
            blocked = subprocess.run([sys.executable, str(SCRIPT), "--manifest", str(manifest_path), "complete-check"], check=False)
            self.assertEqual(3, blocked.returncode)
            completed = [item for item in self.manifest() if item["id"] != "pending"]
            tagging_state.write_json_atomic(manifest_path, completed)
            passed = subprocess.run([sys.executable, str(SCRIPT), "--manifest", str(manifest_path), "complete-check"], check=False)
            self.assertEqual(0, passed.returncode)


if __name__ == "__main__":
    unittest.main()
