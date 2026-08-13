import tempfile
import unittest
import json
from pathlib import Path

from manager.settings import backup_config, public_settings, update_settings


class SettingsTests(unittest.TestCase):
    def test_software_development_preset_is_portable(self):
        preset_path = Path(__file__).resolve().parents[1] / "presets" / "software-development.json"
        preset = json.loads(preset_path.read_text(encoding="utf-8"))
        self.assertEqual("software-development", preset["name"])
        self.assertIn("requirement_progress", preset["workflow_scenes"])
        self.assertNotIn("asset_roots", preset)

    def test_update_is_validated_and_preserves_private_fields(self):
        current = {
            "enabled": True, "probability": .3, "cooldown_turns": 2, "warmup_turns": 0,
            "asset_roots": ["/private/library"], "log": True,
            "workflow_scenes": {
                "default": {"probability": .3, "cooldown_turns": 2, "tags_any": []},
                "issue": {"enabled": True, "priority": 90, "probability": .8, "cooldown_turns": 0, "keywords_any": ["bug"], "tags_any": ["抱歉"]},
            },
        }
        requested = public_settings(current)
        requested.update({"enabled": False, "probability": .45, "cooldown_turns": 3, "warmup_turns": 1})
        requested["workflow_scenes"]["default"].update({"keywords_any": [], "keywords_all": [], "exclude_any": [], "tags_all": []})
        requested["workflow_scenes"]["issue"].update({"enabled": False, "priority": 95, "probability": .9, "cooldown_turns": 1, "keywords_all": [], "exclude_any": [], "tags_all": []})
        updated = update_settings(current, requested)
        self.assertFalse(updated["enabled"])
        self.assertEqual(.45, updated["probability"])
        self.assertEqual(["/private/library"], updated["asset_roots"])
        self.assertTrue(updated["log"])
        self.assertEqual(95, updated["workflow_scenes"]["issue"]["priority"])

    def test_scene_create_and_delete(self):
        current = {"workflow_scenes": {"default": {}}}
        base = {"enabled": True, "probability": .3, "cooldown_turns": 2, "warmup_turns": 0, "workflow_scenes": {"default": {"display_name": "默认", "probability": .3, "cooldown_turns": 2}}}
        created = update_settings(current, {**base, "workflow_scenes": {**base["workflow_scenes"], "custom_scene": {"display_name": "自定义", "description": "测试", "order": 20, "enabled": True, "priority": 10, "probability": .5, "cooldown_turns": 1, "keywords_any": ["测试"], "tags_any": ["开心"]}}})
        self.assertIn("custom_scene", created["workflow_scenes"])
        deleted = update_settings(created, base)
        self.assertNotIn("custom_scene", deleted["workflow_scenes"])

    def test_rejects_invalid_scene_id_default_deletion_and_probability(self):
        current = {"workflow_scenes": {"default": {}}}
        base = {"enabled": True, "probability": .3, "cooldown_turns": 2, "warmup_turns": 0, "workflow_scenes": {"default": {"display_name": "默认", "probability": .3, "cooldown_turns": 2}}}
        invalid = {**base, "workflow_scenes": {**base["workflow_scenes"], "Bad Scene": {}}}
        with self.assertRaisesRegex(ValueError, "invalid workflow scene id"):
            update_settings(current, invalid)
        with self.assertRaisesRegex(ValueError, "cannot be deleted"):
            update_settings(current, {**base, "workflow_scenes": {}})
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            update_settings(current, {**base, "probability": 1.1})

    def test_backup_is_recoverable_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reaction.json"
            path.write_text('{"probability": 0.3}\n', encoding="utf-8")
            backup = backup_config(path)
            self.assertEqual(path.read_bytes(), backup.read_bytes())
            self.assertEqual(path.parent / "config-backups", backup.parent)


if __name__ == "__main__":
    unittest.main()
