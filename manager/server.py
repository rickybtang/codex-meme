#!/usr/bin/env python3
"""Local-only browser UI for a Codex Meme asset library."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import tempfile
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from .library import (
        ALLOWED_EXTENSIONS, TAG_DIMENSIONS, build_manifest, default_config_path,
        default_manifest_path, move_assets_to_trash, read_json, tagging_queue, write_json_atomic,
    )
except ImportError:  # Allow `python manager/server.py` from a source checkout.
    from library import (
        ALLOWED_EXTENSIONS, TAG_DIMENSIONS, build_manifest, default_config_path,
        default_manifest_path, move_assets_to_trash, read_json, tagging_queue, write_json_atomic,
    )
try:
    from .source import SourceCatalog
except ImportError:
    try:
        from source import SourceCatalog
    except ImportError:
        SourceCatalog = None
try:
    from .settings import backup_config, public_settings, update_settings
except ImportError:
    from settings import backup_config, public_settings, update_settings


HERE = Path(__file__).resolve().parent
INDEX_PATH = HERE / "index.html"
PRESETS_PATH = HERE.parent / "presets"


def safe_name(name: str) -> str:
    value = re.sub(r"[^\w\-. ()\u4e00-\u9fff]", "_", Path(name).name, flags=re.UNICODE).strip(". ")
    return value or "imported-image"


def handler_factory(library_root: Path, manifest_path: Path, config_path: Path, source_root: Path | None = None):
    import_dir = library_root / "Imported_导入"
    source_import_dir = library_root / "Imported_ChineseBQB"
    source_catalog = SourceCatalog(source_root) if SourceCatalog else None
    source_preview_dir = library_root.parent / f"{library_root.name}.source-preview-cache"
    trash_root = library_root.parent / f"{library_root.name}.trash"

    class Handler(BaseHTTPRequestHandler):
        server_version = "CodexMemeManager/0.2"

        def log_message(self, format, *args):
            return

        def send_bytes(self, payload: bytes, content_type: str, status: int = 200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers(); self.wfile.write(payload)

        def send_json(self, value, status: int = 200):
            self.send_bytes(json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

        def body_json(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode())

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/":
                return self.send_bytes(INDEX_PATH.read_bytes(), "text/html; charset=utf-8")
            if parsed.path == "/api/assets":
                assets = read_json(manifest_path, [])
                config = read_json(config_path, {})
                values = {dimension: sorted({value for item in assets for value in (item.get("tags", {}).get(dimension) or [])}) for dimension in TAG_DIMENSIONS}
                return self.send_json({"assets": assets, "workflow_scenes": config.get("workflow_scenes", {}), "tag_values": values, "pending": len(tagging_queue(assets))})
            if parsed.path == "/api/config":
                return self.send_json(public_settings(read_json(config_path, {})))
            if parsed.path == "/api/presets":
                presets = []
                for path in sorted(PRESETS_PATH.glob("*.json")):
                    value = read_json(path, {})
                    if isinstance(value, dict) and isinstance(value.get("workflow_scenes"), dict):
                        presets.append(value)
                return self.send_json({"presets": presets})
            if parsed.path == "/api/source":
                if source_catalog is None:
                    return self.send_json({"enabled": False, "items": [], "total": 0, "catalog_total": 0, "local_total": 0, "preview_total": 0})
                query = urllib.parse.parse_qs(parsed.query)
                text_query = query.get("q", [""])[0]
                offset = max(0, int(query.get("offset", ["0"])[0]))
                limit = min(100, max(1, int(query.get("limit", ["60"])[0])))
                return self.send_json(source_catalog.search(text_query, offset, limit, source_import_dir, source_preview_dir))
            if parsed.path == "/api/source-media":
                if source_catalog is None:
                    return self.send_json({"error": "source integration is unavailable"}, 404)
                relative = urllib.parse.parse_qs(parsed.query).get("path", [""])[0]
                try:
                    payload = source_catalog.read(relative, allow_network=True, cache_root=source_preview_dir)
                except Exception as exc:
                    return self.send_json({"error": str(exc)}, 502)
                return self.send_bytes(payload, mimetypes.guess_type(relative)[0] or "application/octet-stream")
            if parsed.path == "/api/media":
                requested = Path(urllib.parse.parse_qs(parsed.query).get("path", [""])[0]).resolve()
                try: requested.relative_to(library_root)
                except ValueError: return self.send_json({"error": "outside library"}, 403)
                if not requested.is_file(): return self.send_json({"error": "not found"}, 404)
                return self.send_bytes(requested.read_bytes(), mimetypes.guess_type(requested.name)[0] or "application/octet-stream")
            return self.send_json({"error": "not found"}, 404)

        def do_POST(self):
            try:
                if self.path == "/api/asset":
                    body = self.body_json(); assets = read_json(manifest_path, [])
                    item = next((entry for entry in assets if entry.get("id") == body.get("id")), None)
                    if item is None: return self.send_json({"error": "not found"}, 404)
                    item["enabled"] = body.get("enabled") is not False
                    item["label"] = str(body.get("label") or item.get("label") or "").strip()
                    item["tags"] = {dimension: [str(value).strip() for value in body.get("tags", {}).get(dimension, []) if str(value).strip()] for dimension in TAG_DIMENSIONS}
                    item["tagging"] = {"status": "corrected", "source": "manual", "confidence": 1.0}
                    write_json_atomic(manifest_path, assets); return self.send_json({"ok": True})
                if self.path == "/api/config":
                    body = self.body_json(); config = read_json(config_path, {})
                    updated = update_settings(config, body)
                    backup = backup_config(config_path)
                    write_json_atomic(config_path, updated)
                    return self.send_json({"ok": True, "backup_path": backup.as_posix(), "settings": public_settings(updated)})
                if self.path == "/api/import":
                    body = self.body_json(); filename = safe_name(str(body.get("name") or "")); extension = Path(filename).suffix.lower()
                    if extension not in ALLOWED_EXTENSIONS: return self.send_json({"error": "unsupported type"}, 400)
                    raw = base64.b64decode(str(body.get("data") or ""), validate=True)
                    if not raw or len(raw) > 25 * 1024 * 1024: return self.send_json({"error": "invalid size"}, 400)
                    import_dir.mkdir(parents=True, exist_ok=True); target = import_dir / filename; index = 1
                    while target.exists(): target = import_dir / f"{Path(filename).stem}-{index}{extension}"; index += 1
                    descriptor, temporary = tempfile.mkstemp(prefix=".upload-", dir=import_dir)
                    with os.fdopen(descriptor, "wb") as handle: handle.write(raw)
                    os.replace(temporary, target)
                    assets = build_manifest(library_root, manifest_path); write_json_atomic(manifest_path, assets)
                    return self.send_json({"ok": True, "path": target.as_posix(), "pending": len(tagging_queue(assets))})
                if self.path == "/api/source/import":
                    if source_catalog is None:
                        return self.send_json({"error": "source integration is unavailable"}, 404)
                    body = self.body_json(); paths = body.get("paths")
                    if not isinstance(paths, list) or not paths or len(paths) > 200:
                        return self.send_json({"error": "select 1-200 source images"}, 400)
                    result = source_catalog.import_many([str(path) for path in paths], source_import_dir, source_preview_dir)
                    assets = build_manifest(library_root, manifest_path); write_json_atomic(manifest_path, assets)
                    result.update({"assets": len(assets), "pending": len(tagging_queue(assets))})
                    return self.send_json(result)
                if self.path == "/api/assets/delete":
                    body = self.body_json(); ids = body.get("ids")
                    if body.get("confirm") is not True or not isinstance(ids, list) or not ids or len(ids) > 500:
                        return self.send_json({"error": "confirmed selection of 1-500 assets required"}, 400)
                    assets = read_json(manifest_path, [])
                    result = move_assets_to_trash(library_root, assets, [str(value) for value in ids], trash_root)
                    refreshed = build_manifest(library_root, manifest_path); write_json_atomic(manifest_path, refreshed)
                    result.update({"assets": len(refreshed), "pending": len(tagging_queue(refreshed))})
                    return self.send_json(result)
                if self.path == "/api/refresh":
                    assets = build_manifest(library_root, manifest_path); write_json_atomic(manifest_path, assets)
                    queue = tagging_queue(assets); write_json_atomic(library_root / ".tagging_queue.json", queue)
                    return self.send_json({"ok": True, "assets": len(assets), "pending": len(queue)})
                return self.send_json({"error": "not found"}, 404)
            except Exception as exc:
                return self.send_json({"error": str(exc)}, 400)

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=default_manifest_path())
    parser.add_argument("--config", type=Path, default=default_config_path())
    parser.add_argument("--source", type=Path, help="Optional local ChineseBQB checkout")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args(); root = args.library.expanduser().resolve()
    if not root.is_dir(): raise SystemExit(f"Library not found: {root}")
    source_root = args.source.expanduser().resolve() if args.source else None
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_factory(root, args.manifest, args.config, source_root))
    url = f"http://127.0.0.1:{args.port}"; print(f"Codex Meme manager: {url}")
    if not args.no_open: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
