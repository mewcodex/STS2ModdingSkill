"""Public-state continuations in ordinary and lean. No bridge, saves or sessions."""
from copy import deepcopy
import unittest

from test_flow import Script, fight, picker, raw
from test_chains import menus, option, run, screen
from test_quick import capture, quick, step


def drawn():
    a, b, last = fight()
    new = dict(id="CARD.NEW", name="新牌+", upgraded=True, type="Attack", stats=dict(damage=8),
               index=2, target_type="AnyEnemy", cost=1, can_play=True, description="造成{Damage}伤害")
    raw(b)["hand"].append(new)
    menus(b, option("play_card", card_index=2, target_index=0), option("end_turn"))
    return a, b, last


def selected(source="deck"):
    a, p, _, last = picker()
    _, b, _ = drawn()
    r = raw(p)
    r["selection_context"].update(source_zone=source)
    r["cards"] = [dict(deepcopy(raw(b)["hand"][-1]), index=0, can_play=False)]
    menus(p, option("select_cards", indices="0"))
    return a, p, b, last


def play(api, lean, *commands):
    con = quick.Console(api, lean=lean)
    out = capture(con.interact, "brief")
    for cmd in commands:
        out += capture(con.interact, cmd)
    return con, out


class Continuations(unittest.TestCase):
    def test_local_rejection_only_shortens_an_unchanged_ready_screen(self):
        for lean in (False, True):
            api = Script(*fight())
            con, _ = play(api, lean)
            text = capture(con.interact, "f 1 1")
            self.assertIn("未提交", text)
            self.assertIn("画面未变", text)
            self.assertNotIn("挥砍", text)
            self.assertEqual(api.calls, [])
            capture(con.interact, "f 1 3")
            self.assertEqual(len(api.calls), 2)

        class Changed(Script):
            reads = 0
            def get(self, ready=True):
                self.reads += 1
                if self.reads == 3:
                    raw(self.frames[0])["player"]["hp"] = 34
                return super().get(ready)
        api = Changed(*fight())
        con, _ = play(api, True)
        text = capture(con.interact, "f 1 1")
        self.assertIn("挥砍", text)
        self.assertNotIn("画面未变", text)
        self.assertEqual(api.calls, [])

        class Unclear(Script):
            def apply(self, obs, option):
                self.calls.append(option["command"])
                raise ValueError("回执不明")
            def get(self, ready=True):
                return deepcopy(self.frames[0])
        api = Unclear(*fight())
        con, _ = play(api, True)
        text = capture(con.interact, "f 1 3")
        self.assertIn("勿重发", text)
        self.assertIn("挥砍", text)
        self.assertNotIn("画面未变", text)
        self.assertEqual(len(api.calls), 1)

    def test_equipment_and_help_are_strictly_read_only(self):
        a, b, _ = fight()
        raw(a)["player"].update(relics=[dict(id="RELIC.A", name="遗物甲")],
                                potions=[dict(id="POTION.B", name="药乙", index=2)])
        api = Script(a,b)
        seen = []
        api.get_for_read = lambda query: seen.append(query) or api.get()
        con,_ = play(api,False)
        text = capture(con.interact,"look relic r0 | potion 2 | help pick")
        for s in ("遗物甲", "药乙", "stay"):
            self.assertIn(s, text)
        self.assertEqual(seen, ["look card r0 | card p2 | help pick"])
        for cmd in ("potion p2", "relic 0", "relic p2", "potion 2 end", "e", "e!", "end!"):
            capture(con.interact, cmd)
        self.assertEqual(api.calls, [])

    def test_partial_combat_reminds_without_taking_an_action(self):
        for lean in (False, True):
            a, b, last = fight()
            raw(b)["enemies"][0]["instance_id"] = "replacement"
            api = Script(a, b, last)
            _, out = play(api, lean, "f 1 3")
            self.assertIn("仍可出牌", out)
            self.assertEqual(len(api.calls), 1)
            menus(b, option("end_turn"))
            _, out = play(Script(a, b, last), lean, "f 1 3")
            self.assertNotIn("仍可出牌", out)
            _, out = play(Script(*fight()), lean, "f 1 3")
            self.assertNotIn("仍可出牌", out)

    def test_named_slots_validate_whole_first_screen_before_playing(self):
        for lean in (False, True):
            for name in ("防御", "CARD.DEFEND_SILENT"):
                api = Script(*fight())
                _, out = play(api, lean, "f 1 play:2:-:" + name)
                self.assertEqual(len(api.calls), 2, out)
                self.assertEqual(api.calls[-1]["args"], dict(card_index=1))
            for token in ("play:2:-:蜃景", "play:2:0:防御", "play:3:-:防御"):
                api = Script(*fight())
                _, out = play(api, lean, "f 1 " + token)
                self.assertEqual(api.calls, [], out)

    def test_picked_and_fresh_menu(self):
        for lean in (False, True):
            for source in ("deck", "discard"):
                api = Script(*selected(source), pending=(1,))
                con, out = play(api, lean, "1", "card c0", "f c0 picked@0?cost=1")
                self.assertEqual(len(api.calls), 3, out)
                self.assertEqual(api.calls[-1]["args"], dict(card_index=2, target_index=0))
                self.assertEqual(con.stamp, step.key(api.get()))
            a, p, b, last = selected()
            for card in (raw(p)["cards"][0], raw(b)["hand"][-1]):
                card["target_type"] = "Self"
            menus(b, option("play_card", card_index=2))
            api = Script(a, p, b, last)
            play(api, lean, "1", "f card:0:新牌+ picked")
            self.assertEqual(api.calls[-1]["args"], dict(card_index=2))

    def test_picker_after_two_plays_binds_last_observation(self):
        for lean in (False, True):
            a, middle, _ = fight()
            _, p, b, last = selected()
            raw(b)["hand"].pop(1)
            raw(b)["hand"][1]["index"] = 1
            menus(b, option("play_card", card_index=1, target_index=0), option("end_turn"))
            api = Script(a, middle, p, b, last)
            _, out = play(api, lean, "f 1 3", "f c0 picked@0")
            self.assertEqual(len(api.calls), 4, out)
            self.assertEqual(api.calls[-1]["args"], dict(card_index=1, target_index=0))

    def test_no_guess_or_ambiguous_selection(self):
        for case in ("other_id", "duplicate", "stats", "cost", "intent", "target", "session", "round",
                     "gone", "unknown", "already", "pending", "hand_changed", "replaced"):
            a, p, b, last = selected()
            r = raw(b)
            card = r["hand"][-1]
            if case == "other_id":
                card["id"] = "CARD.ANOTHER"
            elif case == "duplicate":
                r["hand"].append(dict(card, index=3))
            elif case == "stats":
                card["stats"]["damage"] += 1
            elif case == "cost":
                card["cost"] = 0
            elif case == "intent":
                r["enemies"][0]["intent_hidden"] = True
            elif case == "target":
                r["enemies"][0]["id"] = "replacement"
            elif case == "session":
                b["control"]["session"] = "other"
            elif case == "round":
                r["context"]["round"] += 1
            elif case == "gone":
                menus(b, option("end_turn"))
            elif case == "unknown":
                raw(p)["selection_context"]["source_zone"] = "unknown"
            elif case == "already":
                raw(a)["hand"][1]["id"] = card["id"]
            elif case == "replaced":
                r["hand"][0]["id"] = "CARD.REPLACEMENT"
            elif case == "hand_changed":
                r["hand"][0]["affliction"] = "AFFLICTION.BOUND"
            api = Script(a, p, b, last, pending=(2,) if case == "pending" else ())
            play(api, True, "1", "f c0 picked@0")
            self.assertEqual(len(api.calls), 1 if case in ("already","unknown") else 2, case)
        api = Script(*selected()[1:])
        with self.assertRaises(ValueError):
            run(api, "f c0 picked@0")
        self.assertFalse(api.calls)

    def test_find_name_fee_target_and_shift(self):
        for name, count in (("新牌+@0?cost=1",2), ("新牌@0?cost=1",1),
                            ("新牌+@0?cost=0",1), ("新牌+?cost=1",1)):
            api = Script(*drawn())
            run(api, "f 1 find:" + name)
            self.assertEqual(len(api.calls), count)
        a, b, last = drawn()
        raw(a)["player"]["deck"] = [raw(b)["hand"][-1]]
        api = Script(a, b, last)
        self.assertEqual(run(api, "f 1 find:新牌+@0"), "completed")
        raw(b)["hand"].append(dict(raw(b)["hand"][-1], index=3, id="CARD.SAME_NAME"))
        api = Script(a, b, last)
        run(api, "f 1 find:新牌+@0")
        self.assertEqual(len(api.calls), 1)
        for bad in ("f 1 3?r8=1", "f 1 3?stars=3", "f 1 find:新牌+@0", "f 1 find:新牌+@2?cost=1", "f 1 3?cost=1",
                    "f 1 find:新牌+@0?cost=1,cost=0", "f 1 picked", "f 1 find:新牌+@0?cost=1 e!"):
            api = Script(*drawn())
            with self.assertRaises(ValueError, msg=bad):
                run(api, bad)
            self.assertFalse(api.calls)

    def test_potion_is_explicit_and_current(self):
        a, _, _ = fight()
        raw(a)["player"]["potions"] = [dict(id="POTION.A",index=2,can_use=True)]
        a["frame"]["options"].append(option("use_potion",potion_index=2))
        b = deepcopy(a)
        raw(b)["player"]["potions"] = []
        b["frame"]["options"].reverse()
        api = Script(a, b, a)
        self.assertEqual(run(api, "f p4 1"), "completed")
        self.assertEqual(api.calls, [option("use_potion",potion_index=2)["command"],
                                     option("play_card",card_index=0,target_index=0)["command"]])
        for bad in ("f p2 1", "f 4 1", "f 1 p4", "f p4 e!"):
            api = Script(a, b, a)
            with self.assertRaises(ValueError):
                run(api, bad)
            self.assertFalse(api.calls)
        api = Script(a, b, a, pending=(1,))
        run(api, "f p4 1")
        self.assertEqual(len(api.calls), 1)

    def test_x_energy_and_hazard(self):
        a,b,last = fight()
        raw(a)["hand"][2].update(costs_x=True, cost=0)
        raw(b)["hand"][1].update(costs_x=True, cost=0)
        for cmd in ("f 3 1", "f 1 3 e", "f 3 e!"):
            api = Script(a,b,last)
            with self.assertRaises(ValueError):
                run(api,cmd)
            self.assertFalse(api.calls)
        for cmd, count in (("f 1 3?e=1 e",3), ("f 1 3?e=2 e",1)):
            api = Script(a,b,last,a)
            run(api,cmd)
            self.assertEqual(len(api.calls),count)
        for change in ("ok", "lethal", "mismatch", "affliction", "countdown", "unknown", "wither"):
            a,b,last = fight()
            for f in (a,b,last):
                r = raw(f)
                r["hand"][1 if f is a else 0].update(id="CARD.INFECTION", stats={"damage":3})
                if change == "lethal":
                    r["player"]["hp"] = 16
                if change == "affliction":
                    r["hand"][-1]["affliction"] = "AFFLICTION.BOUND"
                if change == "countdown":
                    r["enemies"][0]["powers"] = [dict(id="POWER.SANDPIT_POWER",amount=1)]
                if change == "unknown":
                    r["hand"][1 if f is a else 0].pop("stats")
                if change == "wither":
                    r["hand"][1 if f is a else 0]["id"] = "CARD.WITHER"
            api = Script(a,b,last,a)
            run(api,"f 1 3 e?loss="+("2" if change=="mismatch" else "3"))
            self.assertEqual(len(api.calls),3 if change=="ok" else 2,change)

    def test_extended_navigation_and_reward_identity(self):
        def reward(names):
            return screen("REWARD","navigation",[option("ui_claim_reward",reward_index=i) for i in range(len(names))],
                          rewards=[dict(index=i, reward_type=key, claimable=True, description=key)
                                   for i,key in enumerate(names)])
        names = ["Gold","Potion","Relic","Card"]
        frames = [reward(names[i:]) for i in range(5)]
        for prefix in ("f g", "chain gold"):
            api = Script(*frames)
            self.assertEqual(run(api,prefix+" potion relic card"),"completed")
        raw(frames[1])["rewards"][0]["description"] = "other"
        api = Script(*frames)
        run(api,"f g potion relic card")
        self.assertEqual(len(api.calls),1)
        card = screen("CARD_SELECTION","card_reward",[option("select_card_reward",card_index=0)],
                      cards=[dict(id="CARD.A",name="A")])
        empty = menus(frames[-1],option("ui_proceed_rewards"))
        for name in ("card:0:A","c0","0"):
            self.assertEqual(run(Script(card,empty,empty),f"f {name} next"),"completed")
        api = Script(card,empty,empty)
        with self.assertRaises(ValueError):
            run(api,"f card:0:B next")
        self.assertFalse(api.calls)
        with self.assertRaises(ValueError):
            run(api,"f 0 map:3:4:RestSite")
        self.assertFalse(api.calls)

    def test_errors_refresh_only_before_submission(self):
        a,p,b,last = picker()
        for lean in (False,True):
            api = Script(p,b,last)
            con,out = play(api,lean,"0")
            self.assertIn("未提交",out)
            self.assertFalse(api.calls)
            self.assertEqual(con.stamp,step.key(api.get()))
            capture(con.interact,"card:0:防御")
            self.assertEqual(len(api.calls),1)
            api = Script(a,b)
            con,out = play(api,lean,"1 >> end")
            self.assertFalse(api.calls)
            self.assertEqual(con.stamp,step.key(api.get()))
        class Uncertain(Script):
            def apply(self, obs, opt):
                super().apply(obs,opt)
                raise ValueError("unknown receipt")
        api = Uncertain(a,b)
        con = quick.Console(api)
        capture(con.interact,"brief")
        with self.assertRaisesRegex(ValueError, "unknown receipt"):
            con.interact("1")
        self.assertIsNone(con.stamp)
        self.assertEqual(len(api.calls),1)

    def test_notes_are_only_counts_and_render_against_current_deck(self):
        a,b,last = drawn()
        raw(b)["player"]["deck"] = [deepcopy(raw(b)["hand"][-1])]
        for lean in (False,True):
            api = Script(b,last)
            con,_ = play(api,lean,"card h2","card d0")
            self.assertEqual(list(con.notes.hits.values()),[2])
            self.assertIn("造成8伤害",capture(con.interact,"known"))
            cache = quick.CardNotes()
            cache.restore(con.notes.hits)
            self.assertIn("新牌+",capture(lambda:cache.show(api.get(), handoff=True)))
            raw(api.frames[0])["player"]["deck"][0]["stats"]["damage"] = 12
            self.assertIn("暂无可复用",capture(con.interact,"known"))
            cache.restore({"text to ignore":42})
            self.assertFalse(cache.hits)
