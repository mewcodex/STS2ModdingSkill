import contextlib
from copy import deepcopy
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_coop import Fake, fixture, coop
from checkpoint import entrance, Relay, owner
from guarded import run_plan


def option(idx, action, **args):
    return dict(id=f"choice-{idx}", command=dict(action=action, args=args))


def menu():
    obs = fixture()
    obs["control"].update(guarded_flow=True, sequence="123456abcdef")
    f = obs["frame"]
    f.update(reason="decision_available")
    raw = f["raw"]
    raw["enemies"][0]["powers"] = []
    raw["hand"] = [dict(index=i, name="打击", id="CARD.STRIKE", type="Attack",
                        target_type="AnyEnemy", cost=1) for i in range(2)]
    raw["context"]["energy"] = 2
    raw["player"]["block"] = 0
    f["options"] = [option(i,"play_card",card_index=i,target_index=0) for i in range(2)]
    f["options"].append(option(2,"end_turn"))
    return obs


def next_obs(original):
    after = deepcopy(original)
    after["control"].update(revision=45, retained=dict(request_id="one", slots=[-1, 0]))
    raw = after["frame"]["raw"]
    raw["hand"].pop(0)
    raw["hand"][0]["index"] = 0
    raw["context"]["energy"] = 1
    raw["player"]["block"] = 8
    after["frame"]["options"].pop(1)
    return after


def new_act():
    obs = fixture()
    obs["control"]["sequence"] = None
    obs["frame"].update(screen="MAP", reason="decision_available",
        options=[option(0, "select_map_node", col=3, row=0)],
        raw=dict(decision="map_select", context=dict(act=2, floor=0), self_slot=1,
                 team=[dict(slot=i, self=i == 1, character="IRONCLAD") for i in (0,1)],
                 map=dict(rows=[[dict(row=0,col=3,type="Ancient",children=[])]]),
                 map_votes=[dict(slot=i, row=None,col=None) for i in (0,1)]))
    return obs


class Flow(unittest.TestCase):
    def setUp(self):
        self.start = menu()
        self.after = next_obs(self.start)
        self.posts = []

    def submit(self, obs, key, spend):
        self.posts.append((key,spend))
        return dict(status="completed", request_id="one")

    def plan(self, words="0:0 1:0", **kw):
        return run_plan(self.start, words.split(), self.submit, lambda: self.after, **kw)[:2]

    def test_same_name_insert(self):
        self.after["frame"]["raw"]["hand"].insert(0,dict(index=0,id="CARD.OTHER"))
        self.after["control"]["retained"]["slots"] = [-1, 1]
        self.after["frame"]["options"] = [option(5,"play_card",card_index=1,target_index=0)]
        self.assertEqual(self.plan("0:0 1:0?b=8,e=1,n=2,v=0"), (2, "completed"))
        self.assertEqual(self.posts, [("choice-0", False), ("choice-5", False)])

    def test_stop_paths(self):
        for change, reason in [
            (lambda o:o["control"].pop("retained"), "unverified_hand_or_targets"),
            (lambda o:o["control"]["retained"].update(request_id="bad"), "unverified_hand_or_targets"),
            (lambda o:o["control"]["retained"].update(slots=[-1,3]), "unverified_hand_or_targets"),
            (lambda o:o["control"].update(session="new"), "recheck_screen"),
            (lambda o:o["frame"]["raw"]["context"].update(round=2), "recheck_screen"),
            (lambda o:o["frame"]["raw"].update(decision="card_select"), "recheck_screen"),
            (lambda o:o["frame"]["raw"]["team"][0].update(ready=True), "team_changed"),
            (lambda o:o["frame"]["raw"]["enemies"][0]["powers"].append(
                dict(id="POWER.TAG_TEAM_POWER",amount=1,source_slot=0)), "team_changed"),
            (lambda o:o["frame"]["raw"]["hand"][0].update(cost=2), "card_changed"),
            (lambda o:o["frame"]["raw"]["player"].update(hp=1), "threat_changed"),
            (lambda o:o["frame"]["options"].clear(), "not_legal"),
        ]:
            with self.subTest(reason=reason):
                self.setUp()
                change(self.after)
                self.assertEqual(self.plan(), (1, reason))
                self.assertEqual(len(self.posts),1)

    def test_guard_and_end(self):
        self.assertEqual(self.plan("0:0 1:0?b=9"), (1,"guard_b"))
        self.assertEqual(self.plan("0:0 e"), (1,"check_end"))
        self.after["frame"]["options"] = [option(2,"end_turn")]
        self.assertEqual(self.plan("0:0 e"), (2,"completed"))
        self.assertEqual(self.posts[-1], ("choice-2",False))

    def test_preflight(self):
        for words in ("0:0 0:0", "0:0 1:0?s=3", "0:0 e 1:0", "0:0 8", "0:0 1:2"):
            with self.assertRaises(ValueError):
                self.plan(words)
        self.start["control"].pop("guarded_flow")
        with self.assertRaises(ValueError):
            self.plan()
        self.assertFalse(self.posts)

    def test_tag(self):
        self.start["frame"]["options"][0]["spends_tag_team"] = True
        self.assertEqual(self.plan(), (0,"tag_team_reserved"))
        self.after["frame"]["options"][0]["spends_tag_team"] = True
        self.assertEqual(self.plan(spend=True), (1,"tag_team_reserved"))
        self.assertEqual(self.posts,[("choice-0",True)])

    def test_actual_loop_and_cached_queries(self):
        api, logs, output = Fake(), [], io.StringIO()
        api.obs = self.start
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys,"stdin",io.StringIO(
                "card h0 @0:0\nteam\nf 0:0 1:0\nquit\n")), contextlib.redirect_stdout(output):
            with patch.object(api, "observe", wraps=api.observe) as observe:
                coop.console(api, Relay(Path(tmp),9,140000),lean=True,logger=logs.append)
                self.assertEqual(observe.call_count,2)
        self.assertIn("pending 1/2",output.getvalue())
        self.assertIn("友0:0易伤",output.getvalue())
        self.assertEqual(len(logs),1)
        self.assertEqual([k for k,_ in api.posts],["arm","action"])

    def test_pick_large_menu_and_ally(self):
        api = Fake()
        api.obs = new_act()
        api.obs["frame"].update(raw=dict(decision="card_select", cards=[]),
            options=[option(45, "select_cards",indices="44")])
        coop.execute(api,api.obs,["pick","44"],None)
        self.assertEqual(api.posts[-1][1]["option_id"],"choice-45")
        self.start["frame"]["options"] = [option(7,"play_card",card_index=0,player_slot=0)]
        self.assertEqual(self.plan("0:@0"),(1,"completed"))

    def test_uncertain_second_card_is_never_retried(self):
        api, logs = Fake(), []
        with patch.object(api, "call", side_effect=[{},dict(status="completed",request_id="one"),
                                                   {},TimeoutError()]) as send:
            with patch.object(api, "observe", return_value=self.after):
                with self.assertRaisesRegex(RuntimeError, "1/2"):
                    coop.execute(api,self.start,["f","0:0","1:0"],logs.append)
            self.assertEqual(send.call_count,4)
            self.assertEqual([r["status"] for r in logs],["completed","unconfirmed"])

    def test_wait_does_not_submit(self):
        api = Fake()
        api.obs = self.start
        api.obs["frame"]["raw"]["team"][0]["ready"] = True
        reason, _ = coop.wait_menu(api, self.start, ["vulnerable","0","1"])
        self.assertEqual(reason,"no_active_allies")
        self.assertFalse(api.posts)


