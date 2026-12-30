"""Offline protocol regressions. Uses no game, PID, endpoint or user saves."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import brief
import quick
import recap
import step


def option(action, **args):
    return dict(command=dict(action=action, args=args))


def state():
    card = dict(id="CARD.DEFEND_SILENT", name="防御", cost=1, rarity="Basic", stats={"block": 5}, can_play=True)
    raw = dict(context=dict(floor=42, round=1, act=3, ascension=10, energy=3,
                            bosses=[{"id":"First"}, {"id":"Second"}]),
               player=dict(hp=40, block=0, powers=[]), discard_pile=[], draw_pile_count=3,
               enemies=[dict(name="敌", hp=25, block=0, intents=[dict(type="Attack", damage=18, hits=3)])],
               hand=[dict(card, index=i) for i in range(3)])
    return dict(control=dict(session="test", revision=1, ready=True),
                frame=dict(screen="COMBAT", reason="decision_available", raw=raw, options=[option("end_turn")] +
                           [option("play_card", card_index=i) for i in range(3)]))


class Fake:
    def __init__(self, change=None, ack="completed"):
        self.current = state()
        self.calls = []
        self.change = change
        self.ack = ack

    def get(self, ready=True):
        return copy.deepcopy(self.current)

    def apply(self, obs, op):
        self.assert_current(obs)
        i = op["command"]["args"]["card_index"]
        self.calls.append(i)
        obs = self.current
        obs["control"]["revision"] += 1
        r = obs["frame"]["raw"]
        r["context"]["energy"] -= 1
        r["player"]["block"] += 5
        r["discard_pile"].append(dict(r["hand"].pop(i), can_play=False, index=len(self.calls)-1))
        for j, card in enumerate(r["hand"]):
            card["index"] = j
        obs["frame"]["options"].pop()
        if self.change:
            self.change(obs)
        return self.ack

    def assert_current(self, obs):
        assert self.current == obs


def capture(fn, *args):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        fn(*args)
    return buffer.getvalue()


class ConsoleTest(unittest.TestCase):
    def test_discard_source_separate_from_prompt(self):
        raw = dict(selection_context=dict(source_zone="discard", purpose="upgrade"), cards=[])
        self.assertIn("界面提示 upgrade 弃牌堆", capture(brief.candidates, raw, []))

    def test_command_stack_summary_requires_same_order(self):
        v = state()
        raw = v["frame"]["raw"]
        raw["commands"] = [dict(description="获得格挡"), dict(description="造成伤害")]
        prior = copy.deepcopy(raw)
        plays = {i: [] for i in range(len(raw["hand"]))}
        self.assertIn("命令堆同前（2条）", capture(brief.combat, v, plays, True, prior))
        self.assertIn("命令0 获得格挡", capture(brief.combat, v, plays, True, None))
        prior["commands"].reverse()
        self.assertIn("命令1 造成伤害", capture(brief.combat, v, plays, True, prior))

    def test_rest_picker_labels_and_disabled_actions(self):
        v = state()
        v["frame"].update(screen="REST_PICKER",
            options=[option("rest_picker", label="取消", choose=False),
                     option("rest_picker", label="甲", choose=True)],
            raw=dict(prompt=["选择一位"], buttons=[
                dict(label="确认", selected=False, disabled=True),
                dict(label="乙", selected=True, disabled=False)]))
        s = capture(brief.overview, v)
        for token in ("选择一位", "不可用 确认", "已选 乙", "0=取消", "1=选择 甲"):
            self.assertIn(token, s)

    def test_duplicate_combat_choices_in_ui_order(self):
        a = dict(id="CARD.TEST", name="选项", description="造成6点伤害。")
        b = dict(a, description="获得5点[gold]格挡[/gold]。")
        r = dict(selection_context=dict(purpose="combat_choice"), cards=[a, b])
        v = dict(frame=dict(raw=r))
        self.assertEqual(brief.duplicate_choice_text(v), {0:"造成6点伤害。", 1:"获得5点格挡。"})
        r["cards"] = [dict(a, description="")] + [b] * 7
        texts = brief.duplicate_choice_text(v)
        self.assertEqual((len(texts), texts[0], texts[7]), (8, "无牌文", "获得5点格挡。"))
        r["cards"] = [dict(a, description="")] * 3
        self.assertEqual(list(brief.duplicate_choice_text(v).values()), ["无牌文"] * 3)
        r["cards"] = [a] + [b] * 7
        r["cards"][0] = dict(a, description="长" * 480)
        self.assertEqual(brief.duplicate_choice_text(v), {})
        r["cards"][0] = dict(a, name="混合")
        self.assertEqual(brief.duplicate_choice_text(v), {})
        r["cards"] = [b, b]
        self.assertEqual(brief.duplicate_choice_text(v), {})
        v["card_text"] = {"c1": dict(id="CARD.TEST", source="label", text="选择一个目标")}
        self.assertIn("选择一个目标", brief.duplicate_choice_text(v)[1])
        r["selection_context"]["purpose"] = "upgrade"
        self.assertEqual(brief.duplicate_choice_text(v), {})

    def test_unlimited_picker(self):
        for lo, hi, label in [(0, 999999999, "任意张"), (1, 999999999, "至少1张"), (0, 3, "要求0~3")]:
            raw = dict(min_select=lo, max_select=hi, cards=[])
            self.assertIn(label, capture(brief.candidates, raw, []))
            self.assertEqual(raw["max_select"], hi)

    def test_picker_labels_follow_current_candidates(self):
        view = state()
        frame = view["frame"]
        # Legacy capture: the picker order differed from the combat order.
        frame.update(screen="TARGET_SELECTION", raw=dict(enemies=[
            dict(id="MONSTER.OVICOPTER", hp=33), dict(id="MONSTER.TOUGH_EGG", hp=22)]),
            options=[option("choose_target", target_index=1), option("choose_target", target_index=0),
                     option("cancel_target")])
        text = capture(brief.overview, view)
        self.assertIn("0=候选1 TOUGH_EGG 22血", text)
        self.assertIn("1=候选0 OVICOPTER 33血", text)
        self.assertIn("2=取消选目标", text)
        self.assertNotIn("确认所选目标", text)
        frame["options"].append(option("confirm_target"))
        self.assertIn("3=确认所选目标", capture(brief.overview, view))
        # A filtered picker can expose a single enemy from combat slot 1.
        frame["raw"]["enemies"] = [dict(id="MONSTER.QUEEN", hp=419, combat_index=1, block=20)]
        frame["options"].pop(0)
        for render in (brief.overview, brief.g.compact):
            self.assertIn("候选0 战斗位1 QUEEN 419血+20盾", capture(render, view))
        self.assertIn("目标信息缺失", brief.g.target_label(frame["raw"], -1))

    def test_shop_discard_uses_inventory_slot_not_stock_or_menu(self):
        view = state()
        frame = view["frame"]
        frame.update(screen="SHOP", raw=dict(cards=[], shop_potions_full=True,
            player=dict(potions=[dict(index=1, id="POTION.FIRE_POTION")]),
            potions=[dict(index=1, id="POTION.COLORLESS_POTION", is_stocked=True, cost=49)]),
            options=[option("discard_potion", potion_index=1), option("leave_room")])
        text = capture(brief.overview, view)
        self.assertIn("0=弃药1FIRE_POTION", text)
        self.assertIn("弃药不会自动购买", text)
        self.assertNotIn("=购药", text)
        frame["options"].pop(0)
        self.assertIn("当前不能弃药", capture(brief.overview, view))
        frame["raw"].pop("shop_potions_full")
        frame["raw"]["player"]["potions"] = []
        frame["options"].append(option("buy_potion", potion_index=1))
        text = capture(brief.overview, view)
        self.assertIn("1=购药1", text)
        self.assertNotIn("弃药", text)

    def test_seq(self):
        api = Fake()
        capture(quick.submit, api, api.get(), step.key(api.get()), "seq 1 3 2")
        self.assertEqual(api.calls, [0, 1, 0])

    def test_stop(self):
        for f in [lambda o: o["control"].update(session="other"),
                  lambda o: o["frame"].update(screen="CARD_SELECTION"),
                  lambda o: o["frame"]["raw"]["enemies"].clear(),
                  lambda o: o["frame"]["raw"]["hand"][0].update(cost=0),
                  lambda o: o["frame"]["raw"]["hand"].reverse(),
                  lambda o: o["frame"]["raw"].update(draw_pile_count=2),
                  lambda o: o["frame"]["raw"]["player"].update(hp=38),
                  lambda o: o["control"].update(ready=False),
                  lambda o: o["frame"]["options"].pop(), None]:
            api = Fake(f, "completed" if f else "pending")
            quick.submit(api, api.get(), step.key(api.get()), "seq 1 3")
            self.assertEqual(api.calls, [0])

    def test_no_auto_end_or_replay(self):
        api = Fake()
        cli = quick.Console(api)
        for token in ["seq 1 end", "seq 0 1", "seq 1 1", "seq 1 2 0", "0", "seq 1 42"]:
            with self.assertRaises(ValueError):
                quick.submit(api, api.get(), step.key(api.get()), token)
        capture(cli.handle, "brief")
        api.current["control"]["revision"] += 1
        self.assertIn("未提交", capture(cli.handle, "1"))
        self.assertFalse(api.calls)

    def test_stale_notice_distinguishes_changes_without_retry(self):
        api = Fake()
        cli = quick.Console(api)
        capture(cli.handle, "brief")
        api.current["control"]["revision"] += 1
        self.assertIn("公开字段相同", capture(cli.handle, "1"))
        api.current = copy.deepcopy(api.current)
        api.current["frame"]["raw"]["hand"][0]["preview_stats"] = {"block": 8}
        self.assertIn("手牌或预览", capture(cli.handle, "1"))
        self.assertFalse(api.calls)

    def test_named_play_never_treats_hand_slot_as_menu(self):
        api = Fake()
        f = api.current["frame"]
        f["raw"]["hand"][0].update(id="CARD.BLADE", name="君王之剑")
        strike = option("play_card", card_index=0, target_index=0)
        f["options"].append(strike)
        stamp = step.key(api.current)
        for bad in ("play:1:0:君王之剑", "play:0:1:君王之剑", "play:0:自:君王之剑",
                    "play:0:0:打击", "play:0:0:君王之剑+", "play:0:0:", "play:0::君王之剑"):
            with self.assertRaises(ValueError):
                step.resolve(api.current, stamp, bad)
        self.assertEqual(step.resolve(api.current, stamp, "play:0:0:CARD.BLADE"), strike)
        self.assertEqual(step.resolve(api.current, stamp, "play:2:-:防御"), f["options"][3])
        f["options"].append(option("play_card", card_index=0, target_index=-1))
        with self.assertRaises(ValueError):
            step.resolve(api.current, stamp, "play:0:0:君王之剑")
        self.assertEqual(step.resolve(api.current, step.key(api.current), "play:0:自:君王之剑"), f["options"][-1])
        cli = quick.Console(api)
        capture(cli.handle, "brief")
        capture(cli.handle, "play:0:0:君王之剑")
        self.assertEqual(api.calls, [0])

    def test_console_one_decision_per_observation(self):
        api = Fake()
        cli = quick.Console(api)
        self.assertIn("未提交", capture(cli.handle, "1"))
        self.assertNotIn("首次", capture(cli.handle, "card h0"))
        capture(cli.handle, "1")
        self.assertEqual(api.calls, [0])
        self.assertEqual(cli.stamp, step.key(api.current))
        self.assertEqual(step.resolve(api.current, cli.stamp, "end"), option("end_turn"))
        with self.assertRaises(ValueError):
            quick.submit(api, api.get(), cli.stamp, "seq 1 2", hide=True)
        self.assertEqual(api.calls, [0])

    def test_public(self):
        o = state()
        raw = o["frame"]["raw"]
        raw["hand"][0].update(shoot=True, affliction="AFFLICTION.BOUND", preview_stats={"damage": 89243})
        raw["fool"] = dict(available_arrows=0, arrow_slots=1, melodies=["Wah"], melody_count=1)
        raw["context"]["energy"] = 0
        raw["combat_panels"] = [dict(id="a", gauges=[dict(name="剩余", value=0)], buttons=[])]
        o["frame"]["options"].append(option("play_card", card_index=0, target_index=-1))
        s = capture(brief.overview, step.public_view(o))
        for text in ("First → Second", "18/3段", "无可用箭", "哇", "魂缚", "剩余 0", "→自", "仍可出"):
            self.assertIn(text, s)
        raw["enemies"][0].update(intent_hidden=True, current_move="secret")
        view = step.public_view(o)
        for query in ["full", "choices", "card h0", "power", "diagnose"]:
            rendered = capture(brief.inspect, view, query)
            for secret in ("89243", "secret", "Attack"):
                self.assertNotIn(secret, rendered)
        self.assertIn("未知", capture(brief.overview, view))
        self.assertEqual(raw["enemies"][0]["current_move"], "secret")

    def test_cards_view_is_read_only(self):
        o = state()
        close = option("close_cards_view")
        o["frame"].update(screen="CARDS_VIEW", raw=dict(decision="cards_view",
                          cards=[dict(id="CARD.NEW", name="新牌", index=0)]), options=[close])
        s = capture(brief.overview, o)
        self.assertIn("仅查看 c0新牌", s)
        self.assertIn("0=关闭卡牌预览", s)
        self.assertEqual(step.resolve(o, step.key(o), "0"), close)
        with self.assertRaises(ValueError):
            step.resolve(o, step.key(o), "card:0:CARD.NEW")
        o["frame"]["options"] = []
        self.assertNotIn("关闭卡牌预览", capture(brief.overview, o))

    def test_large_picker(self):
        o = state()
        o["frame"].update(screen="CARD_SELECTION",
                          raw=dict(cards=[dict(name="同名", id=f"CARD.{i}") for i in range(72)],
                                   selected_indices=[36], can_confirm=True),
                          options=[option("confirm_selection")] +
                                  [option("select_cards", indices=str(i)) for i in reversed(range(72))])
        s = capture(brief.overview, o)
        self.assertEqual(s.count("同名"), 72)
        self.assertIn("c36*", s)
        self.assertIn("c71同名", s)
        with self.assertRaises(ValueError):
            step.resolve(o, step.key(o), "1")
        self.assertEqual(step.resolve(o, step.key(o), "card:71:CARD.71"), o["frame"]["options"][1])

    def test_effect_menu_requires_explicit_current_option(self):
        o = state()
        frame = o["frame"]
        frame.update(screen="EFFECT_CHOICE", raw={"decision": "effect_choice"},
                     options=[option("choose_effect", index=i, text=label)
                              for i, label in enumerate(("给予2层虚弱", "给予2层易伤", "跳过"))])
        self.assertEqual(brief.menu(frame)[2], "0=给予2层虚弱 1=给予2层易伤 2=跳过")
        self.assertEqual(step.resolve(o, step.key(o), "1"), frame["options"][1])
        old = step.key(o)
        frame["options"].reverse()
        o["control"]["revision"] += 1
        with self.assertRaises(ValueError):
            step.resolve(o, old, "1")

    def test_mark_before_first_action(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(ValueError):
                capture(recap.annotate, "mark tech 模式恢复", state(), root)
            (root / "session.json").write_text(json.dumps(dict(profile="a", character="T", seed="x")))
            capture(recap.annotate, "mark tech 模式恢复", state(), root)
            self.assertEqual(recap.notes(root)["marks"][0]["after"], 0)
            self.assertIn("首步前 tech 模式恢复", capture(recap.resume, state(), root))
            path = root / "manual-trajectory.jsonl"
            self.assertFalse(path.exists())
            path.touch()
            capture(recap.annotate, "mark pause 核对", state(), root)
            self.assertIn("首步前 pause 核对", capture(recap.report, root))

    def test_notes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            session = root / "session.json"
            session.write_text(json.dumps(dict(profile="a", character="T", seed="x")))
            path = root / "manual-trajectory.jsonl"
            line = json.dumps(dict(status="pending", screen="MAP", action={"action":"choose_option"}))
            path.write_text(line + "\n")
            capture(recap.annotate, "note 留药", state(), root)
            capture(recap.annotate, "mark sl 重试", state(), root)
            self.assertIn("L1 后", capture(recap.resume, state(), root))
            self.assertIn("末次操作前", capture(recap.resume, None, root))
            self.assertIn("待核实", capture(recap.report, root))
            self.assertEqual(path.read_text(), line + "\n")
            play = dict(status="pending", raw=dict(hand=[dict(name="挥砍", upgraded=True)]),
                        action=dict(action="play_card", args=dict(card_index=0)))
            path.write_text(line + "\n" + (json.dumps(play) + "\n") * 2)
            self.assertIn("待核实 挥砍+ L2 L3", capture(recap.report, root, True))
            self.assertIn("含重打） 0 另有待核实 2", capture(recap.report, root))
            session.write_text(json.dumps(dict(profile="b", character="T", seed="x")))
            self.assertNotIn("plan", recap.notes(root))

    def test_native_summary(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "session.json").write_text(json.dumps(dict(character="T", seed="s", profile="p")))
            doc = dict(seed="s", players=[dict(character="CHARACTER.T")], win=False,
                       ascension=10, was_abandoned=False, map_point_history=[[
                         dict(rooms=[dict(room_type="monster")], player_stats=[dict(damage_taken=0)]),
                         dict(rooms=[dict(room_type="event"), dict(room_type="elite")],
                              player_stats=[dict(damage_taken=0)])]])
            (root / "result.run").write_text(json.dumps(doc))
            self.assertIn("确认无伤 1 伤害无法单列 1", capture(recap.report, root))
            doc["seed"] = "not-this-run"
            (root / "result.run").write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                capture(recap.report, root)


if __name__ == "__main__":
    unittest.main()
