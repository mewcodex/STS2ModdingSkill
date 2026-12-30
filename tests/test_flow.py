"""Offline fixtures only. Each submission must be one current, explicitly chosen option."""
from copy import deepcopy
import unittest

from test_chains import Recorded, combat, menus, option, run, screen
from test_quick import capture, quick, step


def raw(obs):
    return obs["frame"]["raw"]


def fight():
    frames = combat()
    for f in frames:
        raw(f)["enemies"][0].update(id="MONSTER.A", instance_id="enemy:0", max_hp=25)
        for card in raw(f)["hand"]:
            if card["id"] == "CARD.DEFEND_SILENT":
                card.update(target_type="Self")
    return frames


class Script(Recorded):
    def __init__(self, *frames, pending=()):
        super().__init__(*frames)
        self.pending = pending

    def apply(self, obs, opt):
        super().apply(obs, opt)
        return "pending" if len(self.calls) in self.pending else "completed"


def picker(optional=False):
    a, b, last = fight()
    p = deepcopy(b)
    p["frame"]["screen"] = "CARD_SELECTION"
    r = raw(p)
    limits = dict(min_select=0 if optional else 1, max_select=2 if optional else 1, can_skip=optional)
    src = dict(in_combat=True, source_zone="hand", purpose="combat_choice", provenance="gui_selector", **limits)
    r.pop("enemies")
    r.update(decision="card_select", cards=[dict(c, can_play=False) for c in r.pop("hand")],
             selection_context=src, selected_count=0, can_confirm=optional, **limits)
    menus(p, option("select_cards", indices="0"), option("select_cards", indices="1"))
    raw(b)["hand"].pop(0)
    raw(b)["hand"][0]["index"] = 0
    menus(b, option("play_card", card_index=0), option("end_turn"))
    raw(last)["hand"].clear()
    return a, p, b, last


