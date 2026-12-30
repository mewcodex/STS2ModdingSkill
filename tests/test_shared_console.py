"""Single-player features shared by ordinary and lean consoles. No engine."""
import copy
import unittest

from test_chains import Recorded, combat, option, run
from test_quick import quick, capture


class ExplicitEnd(unittest.TestCase):
    def test_only_deliberate_end_can_leave_known_plays(self):
        for op, n in (("chain 1 end", 1), ("chain 1 end!?e=1", 2),
                      ("batch 1 end!", 2), ("batch 1 end!?e=2", 1)):
            api = Recorded(*combat())
            run(api, op)
            self.assertEqual(len(api.calls), n, op)
            if n == 2:
                self.assertEqual(api.calls[-1]["action"], "end_turn")
        api = Recorded(*combat())
        for cmd in ("chain end! 1", "chain 1 end! 3", "chain 1 end!!", "chain 1 end!~0/无"):
            with self.assertRaises(ValueError):
                run(api, cmd)
        self.assertFalse(api.calls)

    def test_no_new_option_or_uncertain_end(self):
        for reason in ("target", "potion", "menu", "attack", "hazard", "hidden", "pending", "panel"):
            frames = combat()
            post = frames[1]["frame"]
            if reason in ("target", "potion", "menu"):
                post["options"].append({"target": option("play_card", card_index=1, target_index=0),
                                        "potion": option("use_potion", potion_index=1),
                                        "menu": option("special")}[reason])
            for frame in frames[:2]:
                raw = frame["frame"]["raw"]
                if reason == "attack":
                    raw["player"]["hp"] = 18
                elif reason == "hazard":
                    raw["hand"][-1]["affliction"] = "AFFLICTION.BOUND"
                elif reason == "panel":
                    raw["combat_panels"] = [{"id": "X"}]
            if reason == "hidden":
                post["raw"]["enemies"][0]["intent_hidden"] = True
            api = Recorded(*frames, status="pending" if reason == "pending" else "completed")
            run(api, "chain 1 end!")
            self.assertEqual(len(api.calls), 1, reason)

    def test_decrement_and_exact_panel(self):
        a,b,c = combat()
        for idx,f in enumerate((a,b)):
            raw = f["frame"]["raw"]
            raw["fool"] = dict(available_arrows=1, arrow_slots=2, melodies=["Cho"]*idx, melody_count=idx)
            raw["enemies"][0]["powers"] = [
                dict(id="POWER.CARD_TIMER_POWER", amount=5, visible_amount=3-idx)]
        for tail,n in [("~1/啾",2), ("~1/哇",1), ("~0/啾",1), ("",1)]:
            api = Recorded(a,b,c)
            run(api, "chain dec=t0.*Timer 1 3"+tail)
            self.assertEqual(len(api.calls),n)
        for command in ("chain dec=t0.*Timer 1 3?t0.CardTimer=2", "chain 1 3~3/啾",
                        "chain dec=t0.Missing 1 3", "chain 1 3~1/错"):
            api = Recorded(a,b,c)
            with self.assertRaises(ValueError):
                run(api,command)
            self.assertEqual(api.calls, [])
        a["frame"]["raw"]["enemies"][0]["powers"][0]["visible_amount"]=1
        api=Recorded(a,b,c)
        with self.assertRaises(ValueError):
            run(api, "chain dec=t0.*Timer 1 3")
        self.assertFalse(api.calls)


class Display(unittest.TestCase):
    def test_same_turn_reuse_and_exit(self):
        for lean in (False,True):
            a,b,c = combat()
            for f in (a,b,c):
                r = f["frame"]["raw"]
                r["enemies"][0]["id"] = "ENEMY.TEST"
                r["player"]["powers"] = [dict(id="POWER.FOCUS_POWER",name="FOCUS_POWER",amount=1)]
                r["fool"] = dict(available_arrows=1,arrow_slots=1,melodies=[],melody_count=0)
            c["frame"]["raw"]["context"]["round"] = 2
            api = Recorded(a,b,c)
            con=quick.Console(api,lean=lean)
            self.assertIn("旋律",capture(con.handle,"brief"))
            current=capture(con.handle,"1")
            self.assertEqual("旋律" in current,not lean)
            self.assertIn("18/3段",current)
            self.assertIn("旋律",capture(con.handle,"end"))
            self.assertIn("FOCUS",capture(con.handle,"brief"))

    def test_follow_is_read_only_and_stamp_bound(self):
        api=Recorded(*combat())
        con=quick.Console(api)
        capture(con.handle,"brief")
        for token in ("1 >> 3","1 >> end","1 >> mark sl","1 >> piles | chain 2 3"):
            with self.assertRaises(ValueError):
                con.handle(token)
        self.assertFalse(api.calls)
        self.assertIn("discard_pile",capture(con.handle,"1 >> piles | relics"))
        self.assertEqual(len(api.calls),1)
        def changed(q):
            obs=copy.deepcopy(api.get())
            obs["control"]["revision"]+=1
            return obs
        api.get_for_read=changed
        self.assertIn("勿重发",capture(con.handle,"0 >> power"))
        self.assertIsNone(con.stamp)
        self.assertEqual(len(api.calls),2)

    def test_no_follow_on_interrupted_chain(self):
        api=Recorded(*combat(),status="pending")
        con=quick.Console(api)
        capture(con.handle,"brief")
        self.assertNotIn("discard_pile",capture(con.handle,"chain 1 3 >> piles"))
        self.assertEqual(len(api.calls),1)
