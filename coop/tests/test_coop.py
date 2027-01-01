import sys
import unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import coop
from team import consumption, cooperation, stop_reason


def fixture():
    ally = dict(slot=0, self=False, ready=False, alive=True, active=True, powers=[], hand=[
        dict(index=0, id="CARD.BASH", can_play=True, stats={"vulnerablepower": 2},
             type="Attack", target_type="AnyEnemy"),
        dict(index=1, id="CARD.TAG_TEAM", can_play=False, type="Attack", target_type="AnyEnemy")])
    raw = dict(self_slot=1, context=dict(act=1, floor=3, round=1), decision="combat_play",
               player={"powers": []}, team=[ally, dict(slot=1, self=True, powers=[])],
               enemies=[dict(combat_id=8, is_hittable=True, powers=[
                   dict(id="POWER.TAG_TEAM_POWER", source_slot=0, amount=1)]),
                   dict(combat_id=9, is_hittable=True, powers=[])],
               hand=[dict(type="Attack", target_type=t) for t in ("AnyEnemy","AllEnemies","RandomEnemy")])
    opt = dict(id="choice-2", command=dict(action="play_card", args={"card_index":0,"target_index":0}))
    return dict(observed_at=123,control=dict(session="S",revision=42,combat="C",ready=True),
                frame=dict(screen="COMBAT",reason="decision_available",raw=raw,options=[opt]))


class Fake:
    def __init__(self):
        self.obs = fixture()
        self.posts = []

    def observe(self, sequence=False):
        return self.obs

    def call(self, name, data):
        self.posts.append((name,data))
        if name == "sequence":
            return dict(status="submitted", submitted=data["plays"])
        return {"status":"pending"}


