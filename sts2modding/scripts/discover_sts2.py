"""Discover STS2 installations and user-data paths without modifying them."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from sts2_io import file_info, is_manifest, pck_header, strict_json, walk_files

APP_ID = "2868840"


def field(text, key):
    match = re.search(r'"' + re.escape(key) + r'"\s*"((?:\\.|[^"\\])*)"', text, re.I)
    return match.group(1).replace("\\\\", "\\").replace('\\"', '"') if match else None


def default_steam_roots():
    if sys.platform == "win32":
        import winreg
        for hive, key, value in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, key) as registry_key:
                    yield Path(winreg.QueryValueEx(registry_key, value)[0])
            except OSError:
                pass
        if os.environ.get("ProgramFiles(x86)"):
            yield Path(os.environ["ProgramFiles(x86)"]) / "Steam"
    elif sys.platform == "darwin":
        yield Path.home() / "Library/Application Support/Steam"
    else:
        yield Path.home() / ".steam/steam"
        yield Path.home() / ".local/share/Steam"
        yield Path.home() / ".var/app/com.valvesoftware.Steam/data/Steam"


def default_user_root():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming"))) / "SlayTheSpire2"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/SlayTheSpire2"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "SlayTheSpire2"


def inventory_mods(root, warnings):
    mods = []
    try:
        for path in walk_files(root):
            if path.suffix.lower() != ".json":
                continue
            try:
                value = strict_json(path)
                if is_manifest(value):
                    mods.append({"manifest": str(path), "id": value.get("id"),
                                 "version": value.get("version"), "dependencies": value.get("dependencies"),
                                 "affects_gameplay": value.get("affects_gameplay", True)})
            except (OSError, ValueError) as error:
                warnings.append(f"Could not read JSON {path}: {error}")
    except OSError as error:
        warnings.append(f"Incomplete mod inventory for {root}: {error}")
    return mods


def user_inventory(root, warnings):
    result = {"root": str(root), "exists": root.is_dir(), "save_directories": [], "logs": []}
    if not root.is_dir():
        return result
    try:
        # Only directory names are inspected. Never read save/profile contents.
        for platform in ("steam", "default", "editor"):
            base = root / platform
            if not base.is_dir():
                continue
            for account in sorted(base.iterdir()):
                if not account.is_dir() or account.is_symlink():
                    continue
                for profile_root in (account, account / "modded"):
                    if not profile_root.is_dir():
                        continue
                    for profile in sorted(profile_root.glob("profile*")):
                        saves = profile / "saves"
                        if saves.is_dir():
                            result["save_directories"].append(str(saves))
        if (root / "saves").is_dir():
            result["save_directories"].append(str(root / "saves"))
        logs = root / "logs"
        if logs.is_dir():
            files = sorted((p for p in logs.iterdir() if p.is_file() and not p.is_symlink()),
                           key=lambda p: p.stat().st_mtime_ns, reverse=True)
            result["logs"] = [file_info(p) for p in files[:12]]
    except OSError as error:
        warnings.append(f"Incomplete user-data inventory: {error}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", type=Path, help="Explicit installation root; preferred over autodetection")
    parser.add_argument("--steam-root", type=Path, action="append", default=[], help="Repeat for additional Steam roots/libraries")
    parser.add_argument("--user-dir", type=Path, help="Actual user:// root, e.g. a Proton prefix path")
    parser.add_argument("--hash", action="store_true", help="Hash game assemblies (not the large game PCK)")
    parser.add_argument("--brief", action="store_true",
                        help="Only report game installations and versions. Skip mod and user-data inventories.")
    args = parser.parse_args()
    warnings, errors = [], []
    roots = {p.expanduser().resolve() for p in [*args.steam_root, *default_steam_roots()] if p.is_dir()}
    libraries = set(roots)
    for root in sorted(roots):
        vdf = root / "steamapps/libraryfolders.vdf"
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8-sig")
                for value in re.findall(r'"path"\s*"((?:\\.|[^"\\])*)"', text):
                    libraries.add(Path(value.replace("\\\\", "\\")).expanduser().resolve())
            except (OSError, UnicodeError) as error:
                warnings.append(f"Cannot read {vdf}: {error}")
    candidates = {}
    for library in sorted(libraries):
        acf = library / f"steamapps/appmanifest_{APP_ID}.acf"
        if not acf.is_file():
            continue
        try:
            text = acf.read_text(encoding="utf-8-sig")
            install = field(text, "installdir")
            if install:
                path = (library / "steamapps/common" / install).resolve()
                candidates[path] = {"steam_manifest": str(acf), "buildid": field(text, "buildid"),
                                    "beta_key": field(text, "BetaKey"), "library": str(library)}
        except (OSError, UnicodeError) as error:
            warnings.append(f"Cannot read {acf}: {error}")
    if args.game_dir:
        explicit = args.game_dir.expanduser().resolve()
        candidates = {explicit: candidates.get(explicit, {})}
    installations = []
    for game, steam in candidates.items():
        if not game.is_dir():
            errors.append(f"Game directory not found: {game}")
            continue
        item = {"game_dir": str(game), **steam, "assemblies": [], "packs": [], "release_info": [], "runtime_configs": []}
        try:
            excluded = {p.name for p in game.iterdir() if p.is_dir() and p.name.lower().startswith("mods")}
            for path in walk_files(game, skip=excluded | {".git"}, max_depth=6):
                name = path.name.lower()
                if name == "sts2.dll":
                    item["assemblies"].append(file_info(path, args.hash))
                elif name == "slaythespire2.pck":
                    item["packs"].append({**file_info(path), **pck_header(path)})
                elif name == "release_info.json":
                    item["release_info"].append({"path": str(path), "data": strict_json(path)})
                elif name == "sts2.runtimeconfig.json":
                    item["runtime_configs"].append({"path": str(path), "data": strict_json(path)})
            if not item["assemblies"]:
                errors.append(f"No sts2.dll found within supported discovery depth: {game}")
            mac_exe_dir = game / "SlayTheSpire2.app/Contents/MacOS"
            exe_dir = mac_exe_dir if mac_exe_dir.is_dir() else (game / "Contents/MacOS" if (game / "Contents/MacOS").is_dir() else game)
            item["local_mods_root"] = str(exe_dir / "mods")
            if not args.brief:
                item["local_mods"] = inventory_mods(exe_dir / "mods", warnings)
        except (OSError, ValueError) as error:
            errors.append(f"Incomplete installation scan for {game}: {error}")
        installations.append(item)
    if not installations:
        errors.append("No STS2 installation found; pass --game-dir or inspect Steam Installed Files")
    if args.brief:
        summary = [{"game_dir": item["game_dir"], "buildid": item.get("buildid"),
                    "beta_key": item.get("beta_key"), "assemblies": item["assemblies"],
                    "release_info": item["release_info"]} for item in installations]
        print(json.dumps({"app_id": APP_ID, "installations": summary, "warnings": warnings,
                          "errors": errors, "scope": "Installations only; no mods or user data scanned."},
                         ensure_ascii=False))
        return 1 if errors else 0
    workshop = []
    for library in sorted(libraries):
        root = library / f"steamapps/workshop/content/{APP_ID}"
        if root.is_dir():
            workshop.append({"root": str(root), "mods": inventory_mods(root, warnings)})
    result = {"app_id": APP_ID, "installations": installations, "workshop": workshop,
              "user_data": user_inventory((args.user_dir or default_user_root()).expanduser().resolve(), warnings),
              "warnings": warnings, "errors": errors,
              "scope": "Read-only discovery; paths/versions do not prove which mods are enabled or loaded. Native user-data default; override for Proton."}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
