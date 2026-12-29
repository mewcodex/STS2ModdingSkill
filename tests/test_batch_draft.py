"""Exercise the command parser and the submission boundary against recorded frames."""

import copy
import unittest
import io
import json
from contextlib import redirect_stdout

from test_chains import combat, option, Recorded, run, quick, step


def untargeted(attack=False):
    a, b, c = combat()
    a["frame"]["options"][1] = option("play_card", card_index=0)
    for where in (a["frame"]["raw"]["hand"], b["frame"]["raw"]["discard_pile"]):
        where[0].update(type="Attack" if attack else "Skill", target_type="AllEnemies")
    return a, b, c


class BatchDraft(unittest.TestCase):
    def test_stop_reason_names_fields_only(self):
        a, b, c = combat()
        a["frame"]["raw"]["front"] = "before"
        b["frame"]["raw"]["front"] = "do not echo values"
        api = Recorded(a, b, c)
        receipt = run(api, "chain 1 3")
        self.assertIn("front", receipt)
        self.assertNotIn("echo", receipt)
        self.assertEqual(len(api.calls), 1)

    def test_zero_cost_reverts_to_one(self):
        a, b, c = combat()
        r = a["frame"]["raw"]
        r["context"]["energy"] = 1
        card = r["hand"][0]
        card["cost"] = 0
        r["hand"][1]["can_play"] = False
        for f in (a, b):
            f["frame"]["raw"]["player"]["deck"] = [dict(card, cost=1, can_play=False)]
        self.check([a, b, c], "chain 1 3")
        b["frame"]["raw"]["hand"][1]["cost"] = 0
        self.check([a, b, c], "chain 1 3", 1)

    def check(self, frames, line, count=2):
        api = Recorded(*frames)
        result = run(api, line)
        self.assertEqual(len(api.calls), count, result)
        if count == 2:
            self.assertEqual(result, "completed")
            self.assertEqual(api.calls[-1], option("play_card", card_index=1)["command"])
        else:
            self.assertIn("1/2", result)

    def test_untargeted_skill_requires_specific_enemy_values(self):
        frames = untargeted()
        self.check(frames, "chain 1 3", 1)
        self.check(frames, "chain 1 3?t0=15")
        self.check(frames, "chain 1 3?t0=14", 1)
        self.check(frames, "chain 1 3?t0=15,s0=2", 1)

    def test_all_enemy_direct_preview_and_collateral(self):
        a, b, c = untargeted(True)
        for f in (a, b):
            es = f["frame"]["raw"]["enemies"]
            es.append(dict(copy.deepcopy(es[0]), hp=30, block=3))
        a["frame"]["raw"]["hand"][0]["preview_by_target"] = [
            dict(enemy_index=0, stats={"damage": 5}),
            dict(enemy_index=1, stats={"damage": 2}),
        ]
        b["frame"]["raw"]["enemies"][1].update(hp=29, block=0)
        self.check([a, b, c], "chain 1 3")
        b["frame"]["raw"]["enemies"][1].update(hp=27)
        self.check([a, b, c], "chain 1 3", 1)
        self.check([a, b, c], "chain 1 3?t1=27,s1=0")
        b["frame"]["raw"]["enemies"][1]["id"] = "different"
        self.check([a, b, c], "chain 1 3?t1=27,s1=0", 1)

    def test_discount_expires_in_new_pile_slot_only(self):
        a, b, c = combat()
        card = a["frame"]["raw"]["hand"][0]
        original = dict(card, cost=2)
        for f in (a, b):
            f["frame"]["raw"]["player"]["deck"] = [copy.deepcopy(original)]
        b["frame"]["raw"]["discard_pile"][0]["cost"] = 2
        self.check([a, b, c], "chain 1 3")
        self.check([a, b, c], "chain 1 3?out=1", 1)
        for f in (a, b):
            f["frame"]["raw"]["player"]["deck"].append(dict(original, cost=3))
        self.check([a, b, c], "chain 1 3", 1)
        self.check([a, b, c], "chain 1 3?out=2")
        b["frame"]["raw"]["discard_pile"][0]["id"] = "different"
        self.check([a, b, c], "chain 1 3?out=2", 1)

    def test_temporary_free_copy_exhausts_at_normal_price(self):
        a, b, c = combat()
        for f in (a, b):
            f["frame"]["raw"]["exhaust_pile"] = []
        a["frame"]["raw"]["hand"][0]["cost"] = 0
        r = b["frame"]["raw"]
        r["context"]["energy"] = 2
        r["hand"][0]["can_play"] = True
        r["exhaust_pile"].append(dict(r["discard_pile"].pop(), cost=2))
        self.check([a,b,c], "chain 1 3", 1)
        self.check([a,b,c], "chain 1 3?out=2")
        self.check([a,b,c], "chain 1 3?out=1", 1)
        r["exhaust_pile"][0]["id"] = "different"
        self.check([a,b,c], "chain 1 3?out=2", 1)

    def test_power_removal_requires_present_then_absent(self):
        a, b, c = combat()
        self.check([a, b, c], "chain 1 3?p.Weak=off", 1)
        a["frame"]["raw"]["player"]["powers"] = [dict(id="POWER.WEAK_POWER", amount=1)]
        self.check([a, b, c], "chain 1 3", 1)
        self.check([a, b, c], "chain 1 3?p.Weak=off")
        b["frame"]["raw"]["player"]["powers"] = [dict(id="POWER.WEAK_POWER", amount=0)]
        self.check([a, b, c], "chain 1 3?p.Weak=off", 1)

    def test_exact_projection_is_local_to_one_step(self):
        a, b, c = combat()
        a["frame"]["raw"].update(front="empty", clocks=[], spear=["1"])
        after = dict(front="line 2, HP 8/8", clocks=[{"turns": 2, "kind": "Block", "value": 4}], spear=["2"])
        b["frame"]["raw"].update(after)
        self.check([a, b, c], "chain 1 3", 1)
        self.check([a, b, c], 'chain 1 3 {"front":"line 2, HP 8/8"}', 1)
        line = "chain 1 3?e=1 " + json.dumps(after)
        self.check([a, b, c], line)
        self.check([a, b, c], line.replace("HP 8", "HP 7"), 1)
        for key, value in (("hand", []), ("draw_pile_count", 0), ("commands", ["x"])):
            changed = copy.deepcopy(b)
            changed["frame"]["raw"][key] = value
            self.check([a, changed, c], line, 1)
        b["frame"]["raw"]["enemies"][0]["intent_hidden"] = True
        self.check([a, b, c], line, 1)

    def test_rejected_before_first_submission(self):
        for suffix in [
            '{"player":{}}',
            '{"hand":[]}',
            '{"front":null}',
            '{"front":"x","front":"y"}',
            '{"clocks":[]}',
            '{"spear":1}',
            '{"front":"x"}end',
            '{"front":',
            "?out=-1",
            "?e=off",
            "?t0=0",
            "?s2=2",
        ]:
            api = Recorded(*combat())
            with self.assertRaises(ValueError):
                run(api, "chain 1 3" + (" " if suffix.startswith("{") else "") + suffix)
            self.assertFalse(api.calls)

    def test_end_blocked_with_extra_command(self):
        a, b, c = combat()
        c["frame"]["options"].append(option("commander_action", button=0))
        api = Recorded(a, b, c, a)
        self.assertIn("2/3", run(api, "chain 1 3 end?e=0,b=5"))
        self.assertEqual(len(api.calls), 2)

    def test_resource_inspection_is_read_only_and_filtered(self):
        a, b, c = combat()
        a["frame"]["raw"].update(front="a b", clocks=[], other="private")
        api = Recorded(a, b, c)
        console = quick.Console(api)
        with redirect_stdout(io.StringIO()) as output:
            console.handle("resources")
        self.assertEqual(json.loads(output.getvalue()), {"front": "a b", "clocks": []})
        self.assertFalse(api.calls)