class Coop(unittest.TestCase):
    def setUp(self):
        self.api = Fake()
        self.obs = self.api.obs
        self.raw = self.obs["frame"]["raw"]
        self.opt = self.obs["frame"]["options"][0]

    def test_mend_shows_actual_seat_not_list_position(self):
        self.obs["frame"]["screen"] = "TARGET_SELECTION"
        self.raw.update(decision="choose_target", self_slot=3, targets=[
            dict(target_index=0, player_slot=4, id="CHARACTER.DEFECT", hp=2, max_hp=77)])
        self.opt["command"] = dict(action="choose_target", args=dict(target_index=0, player_slot=4))
        panel = coop.render(self.obs, lean=True, loop=True)
        self.assertIn("席4", panel)
        self.assertIn("2/77", panel)
        self.assertIn("\n2 choose_target target_index=0 player_slot=4", panel)

    def test_merchant_actions_share_native_sync(self):
        # All four entry points previously called the local-only handler directly.
        src = (Path(__file__).resolve().parents[1] / "src" / "Game" / "GameActionService.cs").read_text("utf-8")
        self.assertNotIn("OnTryPurchaseUnsynchronized", src)
        self.assertNotIn("TryPurchaseEntryWithIdUnsynchronized", src)
        self.assertIn("sync.PurchaseLocalEntry(entry)", src)
        for method in ("BuyCard", "BuyRelic", "BuyPotion", "RemoveCardAtShop"):
            handler = src.split("Task<ActionResponsePayload> Execute" + method + "Async(", 1)[1].split("\n    }", 1)[0]
            self.assertEqual(handler.count("PurchaseAtShop(inventory, entry)"), 1, method)

    def test_shop_requires_synced_bridge_before_arm(self):
        self.raw["decision"] = "shop"
        for op in ("buy_card", "buy_relic", "buy_potion", "remove_card"):
            self.opt["command"] = dict(action=op, args={})
            for flag in (None, False, "true"):
                self.api.posts.clear()
                self.raw.pop("merchant_sync", None)
                if flag is not None:
                    self.raw["merchant_sync"] = flag
                with self.assertRaisesRegex(ValueError, "联机同步"):
                    coop.act(self.api, coop.key(self.obs), self.opt["id"])
                self.assertEqual(self.api.posts, [])
            self.raw["merchant_sync"] = True
            coop.act(self.api, coop.key(self.obs), self.opt["id"])
            self.assertEqual([op for op, _ in self.api.posts], ["arm", "action"])

    def test_legacy_shop_exit_still_allowed(self):
        self.raw["decision"] = "shop"
        self.opt["command"] = dict(action="leave_room", args={})
        coop.act(self.api, coop.key(self.obs), self.opt["id"])
        self.assertEqual([op for op, _ in self.api.posts], ["arm", "action"])

    def test_tag(self):
        cmd = self.opt["command"]
        self.assertTrue(consumption(self.raw, cmd))
        cmd["args"]["target_index"] = 1
        self.assertFalse(consumption(self.raw, cmd))
        cmd["args"] = {"card_index":1}
        self.assertTrue(consumption(self.raw, cmd))
        self.raw["enemies"][0]["powers"][0]["source_slot"] = 1
        self.assertFalse(consumption(self.raw, cmd))
        self.raw["enemies"][1]["powers"] = [dict(id="POWER.TAG_TEAM_POWER", source_slot=2, amount=1)]
        self.assertEqual(consumption(self.raw, cmd), [dict(enemy=1, source=2, extra=1)])
        cmd["args"] = {"card_index":2}
        self.assertFalse(consumption(self.raw, cmd))

    def test_multiplier_does_not_spend(self):
        for name in ("FLANKING","KNOCKDOWN"):
            self.raw["enemies"][0]["powers"][0]["id"] = "POWER."+name+"_POWER"
            self.assertFalse(consumption(self.raw,self.opt["command"]))
            self.assertFalse(cooperation(self.raw)["enemy_marks"][0]["single_use"])

    def test_active(self):
        self.assertEqual([a["id"] for a in cooperation(self.raw)["ally_setup"]],["BASH"])
        for flag,value in (("ready",True),("alive",False),("active",False)):
            raw = deepcopy(self.raw)
            raw["team"][0][flag] = value
            self.assertFalse(cooperation(raw)["ally_attacks"])

    def test_setup_windows(self):
        self.raw["hand"].append(dict(id="CARD.FLANKING",can_play=True,index=3,type="Skill"))
        self.raw["enemies"][0]["powers"].append(dict(id="POWER.ARTIFACT_POWER",amount=1))
        cue = cooperation(self.raw)["windows"][0]
        self.assertEqual(cue["artifact"],1)
        self.assertEqual(cue["consider_waiting_for"][0]["slot"],0)
        self.assertEqual(cue["my_setup_before_ally_attacks"],[3])
        self.raw["enemies"][0]["powers"].append(dict(id="POWER.VULNERABLE_POWER",amount=2))
        self.assertFalse(cooperation(self.raw)["windows"][0]["consider_waiting_for"])

    def test_recheck(self):
        current = deepcopy(self.obs)
        enemy = current["frame"]["raw"]["enemies"][0]
        def check(mode="vulnerable"):
            return stop_reason(self.obs,current,mode,0,None)
        self.assertIsNone(check())
        self.assertEqual(check("setup"),"setup_present")
        enemy["powers"] = [dict(id="POWER.VULNERABLE_POWER",amount=2)]
        self.assertEqual(check(),"vulnerable_present")
        self.assertEqual(check("spent"),"tag_gone")
        enemy["combat_id"] = 9
        self.assertEqual(check(),"target_changed")
        current["control"]["combat"] = "C2"
        self.assertEqual(check(),"phase_changed")
        current["control"]["session"] = "S2"
        self.assertEqual(check(),"session_changed")

    def test_wait_only(self):
        self.assertEqual(coop.wait(self.api,self.obs,"vulnerable",0)[0],"timeout")
        self.raw["team"][0]["ready"] = True
        self.assertEqual(coop.wait(self.api,self.obs,"vulnerable",1)[0],"no_active_allies")
        self.assertEqual(coop.wait(self.api,self.obs,"ally",1,slot=0)[0],"ally_no_longer_active")
        self.assertEqual(self.api.posts,[])

    def test_no_stale(self):
        for stamp, option in (("S:41","choice-2"),("S:42","choice-4"),("S:42","choice-2")):
            with self.assertRaises(ValueError):
                coop.act(self.api, stamp, option)
        self.assertFalse(self.api.posts)
        coop.act(self.api,"S:42","choice-2",True)
        self.assertEqual([p for p,_ in self.api.posts],["arm","action"])
        self.assertTrue(self.api.posts[1][1]["spend_tag"])

    def test_native_prediction(self):
        self.raw["enemies"][0]["powers"] = []
        self.opt["spends_tag_team"] = True
        self.assertTrue(coop.view(self.obs)["options"][0]["spends_tag_team"])
        with self.assertRaises(ValueError):
            coop.act(self.api, "S:42","choice-2")

    def test_ambiguous_submission_not_retried(self):
        class Uncertain(Fake):
            def call(self,name,data):
                value = super().call(name,data)
                if name == "action":
                    raise TimeoutError
                return value
        api, logs = Uncertain(), []
        with self.assertRaises(TimeoutError):
            coop.act(api,"S:42","choice-2",True,logs.append)
        self.assertEqual(logs[0]["status"],"unconfirmed")
        self.assertEqual(len(api.posts),2)

    def test_lobby(self):
        self.opt["command"] = dict(action="select_character", args={"character":"IRONCLAD"})
        self.obs["frame"].update(screen="CHARACTER_SELECT",raw=dict(decision="coop_lobby",
            team=[dict(self=False,slot=0,ready=False),dict(self=True,slot=1,ready=False)]))
        self.assertEqual(coop.view(self.obs)["cooperation"]["ally_setup"],[])
        self.obs["control"]["sequence"] = None
        self.assertIn("choice-2 select_character character=IRONCLAD",coop.brief(self.api))

    def test_compact(self):
        self.obs["control"]["sequence"] = "012345abcdef"
        self.opt["spends_tag_team"] = True
        self.raw["hand"][0].update(name="打击",cost=1)
        self.raw["hand"][1].update(name="旋风斩",costs_x=True)
        self.raw["enemies"][0].update(intents=[dict(damage=12, hits=3)])
        self.raw["team"][0]["hand"][0].update(name="痛击")
        s = coop.brief(self.api)
        for item in ("012345abcdef","0打1","1旋风斩X!","12/3段","耗标 0:0","痛击"):
            self.assertIn(item,s)
        self.assertNotIn("choice-",s)
        self.raw["team"][0]["ready"] = True
        self.assertNotIn("痛击",coop.brief(self.api))

    def test_single_post_for_queue(self):
        logs = []
        self.obs["control"].update(ready=False,revision=100)
        actions = ["2:1","0","4:@0","e"]
        coop.play(self.api,"012345abcdef", actions,True,logs.append)
        self.assertEqual([k for k,_ in self.api.posts],["sequence"])
        self.assertEqual(self.api.posts[0][1]["plays"],actions)
        self.assertTrue(self.api.posts[0][1]["spend_tag"])
        self.assertEqual(logs[0]["submitted"],actions)
        coop.play(self.api,"6789abcdef01",["3:-1"])
        self.assertEqual(self.api.posts[-1][1]["plays"],["3:-1"])

    def test_invalid_sequence(self):
        for actions in ([], ["2:0","2:1"], ["e","0"], ["1:-2"], ["e","e"], ["3:@"]):
            with self.assertRaises(ValueError):
                coop.play(self.api,"012345abcdef",actions)
        self.assertFalse(self.api.posts)

    def test_uncertain_sequence(self):
        class Uncertain(Fake):
            def call(self,name,data):
                super().call(name,data)
                raise TimeoutError
        api, logs = Uncertain(), []
        with self.assertRaises(TimeoutError):
            coop.play(api,"012345abcdef",["3","e"],logger=logs.append)
        self.assertEqual(logs[0]["status"],"unconfirmed")
        self.assertEqual(len(api.posts),1)


if __name__ == "__main__":
    unittest.main()
