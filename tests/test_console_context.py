"""Offline checks for stamped menus, read-only aliases and reward follow-ups."""

from copy import deepcopy
import unittest

from test_quick import quick, step, brief, option, state, capture
from test_chains import Recorded, reward, screen, run
from test_flow import Script, raw, fight
from test_routes import fork
from test_continuations import selected


def offers():
    before = reward("Potion", "Card")
    pick = screen(
        "CARD_SELECTION",
        "card_reward",
        [option("select_card_reward", card_index=0), option("skip_card_reward")],
        cards=[dict(index=0, id="CARD.A", name="A", cost=1)],
        can_skip=True,
        alternatives=[dict(index=0, label="跳过")],
    )
    back = reward("Potion")
    empty = reward()
    after = screen(
        "MAP",
        "map_select",
        [option("select_map_node", row=3, col=0)],
        choices=[dict(row=3, col=0, type="Monster")],
    )
    frames = before, pick, back, empty, after
    for f in frames:
        raw(f).update(player=dict(id="C", hp=50, max_hp=80, gold=20, potions=[]))
        raw(f)["context"].update(room_type="Monster")
    for f in (before, back):
        raw(f)["rewards"][0]["description"] = "甲药"
    return frames


def console(api, lean_mode=True):
    con = quick.Console(api, lean=lean_mode)
    capture(con.handle, "brief")
    return con


class RewardContext(unittest.TestCase):
    def test_verified_explicit_pass_can_leave_the_only_reopened_card(self):
        _, pick, _, _, after = offers()
        first = reward("Card")
        raw(first).update(context=raw(pick)["context"], player=raw(pick)["player"], navigation_reward_type="Card")
        for cmd, pushed in (("chain 1 pass-card", 3), ("f 1 pass-card", 3), ("f 1 next", 2)):
            api = Recorded(first, pick, first, after)
            con = console(api)
            capture(con.interact, "0")
            msg = capture(con.interact, cmd)
            self.assertEqual(len(api.calls), pushed, msg)

    def test_nameless_potion_needs_a_separate_confirmation(self):
        first, pick, back, empty, after = offers()
        for f in (first, back):
            raw(f)["rewards"][0].pop("description")
        api = Recorded(first, pick, back, empty, after)
        con = console(api)
        capture(con.interact, "1")
        capture(con.interact, "f c0 potion next")
        self.assertEqual(len(api.calls), 2)

    def test_pick_and_skip_with_verified_remainder_in_both_parsers(self):
        for mode in (True, False):
            for cmd in ("f c0 potion next", "f 1 potion next", "chain 0 potion next"):
                api = Recorded(*offers())
                con = console(api, mode)
                self.assertIn("甲药", capture(con.interact, "1"))
                self.assertIn("甲药", capture(con.interact, "brief"))
                self.assertEqual(len(api.calls), 1)
                text = capture(con.interact, cmd)
                self.assertEqual(
                    [x["action"] for x in api.calls],
                    [
                        "ui_claim_reward",
                        "skip_card_reward" if " 1 " in cmd else "select_card_reward",
                        "ui_claim_reward",
                        "ui_proceed_rewards",
                    ],
                    text,
                )
                self.assertIsNone(con.reward_source)

    def test_nested_claim_keeps_only_the_last_public_list(self):
        before, pick, back, empty, after = offers()
        first = reward("Gold", "Potion", "Card")
        raw(first).update(context=raw(before)["context"], player=raw(before)["player"])
        raw(first)["rewards"][1]["description"] = "甲药"
        api = Recorded(first, before, pick, back, empty, after)
        con = console(api)
        text = capture(con.interact, "f g card")
        self.assertIn("上屏余药 甲药", text)
        self.assertEqual(len(api.calls), 2)
        capture(con.interact, "f c0 potion next")
        self.assertEqual(len(api.calls), 5)

    def test_remainder_change_never_claims(self):
        for key in (
            "claim",
            "name",
            "kind",
            "extra",
            "blocked",
            "floor",
            "player",
            "room",
            "session",
            "busy",
            "pending",
        ):
            before, pick, back, empty, after = offers()
            api = Script(before, pick, back, empty, after, pending=(2,) if key == "pending" else ())
            z = api.frames[2]
            r = raw(z)
            if key == "claim":
                r["rewards"][0]["claimable"] = False
            if key == "name":
                r["rewards"][0]["description"] = "乙药"
            if key == "kind":
                r["rewards"][0]["reward_type"] = "Relic"
            if key == "extra":
                r["rewards"].append(dict(r["rewards"][0], index=3, reward_type="Gold"))
            if key == "blocked":
                r["blocked_potion"] = True
            if key == "floor":
                r["context"]["floor"] += 1
            if key == "player":
                r["player"]["id"] = "D"
            if key == "room":
                r["context"]["room_type"] = "Elite"
            if key == "session":
                z["control"]["session"] = "foreign"
            if key == "busy":
                z["control"]["busy"] = True
            con = console(api)
            capture(con.interact, "1")
            msg = capture(con.interact, "f c0 potion next")
            self.assertEqual(len(api.calls), 2, (key, msg))
            self.assertIn("已提交1/3", msg)

    def test_no_auto_claim_or_guess_after_reload_or_revision_change(self):
        for cold in ("skip", "restart", "drift", "pending"):
            api = Script(*offers(), pending=(1,) if cold == "pending" else ())
            con = console(api)
            msg = capture(con.interact, "1")
            if cold == "restart":
                con = console(api)
            if cold == "drift":
                api.frames[1]["control"]["revision"] += 1
                self.assertNotIn("上屏余药", capture(con.interact, "brief"))
            if cold == "pending":
                self.assertNotIn("上屏余药", msg)
            capture(con.interact, "f c0 next" if cold == "skip" else "f c0 potion next")
            self.assertEqual(len(api.calls), 2)
            capture(con.interact, "0")
            self.assertEqual(len(api.calls), 3)  # separate manual menu still works

    def test_frontier_never_uses_a_stale_reward_slot(self):
        a, b, c, d, e = offers()
        raw(a)["rewards"].reverse()
        for j, v in enumerate(raw(a)["rewards"]):
            v["index"] = j
        api = Recorded(a, b, c, d, e)
        con = console(api)
        self.assertIn("上屏余药", capture(con.interact, "0"))
        capture(con.interact, "f c0 potion next")
        self.assertEqual(api.calls[2]["args"], dict(reward_index=0))

    def test_not_a_card_claim_or_unstable_room_no_hint(self):
        for key in ("source", "floor", "dup", "blocked", "unknown", "missing"):
            first, pick, *rest = offers()
            if key == "source":
                raw(first)["rewards"][1]["reward_type"] = "SpecialCard"
            if key == "floor":
                raw(pick)["context"]["floor"] += 1
            if key == "dup":
                raw(first)["rewards"][0]["index"] = 1
            if key == "blocked":
                raw(first)["blocked_potion"] = True
            if key == "unknown":
                raw(first)["rewards"][0].pop("claimable")
            if key == "missing":
                raw(first)["player"].pop("id")
            api = Recorded(first, pick, *rest)
            con = console(api)
            self.assertNotIn("上屏余药", capture(con.interact, "1"), key)


