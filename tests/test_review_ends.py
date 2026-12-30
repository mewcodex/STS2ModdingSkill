"""Behavioral checks for the skill's offline decision audit."""

from collections import Counter
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "sts2-play/scripts/review_ends.py"
spec = importlib.util.spec_from_file_location("review_ends", SCRIPT)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


def frame(turn, hp, action="end_turn", *, floor=6, act=1, screen="COMBAT", status="completed"):
    return {
        "screen": screen,
        "status": status,
        "action": {
            "action": action,
            "args": {"card_index": 0, "target_index": 1} if action == "play_card" else {},
        },
        "options": [{"command": {"action": "end_turn"}}],
        "raw": {
            "context": {"act": act, "floor": floor, "round": turn, "energy": 0},
            "player": {"hp": hp, "block": 4},
            "enemies": [{"hp": 50, "block": 0, "intents": ["must-not-print"]}],
            "hand": [{"name": "打击", "type": "Attack"}, {"name": "感染", "type": "Status"}],
        },
    }


class ReviewEnd(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "manual-trajectory.jsonl"

    def run_cli(self, rows, *args):
        self.path.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8-sig")
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(SCRIPT), str(self.path), *args],
            capture_output=True,
            encoding="utf8",
        )

    def test_no_spare_energy_and_only_end_still_appears_in_loss_mode(self):
        end = frame(2, 30)
        self.assertIsNone(review.describe(end, 3))
        self.assertIn("仅结束", review.describe(end, 3, True))
        result = self.run_cli([end, frame(3, 25), frame(4, 13), frame(5, 19)], "--losses", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("L2→3", result.stdout)
        self.assertIn("25→13", result.stdout)
        self.assertNotIn("L1→2", result.stdout)
        self.assertIn("感染", result.stdout)
        self.assertNotIn("must-not-print", result.stdout)

    def test_reject_unreliable_pairs(self):
        for before, after, cuts in [
            (frame(3, 40), frame(4, 9), {1}),
            (frame(3, 40), frame(4, 9, floor=7), set()),
            (frame(3, 40), frame(4, 9, act=2), set()),
            (frame(3, 40), frame(1, 9), set()),
            (frame(3, 40), frame(3, 9), set()),
            (frame(3, 40), frame(6, 9), set()),
            (frame(3, 40), frame(4, 9, screen="REWARD"), set()),
            (frame(3, 40, status="pending"), frame(4, 9), set()),
            (frame(3, 40), frame(4, None), set()),
        ]:
            counts = Counter()
            groups = review.turns(enumerate([before, after], 1), cuts)
            self.assertEqual(list(review.losses(groups, cuts, counts)), [])
            self.assertEqual(counts["可比"], 0)

    def test_next_round_picker_and_pending_card_keep_their_own_status(self):
        data = [
            frame(1, 50),
            frame(2, 47, "select_cards", screen="CARD_SELECTION"),
            frame(2, 45, "play_card", status="pending"),
            frame(2, 45),
            frame(3, 39),
        ]
        result = self.run_cli(data, "--turn", "L3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("L2 completed", result.stdout)
        self.assertIn("L3 pending", result.stdout)
        self.assertIn("打击 →1", result.stdout)
        self.assertNotIn("L1 ", result.stdout)
        self.assertNotIn("L5 ", result.stdout)
        self.assertNotIn("must-not-print", result.stdout)
        result = self.run_cli(data, "--losses", "5")
        self.assertIn("50→47", result.stdout)
        self.assertIn("45→39", result.stdout)

    def test_same_round_extra_turns_and_technical_recovery_do_not_merge(self):
        data = [frame(1, 20), frame(1, 19, "play_card"), frame(1, 18, "play_card"), frame(1, 17)]
        groups = review.turns(enumerate(data, 1), {2})
        self.assertEqual([[x[0] for x in group] for group, _ in groups], [[1], [2], [3, 4]])

    def test_show_selected_names_only_from_the_current_prompt(self):
        one, two = [frame(3, 24, "select_cards", screen="CARD_SELECTION") for _ in range(2)]
        for x, prompt, cards in [
            (one, "combat_choice", ["甲", "乙", "丙"]),
            (two, "exhaust", ["丙", "甲", "乙"]),
        ]:
            x["raw"]["selection_context"] = {"purpose": prompt, "source_zone": "hand"}
            x["raw"]["cards"] = [{"name": k, "index": i} for i, k in enumerate(cards)]
            x["action"]["args"]["indices"] = "0,1"
        result = self.run_cli([one, two, frame(3, 24)], "--turn", "L2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("combat_choice/hand 0 甲, 1 乙", result.stdout)
        self.assertIn("exhaust/hand 0 丙, 1 甲", result.stdout)
        two["raw"]["cards"][0]["index"] = 8
        self.assertNotIn("丙", review.chosen(two))

    def test_detail_shows_one_public_hand_but_no_previews_or_hidden_data(self):
        first = frame(2, 41, "play_card")
        r = first["raw"]
        r["hand"][0].update(
            {
                "costs_x": True,
                "affliction": "TAINTED",
                "affliction_amount": 3,
                "stats": {"block": 5, "hidden": "must-not-print"},
                "preview_stats": {"damage": "must-not-print"},
            }
        )
        r["draw_pile"] = [{"name": "must-not-print"}]
        r["player"]["relics"] = [{"name": "折扇", "counter": 0}]
        end = frame(2, 41)
        end["raw"]["player"]["relics"] = [{"name": "must-not-print"}]
        result = self.run_cli([first, end, frame(3, 20)], "--turn", "L1", "--detail")
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("@X", "TAINTED×3", "block=5", "折扇×0", "41→20"):
            self.assertIn(text, result.stdout)
        self.assertNotIn("must-not-print", result.stdout + result.stderr)

    def test_sparse_potion_slots_and_self_target(self):
        row = frame(1, 40, "use_potion")
        row["raw"]["player"]["potions"] = [None, {"index": 3, "name": "力量药"}]
        row["action"]["args"] = {"potion_index": 3}
        self.assertEqual(review.chosen(row), "用药 p3 力量药")
        row["action"]["args"]["potion_index"] = 1
        self.assertEqual(review.chosen(row), "用药 p1")
        card = frame(1, 40, "play_card")
        card["action"]["args"]["target_index"] = -1
        self.assertIn("→自", review.chosen(card))

    def test_room_change_or_noncombat_picker_does_not_bridge(self):
        end = frame(2, 41)
        end["raw"]["context"]["current_boss"] = "first"
        after = frame(3, 10, "select_cards", screen="CARD_SELECTION")
        after["raw"]["context"]["current_boss"] = "second"
        for case in ("boss", "noncombat"):
            if case == "noncombat":
                after["raw"]["context"]["current_boss"] = "first"
                after["raw"]["selection_context"] = {"in_combat": False}
            result = self.run_cli([end, after], "--turn", "L1")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("41→10", result.stdout)
            self.assertIn("没有可直接比较", result.stdout)

    def test_match_marks_by_run_without_exposing_notes(self):
        self.path.with_name("session.json").write_text(
            json.dumps({"profile": "A", "character": "B", "seed": "S"}), encoding="utf8"
        )
        for seed, expected in [("S", {1, 5}), ("old", None)]:
            self.path.with_name(".play-notes.json").write_text(
                json.dumps(
                    {
                        "run": ["A", "B", seed],
                        "marks": [
                            {"kind": "sl", "after": 1, "text": "private"},
                            {"kind": "tech", "after": 5},
                            {"kind": "pause", "after": 9},
                        ],
                    }
                ),
                encoding="utf8",
            )
            self.assertEqual(review.boundaries(self.path), expected)
            result = self.run_cli([frame(1, 60), frame(2, 30)], "--losses", "5")
            self.assertEqual("60→30" in result.stdout, seed != "S")
            self.assertNotIn("private", result.stdout + result.stderr)

    def test_corrupt_recovery_mark_never_produces_pair(self):
        self.path.with_name("session.json").write_text(
            json.dumps({"profile": "A", "character": "B", "seed": "S"}), encoding="utf8"
        )
        for bad in [
            [],
            {"run": ["A", "B", "S"], "marks": [None]},
            {"run": ["A", "B", "S"], "marks": [{"kind": "sl", "after": True}]},
        ]:
            self.path.with_name(".play-notes.json").write_text(json.dumps(bad), encoding="utf8")
            result = self.run_cli([frame(1, 60), frame(2, 30)], "--losses", "5")
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            self.assertNotIn("60→30", result.stdout)

    def test_noncombat_and_malformed_records(self):
        for rows, args in [
            ([frame(1, 40, screen="EVENT")], ["--turn", "1"]),
            ([frame(1, 40)], ["--detail"]),
            ([frame(1, 40)], ["--turn", "0"]),
            ([frame(1, 40)], ["--losses", "0"]),
            ([{"unrelated": 1}], []),
        ]:
            result = self.run_cli(rows, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
