"""Focused, offline regression tests for the read-only skill helpers."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sts2modding" / "scripts"))
import check_package as checker
import discover_sts2 as discover


def invoke(module, *args):
    out = io.StringIO()
    with patch.object(sys, "argv", [module.__name__, *map(str, args)]), redirect_stdout(out):
        code = module.main()
    return code, json.loads(out.getvalue())


def package(path, name):
    path.mkdir(parents=True)
    manifest = dict(id=name, version="1", has_dll=True, has_pck=True,
                    min_game_version="0.115.0", affects_gameplay=True, extra_dlls=["Extra.dll"])
    (path / (name + ".json")).write_text(json.dumps(manifest), encoding="utf-8")
    (path / (name + ".dll")).write_bytes(b"test")
    (path / "Extra.dll").write_bytes(b"extra")
    (path / (name + ".pck")).write_bytes(b"GDPC" + struct.pack("<4I", 3, 4, 5, 1))


class SkillTools(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "content"
        self.mods = self.root / "mods"
        self.target = self.mods / "item-42"
        package(self.source, "Example")
        package(self.target, "Example")

    def compare(self, *args):
        return invoke(checker, self.source, "--compare-to", self.mods, *args)

    def test_only_selected_artifacts_are_hashed_once(self):
        other = self.mods / "other"
        package(other, "Other")
        (other / "Extra.dll").unlink()
        with patch.object(checker, "sha256", wraps=checker.sha256) as hashed:
            code, result = self.compare("--brief")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["matched_files"], 4)
        self.assertCountEqual([c.args[0] for c in hashed.call_args_list],
                              [*self.source.iterdir(), *self.target.iterdir()])
        self.assertEqual(self.compare("--audit-all")[0], 1)

    def test_changed_and_missing_files(self):
        (self.target / "Example.dll").write_bytes(b"fake")
        code, result = self.compare()
        self.assertEqual(code, 1)
        self.assertEqual(sum(not x["same_sha256"] for x in result["comparison"]), 1)
        (self.target / "Example.dll").write_bytes(b"test")
        (self.target / "Extra.dll").unlink()
        code, result = self.compare("--brief")
        self.assertEqual(code, 1)
        self.assertEqual(result["matched_files"], 3)

    def test_ambiguous_and_missing_ids(self):
        duplicate = self.mods / "nested" / "other"
        package(duplicate, "Example")
        (duplicate / "Example.json").rename(duplicate / "alternate.json")
        code, result = self.compare()
        self.assertEqual(code, 1)
        self.assertEqual(result["comparison"], [])
        (duplicate / "alternate.json").unlink()
        (self.target / "Example.json").unlink()
        self.assertEqual(self.compare("--brief")[0], 1)

    def test_workshop_brief_preserves_warnings(self):
        (self.root / "workshop.json").write_text('{"dependencies":[]}', encoding="utf-8")
        (self.root / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.root / "mod_id.txt").write_text("123", encoding="utf-8")
        code, result = invoke(checker, self.root, "--workshop", "--brief")
        self.assertEqual(code, 0, result)
        self.assertEqual(str(result["workshop"]["published_file_id"]), "123")
        self.assertTrue(any("dependencies" in w for w in result["warnings"]))

    def test_brief_discovery_skips_inventories(self):
        (self.root / "sts2.dll").write_bytes(b"test")
        with patch.object(discover, "default_steam_roots", return_value=[]), \
             patch.object(discover, "inventory_mods", side_effect=AssertionError), \
             patch.object(discover, "user_inventory", side_effect=AssertionError):
            code, result = invoke(discover, "--game-dir", self.root, "--brief", "--hash")
            self.assertEqual(code, 0, result)
            self.assertIn("sha256", result["installations"][0]["assemblies"][0])
            self.assertEqual(invoke(discover, "--game-dir", self.root / "missing", "--brief")[0], 1)


if __name__ == "__main__":
    unittest.main()
