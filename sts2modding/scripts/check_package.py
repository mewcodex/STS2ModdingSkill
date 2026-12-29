"""Read-only STS2 package lint and optional deployed-artifact comparison."""
from __future__ import annotations

import argparse
from functools import cache
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from sts2_io import file_info, is_manifest, pck_header, sha256, strict_json, walk_files


def unsafe_filename(name):
    return (not isinstance(name, str) or not name or name in {".", ".."}
            or any(c in '/\\:*?"<>|' or ord(c) < 32 or 127 <= ord(c) <= 159 for c in name))


def scan(root: Path, errors: list, warnings: list, *, wanted=None, digest=sha256):
    """Scan all manifests for matching IDs, but only inspect selected payloads."""
    def describe(path):
        return {**file_info(path), "sha256": digest(path)}

    manifests = []
    if not root.is_dir():
        errors.append(f"Directory not found: {root}")
        return manifests
    for path in walk_files(root):
        if wanted is None:
            relative = path.relative_to(root)
            if any(part in {".git", "bin", "obj", ".godot"} for part in relative.parts):
                warnings.append(f"Review development/cache content in payload: {relative}")
            if path.name.lower() in {"sts2.dll", "godotsharp.dll", "0harmony.dll", "slaythespire2.pck"}:
                warnings.append(f"Review bundled game/shared binary; normally not a mod payload: {relative}")
        if path.suffix.lower() != ".json":
            continue
        try:
            data = strict_json(path)
        except (OSError, ValueError) as error:
            likely = path.with_suffix(".dll").is_file() or path.with_suffix(".pck").is_file() or path.name == "mod_manifest.json"
            if wanted is not None and path.stem not in wanted:
                # Unknown IDs cannot be silently considered checked.
                if likely or isinstance(error, OSError):
                    warnings.append(f"Could not identify comparison manifest {path}: {error}")
                continue
            (errors if likely or wanted is not None else warnings).append(f"Invalid JSON {path}: {error}")
            continue
        if not is_manifest(data):
            continue
        mod_id = data.get("id")
        if wanted is not None and (not isinstance(mod_id, str) or mod_id not in wanted):
            continue
        if unsafe_filename(mod_id) or mod_id != mod_id.strip():
            errors.append(f"Missing/unsafe manifest id: {path}")
            continue
        item = {"id": mod_id, "version": data.get("version"), "manifest": str(path), "files": [describe(path)]}
        if path.name != mod_id + ".json":
            warnings.append(f"Noncanonical manifest filename: {path.name}; prefer {mod_id}.json for distribution")
        if not isinstance(data.get("version"), str) or not data["version"].strip():
            warnings.append(f"{mod_id}: missing version; duplicate selection and dependencies may be ambiguous")
        if "min_game_version" not in data:
            warnings.append(f"{mod_id}: minimum tested game version not declared")
        if "affects_gameplay" not in data:
            warnings.append(f"{mod_id}: affects_gameplay omitted; v0.111 defaults true")
        elif type(data["affects_gameplay"]) is not bool:
            errors.append(f"{mod_id}: affects_gameplay must be a JSON boolean")
        artifacts = []
        for key, suffix in (("has_dll", ".dll"), ("has_pck", ".pck")):
            enabled = data.get(key, False)
            artifact = path.parent / (mod_id + suffix)
            if type(enabled) is not bool:
                errors.append(f"{mod_id}: {key} must be a JSON boolean")
            elif enabled:
                artifacts.append((key, artifact))
            elif artifact.is_file():
                warnings.append(f"{artifact.name} exists but {key} is false/omitted")
        for key, suffix in (("extra_dlls", ".dll"), ("extra_pcks", ".pck")):
            names = data.get(key)
            if names is None:
                continue
            if not isinstance(names, list):
                errors.append(f"{mod_id}: {key} must be an array of filenames or null")
                continue
            for name in names:
                if unsafe_filename(name) or not name.endswith(suffix):
                    errors.append(f"{mod_id}: {key} expects a plain filename ending in {suffix}, got {name!r}")
                    continue
                artifacts.append((key, path.parent / name))
        for key, artifact in artifacts:
            if not artifact.is_file():
                errors.append(f"{mod_id}: {key} declares missing {artifact}")
                continue
            if artifact.stat().st_size == 0:
                errors.append(f"Empty artifact: {artifact}")
            info = describe(artifact)
            if artifact.suffix == ".pck":
                try:
                    info["pck_header"] = pck_header(artifact)
                except ValueError as error:
                    errors.append(f"{artifact}: {error}")
            item["files"].append(info)
        deps = data.get("dependencies", [])
        if deps is None:
            deps = []
        if not isinstance(deps, list):
            errors.append(f"{mod_id}: dependencies must be an array")
        else:
            for dep in deps:
                if isinstance(dep, str):
                    warnings.append(f"{mod_id}: legacy dependency string {dep!r}; check target game parser")
                elif not isinstance(dep, dict) or not isinstance(dep.get("id"), str) or not dep["id"]:
                    errors.append(f"{mod_id}: invalid runtime dependency {dep!r}")
                elif dep["id"] == mod_id:
                    errors.append(f"{mod_id}: self-dependency")
                elif "min_version" in dep and dep["min_version"] is not None and not isinstance(dep["min_version"], str):
                    errors.append(f"{mod_id}: dependency min_version must be a string or null")
        manifests.append(item)
    seen = {}
    for item in manifests:
        if item["id"] in seen:
            errors.append(f"Duplicate mod id {item['id']}: {seen[item['id']]} and {item['manifest']}")
        seen[item["id"]] = item["manifest"]
    if not manifests and wanted is None:
        errors.append(f"No runtime mod manifest found under {root}")
    return manifests