class Handoff(unittest.TestCase):
    def test_threshold_and_boundaries(self):
        r = Relay(Path("."),9,100)
        self.assertEqual(r.hint(menu()),"")
        r.used = 49
        self.assertEqual(r.hint(new_act()),"")
        r.used = 100
        self.assertEqual(r.hint(new_act()),"")
        obs = new_act()
        raw = obs["frame"]["raw"]
        raw["context"]["act"] = 3
        self.assertIn("换幕", r.hint(obs))
        self.assertEqual(r.hint(obs),"")
        for field, value in (("floor", 1), ("act", 1)):
            changed = deepcopy(obs)
            changed["frame"]["raw"]["context"][field] = value
            self.assertIsNone(entrance(changed))
        raw["map_votes"][1]["row"] = 0
        self.assertIsNone(entrance(obs))

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Relay(Path(tmp), 3, 100)
            obs = new_act()
            with self.assertRaises(ValueError):
                r.send(obs,menu(),"no",True,False)
            marker = r.send(obs,obs,"先铺易伤",True,False).split("=")[1]
            for change in [lambda o:o["control"].update(session="other"),
                           lambda o:o["frame"]["raw"].update(self_slot=0),
                           lambda o:o["frame"]["raw"]["team"][0].update(character="OTHER")]:
                wrong = deepcopy(obs)
                change(wrong)
                with self.assertRaises(ValueError):
                    r.receive(wrong,2,marker)
            with self.assertRaises(ValueError):
                r.receive(obs,2,"bad")
            obs["frame"]["raw"]["map_votes"][0].update(row=0,col=3)
            self.assertEqual(r.receive(obs,2,marker)["plan"],"先铺易伤")
            self.assertFalse(r.path.exists())

    def test_console_to_console(self):
        api = Fake()
        api.obs = new_act()
        with tempfile.TemporaryDirectory() as tmp:
            def run(text, **kw):
                out = io.StringIO()
                with patch.object(sys,"stdin",io.StringIO(text)), contextlib.redirect_stdout(out):
                    coop.console(api, Relay(Path(tmp),7,140000), **kw)
                return out.getvalue()
            ready = run("handoff 留药\nact 0\n",lean=True)
            self.assertIn("COOP_READY 2 after=",ready)
            marker = ready.strip().split("after=")[1]
            self.assertIn("留药",run("quit\n",stage=2,after=marker))
            self.assertFalse(api.posts)

    def test_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            with owner(Path(tmp),1):
                with self.assertRaises((OSError,RuntimeError)):
                    with owner(Path(tmp),1):
                        self.fail()
            with owner(Path(tmp),1):
                pass
