"""Offline single-player chain regression tests, using the live bridge's reason field."""

import copy
import io
import unittest
from contextlib import redirect_stdout

from test_quick import quick, step, state, option, Fake


def menus(o, *options):
    o["frame"]["options"] = list(options)
    return o


def screen(name, decision, options, **raw):
    return dict(
        control=dict(session="a", revision=1, ready=True),
        frame=dict(
            screen=name,
            reason="decision_available",
            options=options,
            raw=dict(context=dict(act=1, floor=3), decision=decision, **raw),
        ),
    )


class Recorded:
    def __init__(self, *frames, status="completed"):
        self.frames = [copy.deepcopy(f) for f in frames]
        self.calls = []
        self.status = status
        for i, f in enumerate(self.frames):
            f["control"]["revision"] = i + 1

    def get(self, ready=True):
        return copy.deepcopy(self.frames[len(self.calls)])

    def apply(self, obs, opt):
        assert obs == self.get() and opt in obs["frame"]["options"]
        self.calls.append(opt["command"])
        return self.status


def run(api, command, hide=False):
    initial = api.get()
    return quick.submit(api, initial, step.key(initial), command, hide)[1]


def combat():
    start = state()
    r = start["frame"]["raw"]
    r["context"]["energy"] = 2
    r["hand"][0].update(
        id="CARD.MOD-SWING",
        name="挥砍",
        rarity="Common",
        stats={"damage": 5, "hitcount": 2},
        upgraded=True,
        preview_stats={"damage": 5},
    )
    r["hand"][1].update(cost=2, preview_stats={"block": 5})
    start["frame"]["options"][1] = option("play_card", card_index=0, target_index=0)
    after = copy.deepcopy(start)
    r = after["frame"]["raw"]
    r["context"]["energy"] = 1
    r["enemies"][0]["hp"] = 15
    c = r["hand"].pop(0)
    c.pop("preview_stats")
    r["discard_pile"].append(dict(c, can_play=False))
    r["hand"][0].update(index=0, can_play=False)
    r["hand"][1].update(index=1)
    menus(after, option("play_card", card_index=1), option("end_turn"))
    last = copy.deepcopy(after)
    r = last["frame"]["raw"]
    r["context"]["energy"] = 0
    r["player"]["block"] += 5
    r["discard_pile"].append(dict(r["hand"].pop(), can_play=False))
    menus(last, option("end_turn"))
    return start, after, last


