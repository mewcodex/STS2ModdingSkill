"""Read-only helpers for the STS2 skill. Python 3.10+, standard library only."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct


def strict_json(path: Path):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_pairs)


def walk_files(root: Path, skip=(), max_depth: int | None = None):
    """Do not follow symlinks or Windows junctions; report inaccessible trees."""
    if not root.is_dir():
        return
    def on_error(error):
        raise error
    for current, dirs, files in os.walk(root, followlinks=False, onerror=on_error):
        current_path = Path(current)
        depth = len(current_path.relative_to(root).parts)
        kept = []
        for name in sorted(dirs):
            child = current_path / name
            attrs = getattr(child.lstat(), "st_file_attributes", 0)
            if name not in skip and not child.is_symlink() and not attrs & 0x400:
                kept.append(name)
        dirs[:] = kept if max_depth is None or depth < max_depth else []
        for name in sorted(files):
            child = current_path / name
            attrs = getattr(child.lstat(), "st_file_attributes", 0)
            if not child.is_symlink() and not attrs & 0x400:
                yield child


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_info(path: Path, with_hash=False) -> dict:
    stat = path.stat()
    result = {"path": str(path), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    if with_hash:
        result["sha256"] = sha256(path)
    return result


def pck_header(path: Path) -> dict:
    with path.open("rb") as handle:
        header = handle.read(20)
    if len(header) != 20 or header[:4] != b"GDPC":
        raise ValueError("Not a standalone Godot PCK header (expected GDPC + version fields)")
    version, major, minor, patch = struct.unpack("<4I", header[4:])
    return {"pack_format": version, "engine_version": f"{major}.{minor}.{patch}",
            "scope": "header only; entries/imports/runtime compatibility not validated"}


def is_manifest(value) -> bool:
    return isinstance(value, dict) and (
        "has_dll" in value or "has_pck" in value
        or ("id" in value and ("extra_dlls" in value or "extra_pcks" in value))
    )
