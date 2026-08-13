"""Offline-first ChineseBQB catalog, import, and recoverable deletion helpers."""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

try:
    from .library import ALLOWED_EXTENSIONS
except ImportError:
    from library import ALLOWED_EXTENSIONS


MAX_ASSET_BYTES = 25 * 1024 * 1024


def safe_relative(value: str) -> Path:
    posix = PurePosixPath(value)
    if posix.is_absolute() or not posix.parts or ".." in posix.parts:
        raise ValueError("invalid source path")
    return Path(*posix.parts)


class SourceCatalog:
    def __init__(self, root: Path | None):
        self.root = root.resolve() if root else None
        self.paths = self._index()
        self.path_set = set(self.paths)

    @property
    def enabled(self) -> bool:
        return self.root is not None

    def _index(self) -> list[str]:
        if self.root is None:
            return []
        if not self.root.is_dir():
            raise ValueError(f"ChineseBQB source not found: {self.root}")
        paths = set()
        if (self.root / ".git").exists():
            completed = subprocess.run(
                ["git", "-C", str(self.root), "ls-tree", "-r", "--name-only", "HEAD"],
                capture_output=True, text=True, timeout=30, check=False,
            )
            if completed.returncode == 0:
                paths.update(line for line in completed.stdout.splitlines() if Path(line).suffix.lower() in ALLOWED_EXTENSIONS)
        paths.update(
            path.relative_to(self.root).as_posix() for path in self.root.rglob("*")
            if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS
        )
        return sorted(paths)

    def search(self, query: str, offset: int, limit: int, import_root: Path, preview_root: Path | None = None) -> dict:
        query = query.strip().casefold()
        matches = [path for path in self.paths if not query or query in path.casefold()]
        page = matches[offset:offset + limit]
        items = []
        for relative in page:
            local = (self.root / safe_relative(relative)).is_file()
            target = import_root / safe_relative(relative)
            preview = preview_root / safe_relative(relative) if preview_root else None
            items.append({
                "id": hashlib.sha1(relative.encode()).hexdigest()[:12],
                "path": relative,
                "label": Path(relative).stem,
                "category": safe_relative(relative).parts[0] if len(safe_relative(relative).parts) > 1 else "根目录",
                "available_local": local,
                "preview_cached": bool(preview and preview.is_file()),
                "imported": target.is_file(),
            })
        return {
            "enabled": self.enabled, "total": len(matches), "offset": offset,
            "limit": limit, "items": items,
            "catalog_total": len(self.paths),
            "local_total": sum((self.root / safe_relative(path)).is_file() for path in self.paths),
            "preview_total": sum((preview_root / safe_relative(path)).is_file() for path in self.paths) if preview_root else 0,
        }

    def read(self, relative: str, allow_network: bool, cache_root: Path | None = None) -> bytes:
        relative_path = safe_relative(relative)
        if relative_path.as_posix() not in self.path_set:
            raise FileNotFoundError("source image is not in the catalog")
        local = self.root / relative_path
        cached = cache_root / relative_path if cache_root else None
        if local.is_file():
            payload = local.read_bytes()
        elif cached and cached.is_file():
            payload = cached.read_bytes()
        elif allow_network and (self.root / ".git").exists():
            completed = subprocess.run(
                ["git", "-C", str(self.root), "show", f"HEAD:{relative_path.as_posix()}"],
                capture_output=True, timeout=90, check=False,
            )
            if completed.returncode != 0:
                detail = completed.stderr.decode("utf-8", "replace").strip()
                raise RuntimeError(f"GitHub blob download failed: {detail or 'network unavailable'}")
            payload = completed.stdout
            if not payload or len(payload) > MAX_ASSET_BYTES:
                raise ValueError("invalid source image size")
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                descriptor, temporary = tempfile.mkstemp(prefix=".source-preview-", dir=cached.parent)
                try:
                    with os.fdopen(descriptor, "wb") as handle:
                        handle.write(payload)
                    os.replace(temporary, cached)
                finally:
                    if os.path.exists(temporary):
                        os.unlink(temporary)
        else:
            raise FileNotFoundError("source image is not cached locally")
        if not payload or len(payload) > MAX_ASSET_BYTES:
            raise ValueError("invalid source image size")
        return payload

    def import_many(self, relatives: list[str], import_root: Path, cache_root: Path | None = None) -> dict:
        imported, skipped, errors = [], [], []
        for relative in dict.fromkeys(relatives):
            try:
                relative_path = safe_relative(relative)
                if relative_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                    raise ValueError("unsupported image type")
                target = import_root / relative_path
                if target.exists():
                    skipped.append(relative); continue
                payload = self.read(relative, allow_network=True, cache_root=cache_root)
                target.parent.mkdir(parents=True, exist_ok=True)
                descriptor, temporary = tempfile.mkstemp(prefix=".source-import-", dir=target.parent)
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(payload)
                os.replace(temporary, target)
                imported.append(relative)
            except Exception as exc:
                errors.append({"path": relative, "error": str(exc)})
        return {"imported": imported, "skipped": skipped, "errors": errors}