class Flow(unittest.TestCase):
    def test_shared_console_and_followup(self):
        for lean in (False, True):
            a, b, last = fight()
            raw(b)["hand"].append(dict(raw(b)["hand"][0], index=2, id="CARD.NEW"))
            raw(b)["player"]["block"] = 8
            api = Recorded(a, b, last)
            con = quick.Console(api, lean=lean)
            capture(con.handle, "brief")
            result = capture(con.handle, "f 1 3?b=8,e=1 >> piles")
            self.assertEqual([op["args"]["card_index"] for op in api.calls], [0, 1], result)
            self.assertEqual(con.stamp, step.key(api.get()))
            for verb in ("batch", "chain"):
                strict = Recorded(a, b, last)
                run(strict, verb+" 1 3")
                self.assertEqual(len(strict.calls), 1)

    def test_preflight(self):
        api = Recorded(*fight())
        for command in ("f 1 1", "f 1 0", "f 1 k0", "f 1 k2 3", "f 1 k2 e!", "f 1 k1 3?h1.cost=1",
                        "f 1 3?out=1", "f 1 3?orb=X:1:2", "f 1 3?rng=2", "f 1 g 2", "f 1 next",
                        "f 1 g card 3", "f 1 e 3", "f 1 3 42", "f 1 c0", "f 1 ok", "f 1 3?e=0,e=1"):
            with self.assertRaises(ValueError, msg=command):
                run(api, command)
        with self.assertRaises(ValueError):
            run(api, "f 1 3", True)
        with self.assertRaises(ValueError):
            quick.submit(api, api.get(), "stale", "f 1 3")
        self.assertFalse(api.calls)

    def test_guard_and_identity(self):
        a, b, last = fight()
        raw(b)["hand"][1]["cost"] = 0
        for suffix, count in (("", 1), ("?h2.cost=0,t0=15", 2), ("?h2.cost=1", 1), ("?h2.cost=0,e=0", 1)):
            api = Recorded(a, b, last)
            run(api, "flow 1 3"+suffix)
            self.assertEqual(len(api.calls), count)
        for change in ("round", "floor", "hp", "id", "instance_id", "hidden", "intent", "dead", "hand",
                       "reorder", "session", "busy", "in_flight", "revision", "new_target", "pending", "danger"):
            a, b, last = fight()
            r = raw(b)
            e = r["enemies"][0]
            if change in ("round", "floor"):
                r["context"][change] += 1
            elif change == "hp":
                r["player"]["hp"] -= 1
            elif change in ("id", "instance_id"):
                e[change] += "2"
            elif change == "hidden":
                e["intent_visible"] = False
            elif change == "intent":
                e["intents"][0]["damage"] += 1
            elif change == "dead":
                e["hp"] = 0
            elif change == "hand":
                r["hand"][1]["upgraded"] = True
            elif change == "reorder":
                r["hand"].reverse()
            elif change == "session":
                b["control"]["session"] = "other"
            elif change == "busy":
                b["control"]["busy"] = True
            elif change == "in_flight":
                b["operation_timing"] = {"in_flight": True}
            elif change == "new_target":
                menus(b, option("play_card", card_index=1, target_index=0))
            elif change == "danger":
                r["hand"].append(dict(id="CARD.BURN"))
            api = Script(a, b, last, pending=(1,) if change == "pending" else ())
            if change == "revision":
                api.frames[1]["control"]["revision"] = 1
            reason = run(api, "f 1 3")
            self.assertEqual(len(api.calls), 1, (change, reason))
            self.assertIn("已提交1/2", reason)

    def test_end_and_deliberate_forgo(self):
        a, b, last = fight()
        for cmd, count in (("f 1 e", 1), ("f 1 e!?e=1", 2), ("f 1 3 e", 3), ("f 1 3 end?b=7", 2)):
            api = Recorded(a, b, last, a)
            reason = run(api, cmd)
            self.assertEqual(len(api.calls), count, reason)
        for mode in ("draw", "cost", "potion", "panel", "lethal", "new"):
            a, b, last = fight()
            if mode == "draw":
                raw(b)["hand"].append(dict(raw(b)["hand"][0], index=2))
            if mode == "cost":
                raw(b)["hand"][0]["cost"] = 0
            if mode == "potion":
                raw(b)["player"]["potions"] = [{"id": "NEW"}]
            if mode == "panel":
                raw(b)["commands"] = ["special"]
            if mode == "lethal":
                raw(a)["player"]["hp"] = raw(b)["player"]["hp"] = 18
            if mode == "new":
                b["frame"]["options"].append(option("play_card", card_index=0, target_index=0))
            api = Recorded(a, b, last)
            run(api, "f 1 e!")
            self.assertEqual(len(api.calls), 1, mode)
        a, b, last = fight()
        last["frame"]["options"].append(option("play_card", card_index=0))
        api = Recorded(a, b, last, a)
        run(api, "f 1 3 e")
        self.assertEqual(len(api.calls), 2)

    def test_picker_and_return(self):
        a, p, b, last = picker()
        api = Script(a, p, b, last, a, pending=(1,))
        self.assertEqual(run(api, "f 1 k1 3 e"), "completed")
        self.assertEqual([c["args"] for c in api.calls[1:]], [{"indices": "0"}, {"card_index": 0}, {}])
        api = Script(p, b, last)
        self.assertEqual(run(api, "f c0 h1"), "completed")
        api = Script(a, p, b, last, pending=(1, 2))
        self.assertIn("pending", run(api, "f 1 k1 3"))
        self.assertEqual(len(api.calls), 2)

    def test_multiselect_pending_and_confirmation(self):
        for optional in (False, True):
            a, p, b, last = picker(optional)
            if not optional:
                raw(p)["selection_context"].update(min_select=2, max_select=2)
                raw(p).update(min_select=2, max_select=2)
            q = deepcopy(p)
            raw(q).update(selected_count=1, cards=[dict(raw(q)["cards"][1], index=0)], can_skip=False)
            raw(q)["selection_context"]["can_skip"] = False
            menus(q, option("confirm_selection") if optional else option("select_cards", indices="0"))
            api = Script(a, p, q, b, last, pending=(1, 2))
            cmd = "f 1 k1 ok 3" if optional else "f 1 k1 k2"
            self.assertEqual(run(api, cmd), "completed")
            self.assertEqual(api.calls[2]["action"], "confirm_selection" if optional else "select_cards")
            raw(q)["cards"][0]["id"] = "CARD.OTHER"
            api = Script(a, p, q, b, last, pending=(1, 2))
            run(api, cmd)
            self.assertEqual(len(api.calls), 2)

    def test_pending_needs_exact_stable_hand(self):
        class Drift(Script):
            def get(self, ready=True):
                obs = super().get(ready)
                if not ready:
                    obs["control"]["revision"] += 1
                return obs
        for mode in ("drift", "filtered", "source", "round", "id", "context", "purpose", "pending"):
            a, p, b, last = picker()
            r = raw(p)
            if mode == "filtered":
                r["cards"].pop()
            if mode == "source":
                r["selection_context"]["source_zone"] = "discard"
            if mode == "purpose":
                r["selection_context"]["purpose"] = "upgrade"
            if mode == "context":
                r["selection_context"]["max_select"] = 3
            if mode == "round":
                r["context"]["round"] += 1
            if mode == "id":
                r["cards"][0]["id"] = "CARD.NEW"
            api = (Drift if mode == "drift" else Script)(a, p, b, last, pending=(1,))
            run(api, "f 1 3" if mode == "pending" else "f 1 k1 3")
            self.assertEqual(len(api.calls), 1, mode)

    def test_victory_gold_and_card(self):
        a, b, last = fight()
        reward = screen("REWARD", "reward", [option("ui_claim_reward", reward_index=0)],
                        rewards=[dict(index=0, reward_type="Gold", claimable=True)])
        reward["control"]["session"] = a["control"]["session"]
        raw(reward)["context"] = raw(a)["context"]
        card = deepcopy(reward)
        raw(card)["rewards"][0]["reward_type"] = "Card"
        api = Recorded(a, reward, card, last)
        self.assertEqual(run(api, "f 1 g card"), "completed")
        for other in (b, card):
            api = Recorded(a, other, card, last)
            run(api, "f 1 g card")
            self.assertEqual(len(api.calls), 1)

    def test_map_boundary_and_room(self):
        m = screen("MAP", "map_select", [option("select_map_node", row=4, col=1)],
                   choices=[dict(row=4, col=1, type="RestSite")])
        fire = screen("REST", "rest_site", [option("choose_option", option_index=2)])
        raw(fire).update(options=[dict(index=2, option_id="SMITH", is_enabled=True)])
        raw(fire)["context"].update(room_type="RestSite", floor=4)
        prev = screen("REWARD", "navigation", [option("ui_proceed_rewards")], rewards=[])
        raw(prev)["player"] = raw(m)["player"] = raw(fire)["player"] = {"id": "hero"}
        cmd = "f next map:4:1:RestSite smith"
        api = Script(prev, m, fire, m, pending=(1,))
        self.assertEqual(run(api, cmd), "completed")
        def gate(obs, op):
            if obs["frame"]["screen"] == "MAP":
                raise ValueError("选路未提交")
        api = Script(prev, m, fire, m, pending=(1,))
        api.before_chain_step = gate
        self.assertIn("选路未提交", run(api, cmd))
        self.assertEqual(len(api.calls), 1)
        raw(fire)["options"][0]["is_enabled"] = False
        api = Recorded(prev, m, fire, m)
        run(api, cmd)
        self.assertEqual(len(api.calls), 2)
        for suffix in ("map:4:1 smith", "map:4:1:Monster smith", "map:4:1:RestSite smith 1"):
            api = Recorded(prev, m, fire)
            with self.assertRaises(ValueError):
                run(api, "f next "+suffix)
            self.assertFalse(api.calls)

    def test_chest(self):
        m = screen("MAP", "map_select", [option("select_map_node", row=4, col=1)],
                   choices=[dict(row=4, col=1, type="Treasure")])
        frames = [screen("CHEST", "navigation", [option(n)]) for n in
                  ("ui_open_chest", "ui_claim_chest_relic", "ui_proceed")]
        for f in frames:
            raw(f)["context"].update(room_type="Treasure", floor=4)
        api = Recorded(m, *frames, m)
        self.assertEqual(run(api, "f map:4:1:Treasure open take next"), "completed")
        frames[1]["frame"]["options"].append(option("other"))
        api = Recorded(m, *frames, m)
        run(api, "f map:4:1:Treasure open take next")
        self.assertEqual(len(api.calls), 2)


if __name__ == "__main__":
    unittest.main()