class Combat(unittest.TestCase):
    def test_visible_relic_counter_reset(self):
        a,b,c = combat()
        a["frame"]["raw"]["player"]["relics"] = [dict(id="RELIC.FAN",counter=2)]
        after = b["frame"]["raw"]["player"]
        after["relics"] = [dict(id="RELIC.FAN",counter=0)]
        for command, count in (("chain 1 3?r0=0", 2), ("chain 1 3?r0=3", 1), ("chain 1 3", 1)):
            api = Recorded(a,b,c)
            reason = run(api, command)
            self.assertEqual(len(api.calls), count, reason)
            if count == 1:
                self.assertIn("遗物r0预计", reason)
        for update in (dict(counter=None), dict(id="RELIC.OTHER"), dict(counter=1), dict(extra=True)):
            changed = copy.deepcopy(b)
            changed["frame"]["raw"]["player"]["relics"][0].update(update)
            api = Recorded(a,changed,c)
            run(api, "chain 1 3?r0=0")
            self.assertEqual(len(api.calls), 1)
        for invalid in ("r1=0","r0=-1","r00=0","r0=0,r0=1"):
            api = Recorded(a,b,c)
            with self.assertRaises(ValueError):
                run(api,"chain 1 3?"+invalid)
            self.assertFalse(api.calls)
        a["frame"]["raw"]["player"]["relics"][0]["counter"] = None
        api = Recorded(a,b,c)
        with self.assertRaises(ValueError):
            run(api,"chain 1 3?r0=0")
        self.assertFalse(api.calls)

    def test_hand_stop_explains_current_slot(self):
        for change, why in ((dict(can_play=False), "现不可打"),
                            (dict(description="效果翻倍"), "牌文变化"),
                            (dict(description="效果翻倍", preview_stats={}), "牌文和预览变化"),
                            (dict(preview_by_target=[]), "目标预览变化")):
            a,b,c = combat()
            second = b["frame"]["raw"]["hand"][1]
            second.update(change)
            api = Recorded(a,b,c)
            message = run(api, "chain 1 3")
            self.assertEqual(len(api.calls), 1)
            self.assertIn("h1" + second["name"] + why, message)

    def test_many_changed_previews_stay_short(self):
        old = [dict(id="GEM", name="蓝宝石", description="A") for _ in range(5)]
        new = [dict(c,description="B") for c in old]
        self.assertEqual(quick.chains.hand_note(old,new), "（h0蓝宝石牌文变化、h1蓝宝石牌文变化等5张）")
        new[-1]["id"] = "OTHER"
        self.assertEqual(quick.chains.hand_note(old,new), "")

    def test_vulnerable_only_changes_one_target_damage_preview(self):
        for field in ("damage", "ostydamage", "calculateddamage"):
            old = [dict(enemy_index=0, stats={field:6, "hitcount":1})]
            new = [dict(enemy_index=0, stats={field:9, "hitcount":1})]
            check = quick.chains.damage_preview_only
            self.assertTrue(check(old, new, 0))
            self.assertFalse(check(old, new, 1))
            self.assertFalse(check(new, old, 0))
            new[0]["stats"]["hitcount"] = 2
            self.assertFalse(check(old, new, 0))

    def test_osty_uses_target_preview_and_checks_pet(self):
        for case in ("valid", "pet", "unavailable", "base_only", "other_target", "wrong_hp"):
            a,b,c = combat()
            for card in (a["frame"]["raw"]["hand"][0], b["frame"]["raw"]["discard_pile"][0]):
                card.update(type="Attack", stats={"ostydamage":10})
            player_card = a["frame"]["raw"]["hand"][0]
            player_card["preview_stats"] = {} if case == "base_only" else {"ostydamage":6}
            if case != "base_only":
                player_card["preview_by_target"] = [
                    dict(enemy_index=int(case == "other_target"), stats={"ostydamage":10})]
            if case == "unavailable":
                player_card["preview_unavailable"] = True
            if case == "wrong_hp":
                b["frame"]["raw"]["enemies"][0]["hp"] += 1
            a["frame"]["raw"]["pets"] = [dict(hp=2)]
            b["frame"]["raw"]["pets"] = [dict(hp=1 if case == "pet" else 2)]
            api = Recorded(a,b,c)
            reason = run(api, "chain 1 3")
            self.assertEqual(len(api.calls), 2 if case == "valid" else 1, (case, reason))

    def test_calculated_damage_requires_live_preview(self):
        for preview, expected in [(5, 2), (4, 1), (None, 1), (5.5, 1)]:
            a,b,c = combat()
            for card in (a["frame"]["raw"]["hand"][0], b["frame"]["raw"]["discard_pile"][0]):
                card.update(type="Attack", stats={"calculateddamage":5, "hitcount":2})
            a["frame"]["raw"]["hand"][0]["preview_stats"] = (
                {"calculateddamage":preview, "extradamage":1} if preview is not None else {})
            api = Recorded(a,b,c)
            reason = run(api, "chain 1 3")
            self.assertEqual(len(api.calls), expected, reason)

    def test_suffix_bound_on_first_frame_only(self):
        a,b,c = combat()
        first = a["frame"]["raw"]["player"]
        after = b["frame"]["raw"]["player"]
        old = dict(id="POWER.TEST_HARD_SHELL_POWER", amount=2)
        first["powers"] = [old]
        after["powers"] = [dict(old, amount=4)]
        cmd = "chain 1 3?p.*shell=4"
        api = Recorded(a,b,c)
        self.assertEqual(run(api, cmd), "completed")
        after["powers"] = [dict(id="POWER.OTHER_SHELL_POWER", amount=4)]
        api = Recorded(a,b,c)
        run(api, cmd)
        self.assertEqual(len(api.calls), 1)
        for icons in ([], [old, *after["powers"]]):
            first["powers"] = icons
            api = Recorded(a,b,c)
            with self.assertRaisesRegex(ValueError, "首帧未唯一匹配"):
                run(api, cmd)
            self.assertFalse(api.calls)

    def test_new_buffs_are_simultaneous_but_existing_order_is_checked(self):
        a,b,c = combat()
        old = [dict(id="POWER.THORNS_POWER", amount=1), dict(id="POWER.DEXTERITY_POWER", amount=2)]
        new = [dict(id="POWER.STRENGTH_POWER", amount=3), dict(id="POWER.BLOCK_NEXT_TURN_POWER", amount=4)]
        a["frame"]["raw"]["player"]["powers"] = old
        for icons, count in [(old + new, 2), (old + new[::-1], 2),
                             (old[::-1] + new, 1), (new + old, 1),
                             (old + new + new[:1], 1), (old + new[:1], 1)]:
            b["frame"]["raw"]["player"]["powers"] = icons
            api = Recorded(a,b,c)
            reason = run(api, "chain 1 3?p.BlockNextTurn=4,p.Strength=3")
            self.assertEqual(len(api.calls), count, reason)

    def test_group_skill_before_single_target(self):
        for kind, instance, stats, allowed in (
            ("Skill", 102, {}, True), ("Attack", 102, {}, False),
            ("Skill", 101, {}, False), ("Skill", 102, {"damage": 2}, False),
        ):
            a,b,c = combat()
            a["frame"]["options"][1] = option("play_card", card_index=0)
            for frame in (a,b):
                r = frame["frame"]["raw"]
                enemy = r["enemies"][0]
                enemy.update(instance_id=101, hp=25)
                r["enemies"].append(dict(enemy, instance_id=instance))
                first = r["hand"][0] if frame is a else r["discard_pile"][0]
                first.update(type=kind, target_type="AllEnemies", stats=stats)
                if frame is a:
                    first["preview_stats"] = {}
                frame["frame"]["options"][-1 if frame is a else 0] = option(
                    "play_card", card_index=2 if frame is a else 1, target_index=1)
            api = Recorded(a,b,c)
            reason = run(api, "chain 1 3")
            self.assertEqual(len(api.calls), 2 if allowed else 1, reason)
            if not allowed:
                self.assertIn("群攻", reason)

    def test_whole_decimal_preview_and_player_drift(self):
        for value in (5.0, 5.25, float("inf"), True, "5"):
            a, b, c = combat()
            a["frame"]["raw"]["hand"][0]["preview_stats"] = {"damage":value, "block":0.0}
            api = Recorded(a,b,c)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls), 2 if value == 5.0 else 1)
        for value, guard, calls in [(3.75, "?b=3", 2), (3.75, "", 1), (3.75, "?b=4", 1),
                                    (float("inf"), "?b=3", 1), (True, "?b=3", 1)]:
            a,b,c = combat()
            a["frame"]["raw"]["hand"][0]["preview_stats"]["block"] = value
            b["frame"]["raw"]["player"]["block"] = 3
            api = Recorded(a,b,c)
            message = run(api, "chain 1 3" + guard)
            if value == 3.75 and not guard:
                self.assertIn("盾预览3.75", message)
            self.assertEqual(len(api.calls), calls)
        a,b,c = combat()
        b["frame"]["raw"]["player"]["relics"] = [dict(id="RELIC.TEST")]
        api = Recorded(a,b,c)
        self.assertIn("自身（遗物）", run(api,"chain 1 3"))
        self.assertEqual(len(api.calls),1)

    def test_prediction_mismatch_identifies_unchanged_block_and_extra_status(self):
        a, b, c = combat()
        for f in (a,b):
            f["frame"]["raw"]["player"]["block"] = 10
        a["frame"]["raw"]["hand"][0]["preview_stats"]["block"] = 9
        b["frame"]["raw"]["enemies"][0]["powers"] = [
            dict(id="POWER.SLOW_POWER", amount=1, visible_amount=20),
            dict(id="POWER.SHRINK_POWER", amount=2, visible_amount=2)]
        api = Recorded(a,b,c)
        reason = run(api, "chain 1 3?t0.Slow=20")
        self.assertIn("自身（盾预计19实际10）", reason)
        self.assertIn("敌人（t0 SHRINK实际2）", reason)
        self.assertIn("t0.Slow 层数不符", run(Recorded(a,b,c), "chain 1 3?t0.Slow=1"))
        self.assertEqual(len(api.calls),1)

    def test_single_orb_into_free_slot(self):
        a,b,c = combat()
        for i,f in enumerate((a,b,c)):
            left = dict(orb_id="LIGHTNING_ORB", name="闪电", slot_index=0, passive_value=3,
                        evoke_value=8, is_front=True)
            right = dict(orb_id="FROST_ORB", name="冰霜", slot_index=1, passive_value=2,
                         evoke_value=5, is_front=False)
            f["frame"]["raw"].update(orb_capacity=2, orbs=[left,right] if i else [left])
        for guard in ("冰霜:2:5","FROST_ORB:2:5"):
            self.assertEqual(run(Recorded(a,b,c), "chain 1 3?orb="+guard), "completed")
        for guard in ("","?orb=冰霜:2:6","?orb=闪电:2:5","?orb=冰霜:3:5"):
            api=Recorded(a,b,c)
            run(api,"chain 1 3"+guard)
            self.assertEqual(len(api.calls),1)
        for drift in (lambda r:r["orbs"][0].update(passive_value=4),
                      lambda r:r["orbs"][-1].update(is_front=True),
                      lambda r:r.update(orb_capacity=3),lambda r:r["orbs"].pop(0)):
            api=Recorded(a,b,c)
            drift(api.frames[1]["frame"]["raw"])
            run(api,"chain 1 3?orb=冰霜:2:5")
            self.assertEqual(len(api.calls),1)
        a["frame"]["raw"]["orb_capacity"]=1
        api=Recorded(a,b,c)
        with self.assertRaises(ValueError):
            run(api,"chain 1 3?orb=冰霜:2:5")
        self.assertEqual(api.calls,[])

    def test_after_play_upgrade_checks_all_other_fields(self):
        for pile in ("discard_pile", "exhaust_pile"):
            a, b, c = combat()
            start, end = a["frame"]["raw"], b["frame"]["raw"]
            for raw in (start, end):
                raw["player"]["relics"] = [{"id": "RELIC.RAZOR_TOOTH"}]
                raw["exhaust_pile"] = []
            start["hand"][0].update(upgraded=False, type="Attack")
            if pile == "exhaust_pile":
                end[pile].append(end["discard_pile"].pop())
            end[pile][-1].update(name="挥砍+", type="Attack", stats=dict(damage=7, hitcount=2))
            api = Recorded(a, b, c)
            self.assertEqual(run(api, "chain 1 3"), "completed")
            for change in ("cost", "hp", "keywords", "stats", "id", "relic", "hand"):
                x, y = copy.deepcopy((a, b))
                raw = y["frame"]["raw"]
                if change == "hp":
                    raw["player"]["hp"] -= 1
                elif change == "relic":
                    for obs in (x, y):
                        obs["frame"]["raw"]["player"]["relics"] = []
                elif change == "hand":
                    raw["hand"][0]["upgraded"] = True
                else:
                    raw[pile][-1][change] = dict(cost=2, keywords=["Retain"], stats={"damage":8}, id="OTHER")[change]
                api = Recorded(x, y, c)
                run(api, "chain 1 3")
                self.assertEqual(len(api.calls), 1, change)

    def test_basic_normal_reason(self):
        api = Fake()
        self.assertEqual(run(api, "seq 1 3 2"), "completed")
        self.assertEqual(api.calls, [0, 1, 0])
        api = Fake(lambda o: o["frame"].update(reason="waiting_for_action_queue"))
        run(api, "seq 1 2")
        self.assertEqual(api.calls, [0])

    def test_mod_card_target_shift_and_explicit_end(self):
        a, b, c = combat()
        api = Recorded(a, b, c, a)
        self.assertEqual(run(api, "chain 1 3?e=1,hp=40,t0=15,s0=0 end?b=5"), "completed")
        self.assertEqual(
            api.calls,
            [
                option("play_card", card_index=0, target_index=0)["command"],
                option("play_card", card_index=1)["command"],
                option("end_turn")["command"],
            ],
        )
        api = Recorded(a, b, c)
        self.assertEqual(run(api, "chain 1 3"), "completed")
        self.assertEqual(len(api.calls), 2)

    def test_guarded_power(self):
        a, b, c = combat()
        b["frame"]["raw"]["enemies"][0]["powers"] = [
            dict(id="POWER.VULNERABLE_POWER", amount=2, visible_amount=2)
        ]
        b["frame"]["raw"]["hand"][0]["preview_stats"] = {"damage": 6}
        for token, n in [("3", 1), ("3?t0.Vulnerable=2", 2), ("3?t0.Vulnerable=1", 1)]:
            api = Recorded(a, b, c)
            run(api, "chain 1 " + token)
            self.assertEqual(len(api.calls), n)

    def test_no_blind_continuation(self):
        for change in [
            lambda f: f.update(reason="not_supported"),
            lambda f: f.update(screen="CARD_SELECTION"),
            lambda f: f["raw"]["context"].update(round=2),
            lambda f: f["raw"]["hand"][1].update(id="CARD.OTHER"),
            lambda f: f["raw"]["hand"][1].update(cost=0),
            lambda f: f["raw"]["enemies"][0].update(hp=0),
            lambda f: f["raw"]["enemies"][0].update(intent_hidden=True),
            lambda f: f["raw"]["enemies"][0].update(id="replacement"),
            lambda f: f["raw"].update(draw_pile_count=1),
            lambda f: f["options"].clear(),
            lambda f: f["raw"]["player"].update(hp=39),
        ]:
            a, b, c = combat()
            change(b["frame"])
            api = Recorded(a, b, c)
            self.assertIn("1/2", run(api, "chain 1 3"))
            self.assertEqual(len(api.calls), 1)
        for key, value in [("session", "other"), ("revision", 1), ("ready", False)]:
            api = Recorded(*combat())
            api.frames[1]["control"][key] = value
            self.assertIn("1/2", run(api, "chain 1 3"))
        self.assertIn("pending", run(Recorded(*combat(), status="pending"), "chain 1 3"))
        self.assertIn("1/2", run(Recorded(*combat()), "chain 1 3?e=2"))

    def test_end_safety(self):
        for risk in ("lethal", "play", "panel", "energy"):
            a, b, c = combat()
            if risk == "play":
                c["frame"]["options"].append(option("play_card", card_index=0))
            for f in (a, b, c):
                r = f["frame"]["raw"]
                if risk == "panel":
                    r["combat_panels"] = [{"id": "test"}]
                if risk == "lethal":
                    r["player"]["hp"] = 13
                if risk == "energy":
                    r["context"]["energy"] += 1
            if risk == "energy":
                b["frame"]["raw"]["hand"][0]["can_play"] = True
            api = Recorded(a, b, c, a)
            self.assertIn("2/3", run(api, "chain 1 3 end"))
            self.assertEqual(len(api.calls), 2)

    def test_preflight(self):
        for text in ("1 1", "1 0", "1 end 3", "1 3?no=1", "1 3?e=0,e=1", "1 9", "1?hp=22 3", "1"):
            api = Recorded(*combat())
            with self.assertRaises(ValueError):
                run(api, "chain " + text)
            self.assertFalse(api.calls)
        with self.assertRaises(ValueError):
            run(Recorded(*combat()), "chain 1 3", True)

    def test_no_retry_after_timeout(self):
        class Uncertain(Recorded):
            def apply(self, obs, opt):
                super().apply(obs, opt)
                raise TimeoutError("simulated")

        api = Uncertain(*combat())
        cli = quick.Console(api)
        with redirect_stdout(io.StringIO()) as printed:
            cli.handle("brief")
            cli.handle("chain 1 3")
        self.assertIn("勿重发", printed.getvalue())
        self.assertEqual(len(api.calls), 1)

    def test_stale_chain(self):
        api = Recorded(*combat())
        cli = quick.Console(api)
        with redirect_stdout(io.StringIO()) as printed:
            cli.handle("brief")
            api.frames[0]["control"]["revision"] += 1
            cli.handle("chain 1 3")
        self.assertFalse(api.calls)
        self.assertIn("未提交", printed.getvalue())

    def test_console(self):
        api = Recorded(*combat())
        cli = quick.Console(api)
        with redirect_stdout(io.StringIO()) as printed:
            cli.handle("brief")
            cli.handle("look card h0 | piles")
            self.assertFalse(api.calls)
            cli.handle("chain 1 3")
        self.assertIn("挥砍", printed.getvalue())
        self.assertEqual(len(api.calls), 2)
        self.assertEqual(cli.stamp, step.key(api.get()))


