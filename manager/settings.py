"""Validated public settings and recoverable configuration saves."""

from __future__ import annotations

import shutil
import re
from copy import deepcopy
from datetime import datetime
from pathlib import Path


LIST_FIELDS = ("keywords_any", "keywords_all", "exclude_any", "tags_any", "tags_all")
SCENE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


def _probability(value, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    result = float(value)
    if not 0.0 <= result <= 1.0:
        raise ValueError(f"{field} must be between 0 and 1")
    return result


def _integer(value, field: str, minimum: int = 0, maximum: int = 1000) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{field} must be an integer between {minimum} and {maximum}")
    return value


def _strings(value, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    result = []
    for item in value:
        text = str(item).strip()
        if text and text not in result:
            result.append(text)
    if len(result) > 200 or any(len(item) > 100 for item in result):
        raise ValueError(f"{field} is too large")
    return result


def _text(value, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    result = value.strip()
    if len(result) > maximum:
        raise ValueError(f"{field} is too long")
    return result


def public_settings(config: dict) -> dict:
    scenes = config.get("workflow_scenes") if isinstance(config.get("workflow_scenes"), dict) else {}
    return {
        "enabled": config.get("enabled") is not False,
        "probability": float(config.get("probability", 0.2)),
        "cooldown_turns": int(config.get("cooldown_turns", 5)),
        "warmup_turns": int(config.get("warmup_turns", 2)),
        "workflow_scenes": deepcopy(scenes),
    }


def update_settings(current: dict, requested: dict) -> dict:
    if not isinstance(requested, dict):
        raise ValueError("settings body must be an object")
    updated = deepcopy(current)
    if not isinstance(requested.get("enabled"), bool):
        raise ValueError("enabled must be boolean")
    updated["enabled"] = requested["enabled"]
    updated["probability"] = _probability(requested.get("probability"), "probability")
    updated["cooldown_turns"] = _integer(requested.get("cooldown_turns"), "cooldown_turns", 0, 100)
    updated["warmup_turns"] = _integer(requested.get("warmup_turns"), "warmup_turns", 0, 100)

    existing = updated.get("workflow_scenes")
    incoming = requested.get("workflow_scenes")
    if not isinstance(existing, dict) or not isinstance(incoming, dict):
        raise ValueError("workflow_scenes must be an object")
    if "default" not in incoming:
        raise ValueError("default workflow scene cannot be deleted")
    if not 1 <= len(incoming) <= 100:
        raise ValueError("workflow_scenes must contain 1-100 scenes")

    validated = {}
    for name, body in incoming.items():
        if name != "default" and not SCENE_ID_PATTERN.fullmatch(name):
            raise ValueError(f"invalid workflow scene id: {name}")
        if not isinstance(body, dict):
            raise ValueError(f"workflow_scenes.{name} must be an object")
        scene = deepcopy(existing.get(name)) if isinstance(existing.get(name), dict) else {}
        scene["display_name"] = _text(body.get("display_name", name), f"workflow_scenes.{name}.display_name", 80)
        scene["description"] = _text(body.get("description", ""), f"workflow_scenes.{name}.description", 500)
        scene["order"] = _integer(body.get("order", 0), f"workflow_scenes.{name}.order", -1000, 1000)
        if name != "default":
            if not isinstance(body.get("enabled"), bool):
                raise ValueError(f"workflow_scenes.{name}.enabled must be boolean")
            scene["enabled"] = body["enabled"]
            scene["priority"] = _integer(body.get("priority"), f"workflow_scenes.{name}.priority", -1000, 1000)
        scene["probability"] = _probability(body.get("probability"), f"workflow_scenes.{name}.probability")
        scene["cooldown_turns"] = _integer(body.get("cooldown_turns"), f"workflow_scenes.{name}.cooldown_turns", 0, 100)
        if "carry_forward" in body:
            if not isinstance(body["carry_forward"], bool):
                raise ValueError(f"workflow_scenes.{name}.carry_forward must be boolean")
            scene["carry_forward"] = body["carry_forward"]
        for field in LIST_FIELDS:
            scene[field] = _strings(body.get(field, []), f"workflow_scenes.{name}.{field}")
        validated[name] = scene
    updated["workflow_scenes"] = validated
    return updated


def backup_config(config_path: Path) -> Path:
    backup_dir = config_path.parent / "config-backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    target = backup_dir / f"{config_path.stem}-{stamp}{config_path.suffix}"
    if config_path.is_file():
        shutil.copy2(config_path, target)
    else:
        target.write_text("{}\n", encoding="utf-8")
    return target
