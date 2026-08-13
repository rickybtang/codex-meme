#!/usr/bin/env python3
"""Portable metadata and tagging operations for a Codex Meme library."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path


ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TAG_DIMENSIONS = ("subject", "emotion", "action", "scene", "tone", "format")


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser().resolve()


def default_manifest_path() -> Path:
    return codex_home() / "hooks" / "codex-meme" / "manifest.json"


def default_config_path() -> Path:
    return codex_home() / "hooks" / "codex-meme" / "reaction.json"


def read_json(path: Path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return fallback


def write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".codex-meme-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def label_for(relative: Path) -> str:
    stem = relative.stem.replace("_", " ").strip()
    return stem if stem and not stem.isdigit() else f"{relative.parent.name} {stem}".strip()


def add_tag(tags: dict[str, list[str]], dimension: str, *values: str) -> None:
    bucket = tags.setdefault(dimension, [])
    for value in values:
        if value and value not in bucket:
            bucket.append(value)


def infer_filename_tags(relative: Path, label: str) -> dict[str, list[str]]:
    """Low-confidence bootstrap only; AI vision should replace these tags."""
    text = f"{relative.as_posix()} {label}".lower()
    tags: dict[str, list[str]] = {}
    if "cat" in text or "猫" in text or "喵" in text:
        add_tag(tags, "subject", "猫")
    if "penguin" in text or "企鹅" in text:
        add_tag(tags, "subject", "企鹅")
    add_tag(tags, "format", relative.suffix.lower().lstrip(".").upper())
    rules = [
        ("emotion", ("开心", "高兴", "笑", "耶", "好评", "鼓掌", "棒", "赞"), ("开心", "认可")),
        ("emotion", ("委屈", "哭", "伤心", "不开心", "难过"), ("委屈", "伤心")),
        ("emotion", ("抱歉", "对不起", "道歉", "认错"), ("抱歉",)),
        ("emotion", ("尴尬", "慌", "害怕", "投降", "怂"), ("尴尬",)),
        ("action", ("鼓掌", "好评", "点赞", "击掌", "赞"), ("鼓掌",)),
        ("action", ("思考", "想一想", "想不通", "问号", "疑问", "观察", "偷看"), ("思考", "观察")),
        ("scene", ("完成", "成功", "好评", "鼓掌", "击掌", "耶", "庆祝", "美滋滋", "终于", "牛批"), ("完成", "庆祝", "认可")),
        ("scene", ("加油", "努力", "工作", "电脑", "搬砖", "敲键盘", "压力", "焦头烂额", "报道", "累了"), ("工作", "加油", "推进")),
        ("scene", ("摇摆", "左右", "改变", "变成", "换", "调整"), ("调整", "思考")),
        ("tone", ("萌", "可爱", "猫", "企鹅", "喵"), ("可爱", "轻松")),
    ]
    for dimension, needles, values in rules:
        if any(needle in text for needle in needles):
            add_tag(tags, dimension, *values)
    return tags


def normalize_tags(value) -> dict[str, list[str]]:
    result = {}
    if not isinstance(value, dict):
        return result
    for dimension in TAG_DIMENSIONS:
        values = value.get(dimension)
        if isinstance(values, list):
            cleaned = list(dict.fromkeys(str(item).strip() for item in values if str(item).strip()))
            if cleaned:
                result[dimension] = cleaned
    return result


def build_manifest(library_root: Path, manifest_path: Path | None = None) -> list[dict[str, object]]:
    library_root = library_root.resolve()
    manifest_path = manifest_path or default_manifest_path()
    previous = read_json(manifest_path, [])
    previous_by_path = {
        str(item.get("path")): item for item in previous
        if isinstance(item, dict) and item.get("path")
    } if isinstance(previous, list) else {}
    assets = []
    for path in sorted(library_root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
        relative = path.relative_to(library_root)
        absolute = path.resolve().as_posix()
        old = previous_by_path.get(absolute, {})
        label = str(old.get("label") or label_for(relative))
        old_tagging = old.get("tagging") if isinstance(old.get("tagging"), dict) else {}
        if old_tagging.get("status") in {"tagged", "reviewed", "corrected"}:
            tags = normalize_tags(old.get("tags"))
            tagging = old_tagging
        else:
            tags = infer_filename_tags(relative, label)
            tagging = {"status": "inferred", "source": "filename", "confidence": 0.55}
        assets.append({
            "id": str(old.get("id") or hashlib.sha1(relative.as_posix().encode("utf-8")).hexdigest()[:12]),
            "path": absolute,
            "label": label,
            "enabled": old.get("enabled") is not False,
            "tags": tags,
            "tagging": tagging,
        })
    return assets


def tagging_queue(manifest: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {"id": item["id"], "path": item["path"], "label": item["label"], "current_tags": item.get("tags", {})}
        for item in manifest
        if (item.get("tagging") or {}).get("status") not in {"tagged", "reviewed", "corrected"}
    ]


def apply_ai_tags(manifest: list[dict[str, object]], results: list[dict[str, object]]) -> tuple[int, list[str]]:
    by_id = {str(item.get("id")): item for item in manifest}
    updated = 0
    errors = []
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    for result in results:
        item = by_id.get(str(result.get("id")))
        if item is None:
            errors.append(f"unknown id: {result.get('id')}")
            continue
        tags = normalize_tags(result.get("tags"))
        if not tags:
            errors.append(f"empty tags: {result.get('id')}")
            continue
        label = str(result.get("label") or item.get("label") or "").strip()
        if label:
            item["label"] = label
        item["tags"] = tags
        try:
            confidence = min(1.0, max(0.0, float(result.get("confidence", 0.85))))
        except (TypeError, ValueError):
            confidence = 0.85
        item["tagging"] = {
            "status": "tagged",
            "source": "ai-vision",
            "confidence": confidence,
            "tagged_at": now,
        }
        updated += 1
    return updated, errors


def move_assets_to_trash(library_root: Path, manifest: list[dict], ids: list[str], trash_root: Path) -> dict:
    selected = {str(value) for value in ids}
    by_id = {str(item.get("id")): item for item in manifest}
    missing = sorted(selected - set(by_id))
    if missing:
        raise ValueError("unknown asset ids: " + ", ".join(missing))
    plan = []
    for asset_id in selected:
        source = Path(str(by_id[asset_id].get("path", ""))).resolve()
        source.relative_to(library_root)
        if not source.is_file():
            raise FileNotFoundError(source)
        plan.append((asset_id, source, source.relative_to(library_root)))
    batch = trash_root / datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    moved = []
    for asset_id, source, relative in plan:
        target = batch / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        moved.append({"id": asset_id, "from": source.as_posix(), "to": target.as_posix()})
    return {"moved": moved, "rollback_dir": batch.as_posix()}