def reward(*names):
    return screen(
        "REWARD",
        "navigation",
        [option("ui_claim_reward", reward_index=i) for i in range(len(names))]
        + [option("ui_proceed_rewards")],
        rewards=[dict(index=i, reward_type=n, description=n, claimable=True) for i, n in enumerate(names)],
    )


def selection():
    return screen(
        "CARD_SELECTION",
        "card_select",
        [option("select_cards", indices=str(i)) for i in range(3)],
        selection_context={"purpose": "combat_choice"},
        max_select=3,
        selected_count=0,
        cards=[dict(index=i, id="CARD." + v) for i, v in enumerate("ABA")],
    )


class Navigation(unittest.TestCase):
    def test_rest_optional_repeat_requires_explicit_exit(self):
        from chains import navigation
        f = screen("REST", "rest_site", [
            option("choose_option", option_index=0), option("ui_proceed")])
        with self.assertRaisesRegex(ValueError, "需要重新选择"):
            navigation(f["frame"], "next")
        self.assertEqual(step.resolve(f, step.key(f), "1")["command"]["action"], "ui_proceed")
        f["frame"]["options"].pop(0)
        self.assertEqual(navigation(f["frame"], "next"), "0")

    def test_upgrade_suffix_is_required(self):
        obs = screen("CARD_SELECTION", "card_select", [option("select_cards", indices="0")],
                     cards=[dict(name="挥砍+", id="CARD.SWING", upgraded=True)])
        with self.assertRaisesRegex(ValueError, "card:0:CARD.SWING"):
            step.resolve(obs, step.key(obs), "card:0:挥砍")
        self.assertEqual(step.resolve(obs, step.key(obs), "card:0:挥砍+"),
                         step.resolve(obs, step.key(obs), "card:0:CARD.SWING"))
    def test_multiple_gold_claims(self):
        first = reward("Gold", "Card", "Gold")
        second = reward("Card", "Gold")
        api = Recorded(first, second, reward("Card"), selection())
        self.assertEqual(run(api, "chain gold gold card"), "completed")
        self.assertEqual([a["args"]["reward_index"] for a in api.calls], [0, 1, 0])
        second["frame"]["raw"]["rewards"][1]["description"] = "changed"
        self.assertIn("奖励内容变化", run(Recorded(first, second), "chain gold gold"))
        for command in ("chain gold card", "chain gold gold gold", "chain gold potion gold"):
            api = Recorded(first)
            with self.assertRaises(ValueError):
                run(api, command)
            self.assertFalse(api.calls)
        first["frame"]["raw"]["rewards"][-1]["claimable"] = False
        with self.assertRaises(ValueError):
            run(Recorded(first), "chain gold gold")

    def test_reindex_reward(self):
        api = Recorded(
            reward("Gold", "Potion", "Card"), reward("Potion", "Card"), reward("Card"), selection()
        )
        self.assertEqual(run(api, "chain gold potion card"), "completed")
        self.assertEqual([a["args"]["reward_index"] for a in api.calls], [0, 0, 0])
        for changed in (reward("Card", "Card"), reward("Potion"), reward()):
            api = Recorded(reward("Gold", "Card"), changed)
            self.assertIn("1/2", run(api, "chain gold card"))
        api = Recorded(reward("Gold", "Potion"), reward("Potion"))
        api.frames[1]["frame"]["raw"]["rewards"][0]["description"] = "other"
        self.assertIn("1/2", run(api, "chain gold potion"))
        self.assertIn("1/2", run(Recorded(reward("Gold", "Potion"), reward("Potion")), "chain gold next"))

    def test_pass_single_remaining_card_after_skip_only(self):
        a = screen("CARD_SELECTION","card_reward",[option("select_card_reward",card_index=0),
                   option("skip_card_reward")], can_skip=True, player={"hp":10})
        b = reward("Card")
        b["frame"]["raw"].update(navigation_reward_type="Card", player={"hp":10})
        m = screen("MAP","map_select",[option("select_map_node",row=2,col=3)],
                   choices=[dict(row=2,col=3,type="Monster")])
        cmd = "chain 1 pass-card map:2:3:Monster"
        api = Recorded(a,b,m,selection())
        self.assertEqual(run(api,cmd),"completed")
        self.assertEqual([v["action"] for v in api.calls],
                         ["skip_card_reward","ui_proceed_rewards","select_map_node"])
        for change in (dict(player={"hp":11}), dict(blocked_potion="X"), dict(rewards=[]),
                       dict(rewards=reward("Card","Card")["frame"]["raw"]["rewards"]),
                       dict(rewards=reward("Potion")["frame"]["raw"]["rewards"])):
            wrong = copy.deepcopy(b)
            wrong["frame"]["raw"].update(change)
            api = Recorded(a,wrong,m,selection())
            run(api,cmd)
            self.assertEqual(len(api.calls),1)
        for invalid in ("chain 0 pass-card","chain 1 pass-card gold","chain next pass-card"):
            api = Recorded(a,b)
            with self.assertRaises(ValueError):
                run(api,invalid)
            self.assertFalse(api.calls)
        self.assertIn("仍有奖励",run(Recorded(a,b),"chain 1 next"))

    def test_map(self):
        m = screen(
            "MAP",
            "map_select",
            [option("select_map_node", row=2, col=3)],
            choices=[dict(row=2, col=3, type="RestSite", marked=False)],
        )
        picked = screen("CARD_SELECTION", "card_reward", [option("select_card_reward", card_index=2)])
        api = Recorded(picked, reward(), m, selection())
        self.assertEqual(run(api, "chain 0 next map:2:3:RestSite"), "completed")
        self.assertEqual(len(api.calls), 3)
        for token in ("map:2:2", "map:2:3:Elite", "map:2:3*"):
            self.assertIn("1/2", run(Recorded(reward(), m), "chain next " + token))
        for text in ("chain next 2", "chain gold skip", "chain gold gold", "chain card next"):
            with self.assertRaises(ValueError):
                run(Recorded(reward()), text)
        blocked = reward()
        blocked["frame"]["raw"]["blocked_potion"] = {"slot": 1}
        with self.assertRaises(ValueError):
            run(Recorded(blocked, m), "chain next map:2:3")

    def test_chest(self):
        def chest(action):
            return screen("CHEST", "navigation", [option(action)])

        api = Recorded(chest("ui_open_chest"), chest("ui_claim_chest_relic"), chest("ui_proceed"), reward())
        self.assertEqual(run(api, "chain open take next"), "completed")
        api = Recorded(chest("ui_open_chest"), selection())
        self.assertIn("1/2", run(api, "chain open take"))

    def test_multi(self):
        a = selection()
        b = copy.deepcopy(a)
        b["frame"]["raw"].update(selected_count=1, selected_indices=[2])
        c = copy.deepcopy(b)
        c["frame"]["raw"].update(selected_count=2, selected_indices=[2, 0], can_confirm=True)
        menus(c, option("confirm_selection"))
        api = Recorded(a, b, c, reward())
        self.assertEqual(run(api, "chain c2 c0 confirm"), "completed")
        b["frame"]["raw"]["cards"].reverse()
        self.assertIn("1/2", run(Recorded(a, b), "chain c2 c0"))
        b = copy.deepcopy(a)
        b["frame"]["raw"]["cards"].pop(0)
        for i, card in enumerate(b["frame"]["raw"]["cards"]):
            card["index"] = i
        b["frame"]["raw"]["selected_count"] = 1
        api = Recorded(a, b, c)
        self.assertEqual(run(api, "chain c0 c2"), "completed")
        self.assertEqual(api.calls[-1]["args"], {"indices": "1"})
