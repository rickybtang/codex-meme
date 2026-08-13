#!/usr/bin/env python3
"""Queue and apply trusted AI-vision tags without a manual confirmation gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from .library import apply_ai_tags, build_manifest, default_manifest_path, read_json, tagging_queue, write_json_atomic
except ImportError:  # Allow `python manager/tagging.py` from a source checkout.
    from library import apply_ai_tags, build_manifest, default_manifest_path, read_json, tagging_queue, write_json_atomic


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=default_manifest_path())
    sub = parser.add_subparsers(dest="command", required=True)
    queue_parser = sub.add_parser("queue")
    queue_parser.add_argument("--output", type=Path)
    queue_parser.add_argument("--limit", type=int, default=30)
    apply_parser = sub.add_parser("apply")
    apply_parser.add_argument("results", type=Path)
    args = parser.parse_args()
    manifest = build_manifest(args.library, args.manifest)
    if args.command == "queue":
        queue = tagging_queue(manifest)[:max(1, args.limit)]
        output = args.output or args.library / ".tagging_queue.json"
        write_json_atomic(output, queue)
        print(json.dumps({"queued": len(queue), "remaining": len(tagging_queue(manifest)), "output": output.as_posix()}, ensure_ascii=False))
        return 0
    results = read_json(args.results, [])
    if not isinstance(results, list):
        raise SystemExit("Tagging results must be a JSON array.")
    updated, errors = apply_ai_tags(manifest, results)
    if errors:
        raise SystemExit("; ".join(errors))
    write_json_atomic(args.manifest, manifest)
    remaining = tagging_queue(manifest)
    write_json_atomic(args.library / ".tagging_queue.json", remaining)
    print(json.dumps({"updated": updated, "remaining": len(remaining)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
