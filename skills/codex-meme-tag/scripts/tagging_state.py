#!/usr/bin/env python3
"""Deterministic queue and manifest state for trusted Codex Meme vision tags."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path


TAG_DIMENSIONS = ("subject", "emotion", "action", "scene", "tone", "format")
FINAL_STATUSES = {"tagged", "reviewed", "corrected"}


def codex_home() -> Path:
    configured = os.environ.get("CODEX_HOME")
    return Path(configured).expanduser().resolve() if configured else (Path.home() / ".codex").resolve()


def default_manifest() -> Path:
    return codex_home() / "hooks" / "codex-meme" / "manifest.json"


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(f"Manifest or result file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc


def write_json_atomic(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".codex-meme-tag-", suffix=".json", dir=path.parent)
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


def load_manifest(path: Path) -> list[dict]:
    value = read_json(path)
    if not isinstance(value, list):
        raise SystemExit("Manifest must be a JSON array.")
    return [item for item in value if isinstance(item, dict)]


def status_name(item: dict) -> str:
    value = item.get("tagging")
    return str(value.get("status", "pending")) if isinstance(value, dict) else "pending"


def status_report(manifest: list[dict]) -> dict:
    statuses = Counter(status_name(item) for item in manifest)
    sources = Counter(
        str(item.get("tagging", {}).get("source", "unknown"))
        for item in manifest if isinstance(item.get("tagging"), dict)
    )
    return {
        "total": len(manifest),
        "enabled": sum(item.get("enabled") is not False for item in manifest),
        "disabled": sum(item.get("enabled") is False for item in manifest),
        "pending": sum(status_name(item) not in FINAL_STATUSES for item in manifest),
        "ai_tagged": statuses["tagged"] + statuses["reviewed"],
        "corrected": statuses["corrected"],
        "statuses": dict(sorted(statuses.items())),
        "sources": dict(sorted(sources.items())),
    }


def queue_item(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "path": item.get("path"),
        "label": item.get("label", ""),
        "current_tags": item.get("tags", {}),
        "tagging": item.get("tagging", {}),
    }


def matches_retry(item: dict, values: set[str]) -> bool:
    return str(item.get("id")) in values or str(item.get("path")) in values


def build_queue(manifest: list[dict], limit: int, retries: list[str], overwrite_corrected: bool) -> list[dict]:
    if retries:
        wanted = set(retries)
        matched = [item for item in manifest if matches_retry(item, wanted)]
        found = {value for item in matched for value in wanted if matches_retry(item, {value})}
        missing = sorted(wanted - found)
        if missing:
            raise SystemExit("Unknown retry ID or absolute path: " + ", ".join(missing))
        protected = [str(item.get("id")) for item in matched if status_name(item) == "corrected" and not overwrite_corrected]
        if protected:
            raise SystemExit("Manual corrections are protected: " + ", ".join(protected))
        selected = matched
    else:
        selected = [item for item in manifest if status_name(item) not in FINAL_STATUSES]
    return [queue_item(item) for item in selected[:limit]]


def normalize_tags(value) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {}
    result = {}
    for dimension in TAG_DIMENSIONS:
        items = value.get(dimension)
        if isinstance(items, list):
            cleaned = list(dict.fromkeys(str(item).strip() for item in items if str(item).strip()))
            if cleaned:
                result[dimension] = cleaned
    return result


def apply_results(manifest: list[dict], results: list[dict], overwrite_corrected: bool) -> tuple[int, list[str]]:
    by_id = {str(item.get("id")): item for item in manifest}
    prepared = []
    errors = []
    seen = set()
    for result in results:
        if not isinstance(result, dict):
            errors.append("result entry is not an object")
            continue
        asset_id = str(result.get("id", ""))
        item = by_id.get(asset_id)
        if item is None:
            errors.append(f"unknown id: {asset_id}")
            continue
        if asset_id in seen:
            errors.append(f"duplicate id: {asset_id}")
            continue
        seen.add(asset_id)
        if status_name(item) == "corrected" and not overwrite_corrected:
            errors.append(f"manual correction protected: {asset_id}")
            continue
        tags = normalize_tags(result.get("tags"))
        if not tags:
            errors.append(f"empty tags: {asset_id}")
            continue
        prepared.append((item, result, tags))
    if errors:
        return 0, errors
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    for item, result, tags in prepared:
        label = str(result.get("label") or item.get("label") or "").strip()
        if label:
            item["label"] = label
        try:
            confidence = min(1.0, max(0.0, float(result.get("confidence", 0.85))))
        except (TypeError, ValueError):
            confidence = 0.85
        item["tags"] = tags
        item["tagging"] = {"status": "tagged", "source": "ai-vision", "confidence": confidence, "tagged_at": now}
    return len(prepared), []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=default_manifest())
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("status")
    subparsers.add_parser("complete-check")
    queue_parser = subparsers.add_parser("queue")
    queue_parser.add_argument("--limit", type=int, default=20)
    queue_parser.add_argument("--output", type=Path)
    queue_parser.add_argument("--retry", action="append", default=[])
    queue_parser.add_argument("--overwrite-corrected", action="store_true")
    apply_parser = subparsers.add_parser("apply")
    apply_parser.add_argument("results", type=Path)
    apply_parser.add_argument("--overwrite-corrected", action="store_true")
    args = parser.parse_args()

    manifest_path = args.manifest.expanduser().resolve()
    manifest = load_manifest(manifest_path)
    if args.command in {"status", "complete-check"}:
        report = status_report(manifest)
        print(json.dumps(report, ensure_ascii=False))
        if args.command == "complete-check" and report["pending"]:
            return 3
        return 0
    queue_path = (getattr(args, "output", None) or manifest_path.with_name("tagging-queue.json")).expanduser().resolve()
    if args.command == "queue":
        if args.limit < 1:
            raise SystemExit("Queue limit must be at least 1.")
        queue = build_queue(manifest, args.limit, args.retry, args.overwrite_corrected)
        write_json_atomic(queue_path, queue)
        print(json.dumps({"queued": len(queue), "output": queue_path.as_posix(), **status_report(manifest)}, ensure_ascii=False))
        return 0

    results = read_json(args.results.expanduser().resolve())
    if not isinstance(results, list):
        raise SystemExit("Tagging results must be a JSON array.")
    updated, errors = apply_results(manifest, results, args.overwrite_corrected)
    if errors:
        raise SystemExit("; ".join(errors))
    write_json_atomic(manifest_path, manifest)
    remaining = [queue_item(item) for item in manifest if status_name(item) not in FINAL_STATUSES]
    write_json_atomic(queue_path, remaining)
    print(json.dumps({"updated": updated, **status_report(manifest)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
