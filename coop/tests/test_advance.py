"""Bounded local-seat follow-ups on reconstructed public menus. No Steam calls."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_loop import coop, new_act, option, Relay, menu
import advance
import brief


def entry():
    x = new_act()
    x["control"].update(armed=False, busy=False, revision=2)
    r = x["frame"]["raw"]
    r.update(network_role="Client", player={"hp": 35}, choices=[dict(row=0, col=3, type="Ancient")])
    for p in r["team"]:
        p.update(hp=3, max_hp=75)
    return x


def end():
    x = entry()
    x["control"]["revision"] = 1
    r = x["frame"]["raw"]
    for k in ("choices", "map", "map_votes"):
        del r[k]
    r.update(decision="event_choice", event_finished=True,
             context=dict(act=1, floor=15, room_type="Event"),
             options=[dict(index=0, text_key="PROCEED", description="", is_proceed=True,
                           is_locked=False, will_kill_player=False, has_relic_preview=False)])
    x["frame"].update(screen="EVENT", options=[option(0, "choose_option", option_index=0)])
    return x


def rest():
    x = end()
    f, r = x["frame"], x["frame"]["raw"]
    r["context"]["room_type"] = "RestSite"
    del r["event_finished"], r["options"]
    r.update(target_kind="mend", decision="choose_target")
    r["team"].append(dict(slot=2, character="SILENT", self=False, hp=2, max_hp=70))
    r["targets"] = [dict(target_index=i, player_slot=s, hp=a["hp"], max_hp=a["max_hp"],
                         id=a["character"], heal_preview=22-i)
                    for i,s in enumerate((0,2)) for a in [r["team"][s]]]
    f.update(screen="TARGET_SELECTION", options=[option(0, "choose_target", target_index=0, player_slot=0),
             option(1, "choose_target", target_index=1, player_slot=2), option(2, "cancel_target")])
    return x


class Script:
    def __init__(self, *frames, status="completed"):
        self.frames = frames
        self.sent = []
        self.status = status

    def observe(self, **kwargs):
        return self.frames[min(len(self.sent), len(self.frames)-1)]

    def call(self, op, arg):
        assert arg["revision"] == self.observe()["control"]["revision"]
        if op == "arm":
            assert arg["steps"] == 1
            return {}
        assert op == "action"
        self.sent.append(arg["option_id"])
        return dict(status=self.status, executed=True)


def run(api, text, *, budget=20000):
    with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "stdin", io.StringIO(text)):
        buf, logs = io.StringIO(), []
        with contextlib.redirect_stdout(buf):
            coop.console(api, Relay(Path(tmp), 9, budget), logger=logs.append)
        return buf.getvalue(), logs


class LocalTravel(unittest.TestCase):
    def test_receipts_and_no_replay(self):
        for status in ("completed", "pending"):
            api = Script(end(), entry(), status=status)
            text, logs = run(api, "go\n")
            self.assertEqual([l["screen"] for l in logs], ["EVENT", "MAP"], text)
            self.assertTrue(all(l["automatic"] for l in logs))
            self.assertIn("地图0,3", text)
            self.assertEqual(len(api.sent), 2)
        for change in [dict(revision=1), dict(session="new")]:
            after = entry()
            after["control"].update(change)
            self.assertEqual(len(run(Script(end(), after), "go\n")[1]), 1)
        changed = entry()
        changed["frame"]["raw"]["team"][0]["character"] = "DEFECT"
        self.assertEqual(len(run(Script(end(), changed), "go\n")[1]), 1)

    def test_only_after_action_or_explicit_go(self):
        self.assertFalse(run(Script(entry()), "brief\nmap\nauto on\n.\n")[1])
        self.assertEqual(len(run(Script(end(), entry()), "auto off\nact 0\n")[1]), 1)
        text, logs = run(Script(end(), entry()), "act 0\n")
        self.assertEqual([x.get("automatic", False) for x in logs], [False, True], text)
        text, logs = run(Script(end(), entry()), "act 0\n", budget=1)
        self.assertEqual(len(logs), 1, text)
        self.assertIn("换幕前", text)

    def test_map_vote_guard(self):
        self.assertTrue(advance.forced(entry()))
        for field, value in (("ready", False), ("busy", True), ("armed", True), ("sequence", "abc")):
            obs = entry()
            obs["control"][field] = value
            self.assertIsNone(advance.forced(obs))
        for mutation in (
                lambda r: r["map_votes"][1].update(row=0, col=3),
                lambda r: r.pop("map_votes"),
                lambda r: r.update(choices=[]),
                lambda r: r["choices"].append(dict(col=2,row=0)),
                lambda r: r["choices"][0].update(row=True),
                lambda r: r["choices"][0].update(col=2),
                lambda r: r.update(self_slot=0),
                lambda r: r.update(targets=[1]),
                lambda r: r.update(blocked_potion=True),
                lambda r: r.update(rewards=[{}])):
            x = entry()
            mutation(x["frame"]["raw"])
            self.assertIsNone(advance.forced(x))

    def test_event_synthetic_only(self):
        a = end()
        r = a["frame"]["raw"]
        r["event_votes"] = [dict(slot=p["slot"], option_index=None) for p in r["team"]]
        self.assertTrue(advance.forced(a))
        r["event_votes"][0]["option_index"] = 0
        self.assertIsNone(advance.forced(a))
        for k, v in dict(will_kill_player=True,is_proceed=False,is_locked=True,text_key="START",
                         has_relic_preview=True,description="pay",gold=5).items():
            x = end()
            x["frame"]["raw"]["options"][0][k] = v
            self.assertIsNone(advance.forced(x))
        for k,v in (("event_finished",False), ("options",[]), ("rewards",[1])):
            x = end()
            x["frame"]["raw"][k] = v
            self.assertIsNone(advance.forced(x))

    def test_explicit_merchant_and_player(self):
        for kind, hint in (("real", "100金"), ("fake", "立即开战")):
            x = end()
            o = option(0, "throw_at_merchant", potion_index=2, merchant=kind)
            x["frame"]["options"] = [o]
            self.assertIn(hint, brief.label(o))
            self.assertIsNone(advance.forced(x))
            self.assertFalse(advance.allows_follow(x, ["act","0"], "completed", entry()))
        api = Script(rest())
        text, logs = run(api, "mend 1\nmend 9\nmend 2\n")
        self.assertIn("预计回21", text)
        self.assertEqual(api.sent, ["choice-1"], text)
        self.assertEqual(logs[0]["action"]["args"], dict(player_slot=2,target_index=1))
        self.assertIsNone(advance.forced(rest()))
        for change in (lambda r:r.update(target_kind="other"),
                       lambda r:r["targets"][1].update(hp=1),
                       lambda r:r["targets"].append(r["targets"][1]),
                       lambda r:r["context"].update(room_type="Monster")):
            x = rest()
            change(x["frame"]["raw"])
            with self.assertRaises(ValueError):
                advance.mend(x, "2")

    def test_turn_windows_and_compact_public_state(self):
        x = menu()
        r = x["frame"]["raw"]
        r["hand"].append(dict(index=2, id="CARD.UNDERWORLD", name="幽冥之界", can_play=True))
        r["player"]["potions"] = [dict(index=0,id="POTION.FOUL_POTION",can_use=True)]
        r["pets"] = [dict(id="MONSTER.OSTY", hp=4, max_hp=9, block=6, powers=[])]
        r["orbs"] = [dict(orb_id="PLASMA_ORB", slot_index=0, name="等离子",
                          passive_value=1, evoke_value=2, is_front=True)]
        text = brief.render(x, lean=True, loop=True)
        for word in ("幽冥之界可先铺", "自己和队友", "4/9 b6", "前等离子 1/2"):
            self.assertIn(word, text)
        r["team"][0]["ready"] = True
        r["pets"][0]["custom_value"] = 32
        text = brief.render(x, lean=True, loop=True)
        self.assertNotIn("幽冥之界可先铺", text)
        self.assertIn("custom_value", text)
        r["team"][0]["ready"] = False
        r["team"][0]["hand"] = [r["hand"].pop()]
        r["hand"][0]["can_play"] = True
        self.assertIn("@0:2", " ".join(brief.windows(r)))

    def test_waiting_for_a_shared_decision_or_changed_seat_stops(self):
        a,b = end(),entry()
        a["frame"]["raw"]["event_finished"] = False
        self.assertFalse(advance.allows_follow(a, ["act","0"], "pending", b))
        a["frame"]["raw"]["event_finished"] = True
        self.assertTrue(advance.allows_follow(a, ["act","0"], "pending", b))
        self.assertFalse(advance.allows_follow(a, ["rejoin"], "completed", b))
        b["frame"]["raw"]["self_slot"] = 0
        self.assertFalse(advance.allows_follow(a, ["act","0"], "completed", b))
