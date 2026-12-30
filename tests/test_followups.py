"""Regression coverage for explicit navigation, stable partial picks, read-only queries."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_chains import Recorded, option, run, screen
from test_quick import Fake, capture, quick, state, step, brief


class Partial(Recorded):
    def __init__(self, *frames, drift=False):
        super().__init__(*frames)
        self.checks = 0
        self.drift = drift

    def apply(self, obs, option):
        super().apply(obs, option)
        return "pending" if len(self.calls)==1 else "completed"

    def get(self, ready=True):
        obs = super().get(ready)
        if not ready:
            self.checks += 1
            if self.drift:
                obs["control"]["revision"] += 1
        return obs


def picker(names, selected):
    return screen("CARD_SELECTION","card_select",
        [option("select_cards", indices=str(i)) for i in range(len(names))],
        cards=[dict(id=name,index=i,name=name) for i,name in enumerate(names)],
        selected_count=selected, min_select=2, max_select=2, can_confirm=False,
        selection_context=dict(purpose="combat_choice",source_zone="hand"),
        player=dict(hp=37))


def optional_picker(names, chosen=(), zone="hand"):
    frame = picker(names, len(chosen))
    f = frame["frame"]
    f["options"].append(option("confirm_selection"))
    r = f["raw"]
    r.update(min_select=0, max_select=5, can_skip=not chosen, can_confirm=True)
    r["selection_context"].update(source_zone=zone, in_combat=True, provenance="gui_selector",
                                  min_select=0, max_select=5, can_skip=not chosen)
    if zone == "deck":
        r["selected_indices"] = list(chosen)
    return frame


def proceed():
    event = screen("EVENT","event_choice",[option("choose_option",option_index=0)])
    event["frame"]["raw"]["options"] = [dict(index=0, title="Proceed",text_key="PROCEED",description="",
                                is_locked=False,is_proceed=True,will_kill_player=False,
                                has_relic_preview=False)]
    return event


def nav():
    return screen("MAP","map_select",[option("select_map_node",row=4,col=1)],
                  choices=[dict(row=4,col=1,type="Monster")])


class TestFollowups(unittest.TestCase):
    def test_card_query_keeps_distinct_previews(self):
        obs=state()
        c=obs["frame"]["raw"]["hand"][0]
        c.update(description="造成{Damage}伤害", stats={"damage":6},
                 preview_stats={"damage":4.2}, keywords=[],
                 preview_by_target=[dict(enemy_index=i, stats=dict(damage=d))
                                    for i,d in enumerate([4,0,4])])
        view=step.public_view(obs)
        text=capture(brief.inspect,view,"card h0")
        for key in ("目标0,2", "目标1", "4.2", '"damage":0', '造成6伤害'):
            self.assertIn(key,text)
        self.assertNotIn("preview_by_target", text)
        detail=capture(brief.inspect,view,"detail h0")
        self.assertIn("造成{Damage}伤害",detail)
        self.assertIn('"damage":6',detail)
        self.assertIn(c["id"],detail)
        self.assertIn("preview_by_target",detail)
        obs["frame"]["raw"]["enemies"][0]["intent_hidden"]=True
        for cmd in ("card h0","detail h0"):
            self.assertNotIn("4.2", capture(brief.inspect, step.public_view(obs),cmd))

    def test_card_query_fallback(self):
        obs=state()
        card=obs["frame"]["raw"]["hand"][0]
        self.assertIn(card["id"], capture(brief.inspect,obs,"card h0"))
        card.update(description="Some description",preview_by_target=[dict(enemy_index=1,kind="special")])
        self.assertIn("special", capture(brief.inspect,obs,"card h0"))

    def test_two_picks_with_duplicate(self):
        api = Partial(picker("AABC",0),picker("ABC",1),nav())
        self.assertEqual(run(api,"chain c0 c1"),"completed")
        self.assertEqual(api.checks,1)
        self.assertEqual([c["args"]["indices"] for c in api.calls],["0","0"])

    def test_wrong_removal(self):
        for current in [picker("AAC",1),picker("ABC",0),picker("ACB",1),picker("AABC",1)]:
            api = Partial(picker("AABC",0),current,nav())
            self.assertIn("pending",run(api,"chain c0 c1"))
            self.assertEqual(len(api.calls),1)

    def test_changed_source_or_hp(self):
        for change in [dict(selection_context=dict(purpose="remove")),dict(player=dict(hp=23)),
                       dict(can_confirm=True),dict(selected_indices=[0]),dict(max_select=3)]:
            b=picker("ABC",1)
            b["frame"]["raw"].update(change)
            api=Partial(picker("AABC",0),b,nav())
            self.assertIn("pending",run(api,"chain c0 c1"))
            self.assertEqual(len(api.calls),1)

    def test_revision_drift(self):
        api=Partial(picker("AABC",0),picker("ABC",1),nav(),drift=True)
        self.assertIn("pending",run(api,"chain c0 c1"))
        self.assertEqual(len(api.calls),1)
        self.assertEqual(api.checks,1)

    def test_forced_hand_discard_checks_each_pending_click(self):
        frames = [picker("AABCD",0),picker("ABCD",1),picker("ACD",2)]
        for f in frames:
            r = f["frame"]["raw"]
            r.update(min_select=3, max_select=3, can_skip=False)
            r["selection_context"].update(purpose="discard", provenance="gui_selector",
                in_combat=True, min_select=3, max_select=3, can_skip=False)
        for offset, cmd in [(0,"chain c0 c2 c4"), (1,"chain c1 c3")]:
            api = Recorded(*frames[offset:],nav(),status="pending")
            self.assertIn("pending",run(api,cmd))
            self.assertEqual([c["args"]["indices"] for c in api.calls],["0","1","2"][offset:])
        api = Recorded(*frames,nav(),status="pending")
        self.assertIn("1/2",run(api,"chain c0 c2"))
        for change in [dict(selected_count=1), dict(player=dict(hp=36)), dict(can_confirm=True)]:
            api = Recorded(*frames,nav(),status="pending")
            api.frames[2]["frame"]["raw"].update(change)
            self.assertIn("2/3",run(api,"chain c0 c2 c4"))
            self.assertEqual(len(api.calls),2)

    def test_unverified_larger_or_optional_selection_stops(self):
        for changes in [dict(min_select=3,max_select=3), dict(min_select=1), dict(can_skip=True)]:
            a,b=picker("AABC",0),picker("ABC",1)
            for f in (a,b):
                f["frame"]["raw"].update(changes)
            api=Partial(a,b,nav())
            cmd="chain c0 c1 c2" if changes.get("max_select")==3 else "chain c0 c1"
            self.assertIn("pending",run(api,cmd))
            self.assertEqual(api.checks,0)
            self.assertEqual(len(api.calls),1)

    def test_confirm_after_exact_removal(self):
        api = Recorded(optional_picker("ABCD"), optional_picker("ACD",[1]),
                       optional_picker("AC",[1,3]), nav(), status="pending")
        self.assertIn("3/3",run(api,"chain c1 c3 confirm"))
        self.assertEqual([c["args"].get("indices") for c in api.calls],["1","2",None])
        self.assertEqual(api.calls[-1]["action"], "confirm_selection")

    def test_optional_hand_discard_requires_exact_remainder(self):
        for zone, drift, ok in [("hand", False, True), ("hand", True, False), ("deck", False, False)]:
            a = optional_picker("ABC", zone=zone)
            b = optional_picker("BC" if drift else "AC", [1], zone)
            for obs in (a, b):
                raw = obs["frame"]["raw"]
                raw["max_select"] = 2
                raw["selection_context"].update(purpose="discard", max_select=2)
            api = Recorded(a, b, nav(), status="pending")
            run(api, "chain c1 confirm")
            self.assertEqual(len(api.calls), 2 if ok else 1)
            if ok:
                self.assertEqual(api.calls[-1]["action"], "confirm_selection")

    def test_discard_marks_keep_the_original_deck_slots(self):
        for status in ("completed", "pending"):
            frames = [optional_picker("AABCD", indices, "deck") for indices in ([], [0], [0,3])]
            for f in frames:
                f["frame"]["raw"]["selection_context"]["purpose"] = "discard"
            api = Recorded(*frames, nav(), status=status)
            run(api, "chain c0 c3 confirm")
            self.assertEqual([c["args"].get("indices") for c in api.calls], ["0","3",None])
            frames[2]["frame"]["raw"]["selected_indices"] = [1,3]
            api = Recorded(*frames, nav(), status=status)
            run(api, "chain c0 c3 confirm")
            self.assertEqual(len(api.calls),2)

    def test_enchant_deck_full_selection_stops_at_shop(self):
        for cmd in ("chain c2 c1 c3", "chain c2 c1 c3 confirm"):
            frames = [optional_picker("ABCDE", indices, "deck") for indices in ([], [2], [1,2])]
            for f in frames:
                r = f["frame"]["raw"]
                r["max_select"] = 3
                r["selection_context"].update(purpose="enchant", in_combat=False, max_select=3)
            api = Recorded(*frames, screen("SHOP","shop",[]))
            run(api,cmd)
            self.assertEqual([c["args"]["indices"] for c in api.calls], ["2","1","3"])
            frames[1]["frame"]["raw"]["player"]["hp"] -= 1
            api = Recorded(*frames, nav())
            run(api,cmd)
            self.assertEqual(len(api.calls),1)

    def test_confirm_after_exact_marks(self):
        for status in ("completed", "pending"):
            for zone in ("deck", "discard"):
                a = optional_picker("ABCD", zone="deck")
                b = optional_picker("ABCD", [2], "deck")
                for obs in (a, b):
                    obs["frame"]["raw"]["selection_context"]["source_zone"] = zone
                api = Recorded(a, b, nav(), status=status)
                run(api,"chain c2 confirm")
                self.assertEqual(api.calls[-1]["action"], "confirm_selection")
                self.assertEqual(len(api.calls), 2)
                b["frame"]["raw"]["selected_indices"] = [1]
                api = Recorded(a, b, nav(), status=status)
                run(api,"chain c2 confirm")
                self.assertEqual(len(api.calls), 1)

    def test_picker_drift_cannot_confirm(self):
        for update in (dict(can_confirm=False), dict(selected_count=0), dict(max_select=4),
                       dict(player={"hp":36}), dict(selected_indices=[1]), dict(can_skip=True)):
            b = optional_picker("AC",[1])
            b["frame"]["raw"].update(update)
            api = Partial(optional_picker("ABC"),b,nav())
            self.assertIn("pending", run(api, "chain c1 confirm"))
            self.assertEqual(len(api.calls),1)
        api = Partial(optional_picker("ABC"),optional_picker("AC",[1]),nav(),drift=True)
        self.assertIn("pending", run(api,"chain c1 confirm"))
        self.assertEqual(len(api.calls),1)

    def test_full_optional_hand_never_adds_confirm(self):
        frames = [optional_picker("ABCD"), optional_picker("ACD",[1]),
                  optional_picker("AC",[1,3])]
        for obs in frames:
            r = obs["frame"]["raw"]
            r["max_select"] = r["selection_context"]["max_select"] = 3
        api = Recorded(*frames, nav(), status="pending")
        self.assertIn("3/3",run(api,"chain c1 c3 c0"))
        self.assertEqual([c["args"]["indices"] for c in api.calls],["1","2","0"])
        api = Partial(*frames,nav())
        self.assertIn("pending",run(api,"chain c1 c3"))
        self.assertEqual(len(api.calls),1)

    def test_picker_needs_explicit_plan(self):
        for zone in ("hand","deck","discard"):
            api = Partial(optional_picker("ABC", zone=zone),
                          optional_picker("ABC" if zone=="deck" else "AC",[1],zone),nav())
            run(api,"chain c1 c2" if zone != "discard" else "chain c1 confirm")
            self.assertEqual(len(api.calls),1)

    def test_optional_hand_all_remaining_then_explicit_confirm(self):
        a,b,c = optional_picker("AB"), optional_picker("B",[0]), optional_picker("",[0,1])
        api = Recorded(a,b,c,status="pending")
        run(api,"chain c0 c1")
        self.assertEqual([cmd["action"] for cmd in api.calls],["select_cards"]*2)
        api = Recorded(b,c,nav(),status="pending")
        run(api,"chain c0 confirm")
        self.assertEqual([cmd["action"] for cmd in api.calls],["select_cards","confirm_selection"])
        c["frame"]["raw"]["player"]["hp"] -= 1
        api = Recorded(b,c,nav(),status="pending")
        run(api,"chain c0 confirm")
        self.assertEqual(len(api.calls),1)

    def test_full_optional_grid_requires_exact_marks_and_zones(self):
        for zone in ("deck", "rows", "discard"):
            a, b = optional_picker("ABCD",zone="deck"), optional_picker("ABCD",[1],"deck")
            for obs in (a,b):
                r = obs["frame"]["raw"]
                r["max_select"] = r["selection_context"]["max_select"] = 2
                r["selection_context"]["source_zone"] = zone
                if zone == "rows":
                    for i,c in enumerate(r["cards"]):
                        c["source_zone"] = "Hand" if i < 2 else "Draw"
            api = Recorded(a,b,nav())
            run(api,"chain c1 c3")
            self.assertEqual([x["args"]["indices"] for x in api.calls],["1","3"])
            for issue in ("mark","zone","card"):
                invalid = copy.deepcopy(b)
                r = invalid["frame"]["raw"]
                if issue == "mark":
                    r["selected_indices"] = [2]
                elif issue == "zone":
                    r["cards"][3]["source_zone"] = "Hand"
                else:
                    r["cards"][3]["id"] = "OTHER"
                api = Recorded(a,invalid,nav())
                run(api,"chain c1 c3")
                self.assertEqual(len(api.calls),1)

    def test_leave_shop_and_proceed(self):
        a=screen("SHOP","shop",[option("buy_card",card_index=1),option("leave_room")])
        b=screen("SHOP","navigation",[option("ui_proceed")])
        cmd="chain leave next map:4:1:Monster"
        api=Recorded(a,b,nav(),nav())
        self.assertEqual(run(api,cmd),"completed")
        self.assertEqual([c["action"] for c in api.calls],["leave_room","ui_proceed","select_map_node"])
        for other in ([], [option("throw_at_merchant",potion_index=0)], [option("unexpected")]):
            room = screen("SHOP","navigation",[option("ui_proceed"), *other, option("ui_open_shop")])
            api = Recorded(a,room,nav(),nav())
            run(api,cmd)
            self.assertEqual(len(api.calls),1 if other else 3)
            if not other:
                self.assertEqual(api.calls[1]["action"],"ui_proceed")
        for wrong in ("chain 1 map:4:1", "chain 0 map:4:1", "chain leave map:4:1", "chain leave card"):
            api=Recorded(a,b,nav())
            with self.assertRaises(ValueError):
                run(api,wrong)
            self.assertFalse(api.calls)
        for bad in (a,nav(),screen("SHOP","shop",[option("buy_card",card_index=1)])):
            api=Recorded(a,bad,nav())
            self.assertIn("1/3",run(api,cmd))
            self.assertEqual(len(api.calls),1)
        api=Recorded(a,b,nav(),nav())
        self.assertIn("2/3",run(api,cmd+"*"))
        self.assertEqual(len(api.calls),2)
        api=Partial(a,b,nav())
        self.assertIn("1/3",run(api,cmd))
        self.assertEqual(len(api.calls),1)

    def test_proceed_index_does_not_accept_choices(self):
        cmd="chain 0 map:4:1:Monster"
        api=Recorded(proceed(),nav(),nav())
        self.assertEqual(run(api,cmd),"completed")
        for change in (dict(is_proceed=False),dict(cost=1),dict(will_kill_player=True)):
            a=proceed()
            a["frame"]["raw"]["options"][0].update(change)
            api=Recorded(a,nav(),nav())
            with self.assertRaises(ValueError):
                run(api,cmd)
            self.assertFalse(api.calls)

    def test_proceed_only_when_explicit(self):
        api=Recorded(proceed(),nav(),nav())
        self.assertEqual(run(api,"chain next map:4:1:Monster"),"completed")
        self.assertEqual(len(api.calls),2)
        for change in [dict(is_proceed=False),dict(cost=1),dict(will_kill_player=True),
                       dict(text_key="OPTION"),dict(is_locked=True),dict(description="take damage"),
                       dict(has_relic_preview=True),dict(index=1)]:
            first=proceed()
            first["frame"]["raw"]["options"][0].update(change)
            api=Recorded(first,nav(),nav())
            with self.assertRaises(ValueError):
                run(api,"chain next map:4:1:Monster")
            self.assertFalse(api.calls)

    def test_inspect_failure_does_not_issue_or_renew_stamp(self):
        api=Fake()
        c=quick.Console(api)
        with self.assertRaises(ValueError):
            c.handle("card h77")
        self.assertIsNone(c.stamp)
        capture(c.handle,"brief")
        stamp=c.stamp
        text=capture(c.handle,"look card h77 | card h0")
        self.assertIn("查询失败",text)
        self.assertIn("防御",text)
        self.assertEqual(stamp,c.stamp)
        self.assertFalse(api.calls)
        api.current["control"]["revision"]+=1
        self.assertIn("未提交",capture(c.handle,"1"))
        self.assertFalse(api.calls)