def workshop_check(root, errors, warnings):
    result = {}
    path = root / "workshop.json"
    try:
        data = strict_json(path)
        if not isinstance(data, dict):
            raise ValueError("workshop.json must be a JSON object")
        result["explicit_fields"] = sorted(data)
        visibility = data.get("visibility")
        if visibility is not None and visibility not in {"public", "private", "unlisted", "friends_only"}:
            errors.append(f"Unsupported workshop visibility: {visibility}")
        for key in ("title", "description", "visibility", "changeNote", "minBranch", "maxBranch"):
            if data.get(key) is not None and not isinstance(data[key], str):
                errors.append(f"Workshop {key} must be a string or null")
        for key in ("dependencies", "tags", "contentDescriptors"):
            if data.get(key) is not None and not isinstance(data[key], list):
                errors.append(f"Workshop {key} must be an array or null")
        deps = data.get("dependencies")
        if isinstance(deps, list) and any(type(dep) is not int or dep <= 0 or dep > 2**64 - 1 for dep in deps):
            errors.append("Workshop dependencies must be positive uint64 numeric PublishedFileIds, not runtime mod names")
        for key in ("tags", "contentDescriptors"):
            if isinstance(data.get(key), list) and any(not isinstance(x, str) for x in data[key]):
                errors.append(f"Workshop {key} items must be strings")
        allowed = {"nudity", "frequent_violence", "adult_only", "gratuitous_nudity", "general_mature"}
        if isinstance(data.get("contentDescriptors"), list) and any(isinstance(x, str) and x not in allowed for x in data["contentDescriptors"]):
            errors.append("Unknown contentDescriptor; check the uploader version/template")
        if deps == []:
            warnings.append("Workshop dependencies=[] explicitly clears existing Required Items on update")
        warnings.append("Uploader source d7b7e6b sets required game branches on every upload; missing/null minBranch/maxBranch are not a preserve operation")
    except (OSError, ValueError) as error:
        errors.append(f"Invalid/missing workshop.json: {error}")
    image = root / "image.png"
    if not image.is_file():
        errors.append("Workshop workspace missing image.png")
    else:
        with image.open("rb") as handle:
            if handle.read(8) != b"\x89PNG\r\n\x1a\n":
                errors.append("image.png has no PNG signature")
        size = image.stat().st_size
        if size >= 1024 * 1024:
            errors.append("Workshop image.png must be smaller than 1 MiB; prefer below 1,000,000 bytes")
        elif size >= 1_000_000:
            warnings.append("Cover is close to 1 MB; reduce below 1,000,000 bytes")
        result["cover"] = file_info(image, True)
    id_file = root / "mod_id.txt"
    if id_file.is_file():
        value = id_file.read_text(encoding="utf-8-sig").strip()
        if not re.fullmatch(r"[0-9]+", value) or not 0 < int(value) <= 2**64 - 1:
            errors.append("mod_id.txt must contain one positive uint64 Workshop item ID")
        result["operation"] = "update"
        result["published_file_id"] = value
    else:
        result["operation"] = "create unless an explicit CLI ID is used"
        warnings.append("No mod_id.txt: official upload creates a new item unless a CLI ID is provided")
    previews = root / "previews"
    if previews.is_dir():
        warnings.append("previews directory exists: uploader reconciles by filename and removes missing old previews")
        for path in previews.iterdir():
            if path.is_file() and path.stat().st_size >= 1_000_000:
                warnings.append(f"Preview at/above 1 MB: {path.name}; reduce before upload")
    else:
        result["previews"] = "directory absent: existing extra previews preserved in checked uploader source"
    result["scope"] = "Static only; no Steam calls. Ownership, remote state and image decoding are not checked."
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Package directory, or uploader workspace with --workshop")
    parser.add_argument("--workshop", action="store_true")
    parser.add_argument("--compare-to", type=Path, help="Deployed mod directory or mods root; compare required artifacts by manifest ID")
    parser.add_argument("--audit-all", action="store_true",
                        help="Also validate unrelated mods under --compare-to (default: matching IDs only)")
    parser.add_argument("--brief", action="store_true", help="Compact JSON summary, errors and warnings")
    args = parser.parse_args()
    if args.audit_all and not args.compare_to:
        parser.error("--audit-all requires --compare-to; pass the directory as path to audit it alone")
    digest = cache(sha256)  # Invocation-local. Distinct paths are always checked independently.
    errors, warnings = [], []
    root = args.path.expanduser().resolve()
    result = {"path": str(root)}
    try:
        if args.workshop:
            result["workshop"] = workshop_check(root, errors, warnings)
        source = root / "content" if args.workshop else root
        result["manifests"] = scan(source, errors, warnings, digest=digest)
        if args.compare_to:
            other_errors, other_warnings = [], []
            target_root = args.compare_to.expanduser().resolve()
            wanted = None if args.audit_all else {item["id"] for item in result["manifests"]}
            result["comparison_scope"] = "all" if args.audit_all else "matching_ids"
            targets = scan(target_root, other_errors, other_warnings, wanted=wanted, digest=digest)
            result["comparison_scan_warnings"] = other_warnings
            # Errors are retained: a duplicate ID makes an apparent match ambiguous.
            errors.extend(f"Comparison target: {error}" for error in other_errors)
            mapping = {}
            for target in targets:
                key = target["id"]
                # The scan already reported a duplicate. Never present an arbitrary copy as a match.
                mapping[key] = None if key in mapping else target
            compared = []
            for item in result["manifests"]:
                target = mapping.get(item["id"])
                if target is None and item["id"] in mapping:
                    continue
                if not target:
                    errors.append(f"Deployed mod not found: {item['id']}")
                    continue
                directory = Path(target["manifest"]).parent
                for info in item["files"]:
                    original = Path(info["path"])
                    deployed = Path(target["manifest"]) if original == Path(item["manifest"]) else directory / original.name
                    matched = deployed.is_file() and digest(deployed) == info["sha256"]
                    compared.append({"source": str(original), "target": str(deployed), "same_sha256": matched})
                    if not matched:
                        errors.append(f"Missing/different deployed artifact: {deployed}")
            result["comparison"] = compared
    except (OSError, ValueError) as error:
        errors.append(str(error))
    result.update({"ok": not errors, "errors": errors, "warnings": list(dict.fromkeys(warnings)),
                   "scope": "Static package checks only. Does not prove managed DLL validity, resource dependency closure, successful loading, gameplay compatibility or actual enabled mods."})
    if args.brief:
        manifests = result.pop("manifests", [])
        result["mods"] = [{"id": m["id"], "version": m["version"], "files": len(m["files"])}
                          for m in manifests]
        if "comparison" in result:
            pairs = result.pop("comparison")
            result["compared_files"] = len(pairs)
            result["matched_files"] = sum(pair["same_sha256"] for pair in pairs)
        if "workshop" in result:
            result["workshop"] = {k: v for k, v in result["workshop"].items()
                                  if k in ("explicit_fields", "published_file_id", "previews")}
    print(json.dumps(result, ensure_ascii=False, indent=None if args.brief else 2))
    return 1 if errors else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