class Menus(unittest.TestCase):
    def test_map_modes_keep_all_branches_and_labels(self):
        view = fork()
        rows = raw(view)["map"]["rows"]
        rows[0][0]["current"] = True
        api = Recorded(view)
        con = console(api)
        compact = capture(con.handle, "map")
        plain = capture(con.handle, "map full")
        self.assertIn("6|1火@>0,2", compact)
        self.assertIn("7|0怪*>0 2精>2", compact)
        self.assertIn("7,0Monster*>0", plain)
        self.assertEqual(plain, capture(brief.inspect, view, "map"))
        self.assertEqual(plain, capture(console(api, False).handle, "map"))
        self.assertEqual(compact.split("行|")[0], plain.split("6,1RestSite")[0])
        self.assertFalse(api.calls)
        self.assertEqual(con.stamp, step.key(view))
        for patch in (dict(row=4), dict(type="Other"), dict(children=[dict(row=11, col=1)])):
            changed = deepcopy(rows)
            changed[1][1].update(patch)
            self.assertIsNone(brief.short_map(changed))
        rows[1][1].update(children=[dict(row=11, col=1)])
        text = capture(lambda: brief.map_details(view["frame"], short=True))
        self.assertIn("7,2Elite>(11,1)", text)
        rows = raw(api.frames[0])["map"]["rows"]
        rows[1][1]["children"] = [dict(col=0)]
        self.assertIn("7,2Elite>(?,0)", capture(con.handle, "map"))
        for broken in ([None], [dict(col="bad")], [dict(row=8)], 0):
            rows[1][1]["children"] = broken
            self.assertIn("地图连线不完整", capture(con.handle, "map"))
        self.assertFalse(api.calls)

    def test_picked_hint_and_validation_share_the_source_check(self):
        for origin in ["deck", "discard", "unknown"]:
            api = Script(*selected(origin), pending=(1,))
            con = console(api)
            note = capture(con.interact, "1")
            msg = capture(con.interact, "f c0 picked@0")
            if origin == "unknown":
                self.assertIn("不接 picked", note)
                self.assertIn("未提交", msg)
                self.assertEqual(len(api.calls), 1)
            else:
                self.assertIn("才接 picked", note)
                self.assertEqual(len(api.calls), 3, msg)

    @staticmethod
    def potion():
        a = state()
        raw(a)["player"]["potions"] = [dict(id="P.Q", index=2, can_use=True)]
        a["frame"]["options"].append(option("use_potion", potion_index=2, target_index=0))
        return a

    def test_potion_alias_is_a_single_stamped_menu_use(self):
        for cmd in ("f p4", "flow p4"):
            a = self.potion()
            api = Recorded(a, state())
            self.assertEqual(run(api, cmd), "completed")
            self.assertEqual(api.calls, [option("use_potion", potion_index=2, target_index=0)["command"]])
        for change in (
            "stale",
            "discard",
            "disabled",
            "identity",
            "index",
            "pending",
            "empty",
            "slot",
            "special",
            "duplicate",
        ):
            a = self.potion()
            p = raw(a)["player"]["potions"]
            if change == "discard":
                a["frame"]["options"][4] = option("discard_potion", potion_index=2)
            if change == "disabled":
                p[0]["can_use"] = False
            if change == "identity":
                p[0].pop("id")
            if change == "index":
                p[0]["index"] = 4
            if change == "pending":
                a["operation_timing"] = dict(in_flight=True)
            if change == "empty":
                p.clear()
            if change == "special":
                a["frame"]["options"][4]["command"]["args"]["target_index"] = -1
            if change == "duplicate":
                p.append(deepcopy(p[0]))
            api = Recorded(a, state())
            with self.assertRaises(ValueError):
                quick.submit(
                    api,
                    api.get(),
                    "stale" if change == "stale" else step.key(api.get()),
                    "f p2" if change == "slot" else "f p4",
                )
            self.assertFalse(api.calls)

    def test_follow_aliases_are_whitelisted_before_action(self):
        self.assertEqual(
            quick.follow_queries("relic r3 | look potion 2 | look card h0 | r1"),
            ["card r3", "card p2", "card h0", "card r1"],
        )
        api = Recorded(*fight())
        con = console(api)
        for x in [
            "look 0",
            "look end",
            "potion 0 | f 1 3",
            "look look card r0",
            "relic 1 |",
            "look card h0 >> end",
            "potion -1",
            "relic p1",
            "power | look mark sl",
            " | ".join(["deck"] * 9),
        ]:
            with self.assertRaises(quick.NotSent):
                con.handle("1 >> " + x)
        self.assertFalse(api.calls)
        asked = []

        def read(q):
            asked.append(q)
            return api.get()

        api.get_for_read = read
        capture(con.handle, "1 >> look potion 2 | relic r1")
        self.assertEqual(asked, ["look card p2 | card r1"])
        self.assertEqual(len(api.calls), 1)

    def test_receipt_describes_submissions_without_resuming(self):
        self.assertIn("已发齐", quick.pending_notice("已提交2/2 pending decision_available"))
        self.assertIn("余2步未发", quick.pending_notice("已提交1/3 pending decision_available"))
        self.assertIn("pending busy", quick.pending_notice("已提交1/1 pending busy"))
        self.assertIn("手牌数量变化", quick.pending_notice("已提交1/2 pending · 手牌数量变化"))
        for s in ("pending", "已提交2/1 pending decision_available"):
            self.assertIsNone(quick.pending_notice(s))
        api = Recorded(*fight(), status="pending")
        con = console(api)
        text = capture(con.handle, "f 1 3 >> piles")
        self.assertIn("余1步未发", text)
        self.assertNotIn("discard_pile", text)
        self.assertEqual(len(api.calls), 1)
