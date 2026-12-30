"""Offline checks for compact rendering. No connection to the game."""
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_quick import state, Fake, capture, option, brief, quick, step


class CompactTest(unittest.TestCase):
    def test_numbered_upgrade_round_trips(self):
        obs = state()
        f = obs["frame"]
        f["screen"] = "CARD_SELECTION"
        f["raw"]["cards"] = [dict(name="示例牌+1", upgraded=True, cost=1)]
        f["options"] = [option("select_cards", indices="0")]
        self.assertEqual(brief.item(f["raw"]["cards"][0]), "示例牌+1@1")
        self.assertEqual(step.resolve(obs, step.key(obs), "card:0:示例牌+1"), f["options"][0])

    def test_relic_selection_shows_effects_and_only_explicit_skip(self):
        obs = state()
        f = obs["frame"]
        f.update(screen="RELIC_SELECTION", options=[option("choose_relic", option_index=0)],
                 raw=dict(decision="relic_selection", context=dict(act=3, floor=5),
                          options=[dict(index=0, title="示例", description="获得[gold]力量[/gold]。")]))
        text = capture(lambda: brief.overview(obs, dense=True))
        self.assertIn("示例 获得力量。", text)
        self.assertNotIn("skip_relic", text)
        self.assertEqual(step.resolve(obs, step.key(obs), "0")["command"]["action"], "choose_relic")
        old = step.key(obs)
        f["options"].append(option("skip_relic"))
        with self.assertRaises(ValueError):
            step.resolve(obs, old, "0")
        self.assertIn("1=skip_relic", capture(lambda: brief.overview(obs, dense=True)))

    def test_bundle_views_number_across_rows_but_never_reuse_hidden_cards(self):
        obs = state()
        frame = obs["frame"]
        cards = [dict(id=f"CARD.{i}", index=0, name=name, cost=1, description="抽牌。")
                 for i, name in enumerate(["甲", "乙", "丙"])]
        frame.update(screen="CARD_BUNDLE", options=[option("preview_bundle", bundle_index=i) for i in range(2)])
        raw = frame["raw"]
        raw.update(decision="card_bundle", bundles=[dict(index=0, cards=cards[:2]), dict(index=1, cards=cards[2:])])
        text = capture(lambda: brief.overview(obs, dense=True, reward_text=True))
        self.assertIn("包1 c2 丙", text)
        self.assertIn("preview_bundle", text)
        self.assertIn("丙", capture(brief.inspect, obs, "card c2"))
        raw["bundles"] = []
        frame["options"] = [option("confirm_bundle"), option("cancel_bundle")]
        with self.assertRaises(ValueError):
            brief.inspect(obs, "card c0")
        raw["bundle_preview"] = cards[2:]
        text = capture(lambda: brief.overview(obs, dense=True))
        self.assertIn("预览 c0丙", text)
        self.assertNotIn("甲", text)
        self.assertIn("cancel_bundle", text)
        self.assertIn("丙", capture(brief.inspect, obs, "detail c0"))

    def test_power_tips_are_bound_to_unit_slot_and_id(self):
        obs = state()
        raw = obs["frame"]["raw"]
        power = dict(id="POWER.SHARED", amount=1, visible_amount=20)
        raw["player"]["powers"] = [power]
        raw["enemies"] = [dict(powers=[power], intents=[dict(type="Attack")])]
        obs["card_text"] = {
            f"power.{owner}.0": dict(id=power["id"], title="计数", text=desc, source="tooltip")
            for owner, desc in [(-1, "我方效果"), (0, "敌方效果")]}
        text = capture(brief.inspect, obs, "power 计数")
        self.assertIn("自 SHARED 20 (amount=1) 计数 我方效果", text)
        self.assertIn("0 SHARED 20 (amount=1) 计数 敌方效果", text)
        obs["card_text"]["power.0.0"]["id"] = "POWER.OTHER"
        self.assertNotIn("敌方效果", capture(brief.inspect, obs, "power"))
        self.assertNotIn("我方效果", capture(brief.inspect, step.public_view(obs, True), "power"))

    def test_tooltips_use_real_slots_and_ids(self):
        obs = state()
        player = obs["frame"]["raw"]["player"]
        player.update(potions=[dict(id="POTION.EXAMPLE", name="EXAMPLE", index=2, can_use=True)],
                      relics=[dict(id="RELIC.TEST", name="TEST", counter=1, vars={"Rate":30})])
        obs["card_text"] = {
            "p2": dict(id="POTION.EXAMPLE", title="示例药水", text="获得[gold]力量[/gold]。", source="tooltip"),
            "r0": dict(id="RELIC.TEST", title="示例遗物", text="在下一轮抽牌。", source="tooltip")}
        text = capture(brief.inspect, obs, "card p2 r0")
        self.assertIn("示例药水 获得力量。", text)
        self.assertIn("示例遗物 在下一轮抽牌。", text)
        self.assertIn("can_use", text)
        self.assertIn("counter", text)
        self.assertNotIn("Rate", text)
        self.assertIn('"Rate":30', capture(brief.inspect, obs, "detail r0"))
        with self.assertRaises(ValueError):
            brief.inspect(obs, "card p0")
        obs["card_text"]["p2"]["id"] = "POTION.OTHER"
        self.assertNotIn("示例药水", capture(brief.inspect, obs, "card p2"))

    def test_public_rows_keep_sources_and_slots(self):
        cards = [dict(name="打击", cost=1, source_zone=z) for z in ("Hand", "Draw")]
        raw = dict(cards=cards, selected_indices=[0], selection_context=dict(source_zone="rows"))
        line = capture(brief.candidates, raw, {1})
        self.assertIn("c0*手·打击@1 c1抽·打击@1!", line)

    def test_merchant_throw_must_be_explicit(self):
        f = dict(screen="SHOP", raw=dict(decision="navigation"),
                 options=[option("ui_proceed"), option("throw_at_merchant", potion_index=1)])
        self.assertIn("1=向商人投掷药槽1", brief.menu(f)[2])
        with self.assertRaises(ValueError):
            brief.chains.navigation(f, "next")

    def test_native_text_is_supplemental(self):
        obs = state()
        card = obs["frame"]["raw"]["hand"][0]
        card.update(description="获得{Block:diff()}格挡。", preview_stats={"block": 7},
                    preview_by_target=[dict(enemy_index=0, stats={"block":7})])
        stamp = step.key(obs)
        icon = "[img]res://images/packed/sprite_fonts/purple_energy_icon.png[/img]"
        entry = dict(id=card["id"], source="label",
                     text="[center]获得[color=#ab7342]7[/color]点格挡。[gold]额外[/gold]" + icon * 2 + "[/center]")
        obs["card_text"] = {"h0": entry}
        view = step.public_view(obs)
        shown = capture(brief.inspect, view, "card h0")
        self.assertIn("界面 获得7点格挡。额外⚡⚡", shown)
        self.assertNotIn("res://", shown)
        self.assertIn('预览=目标0{"block":7}', shown)
        self.assertNotIn('基础{"block":5}', shown)
        self.assertIn('"stats":{"block":5}', capture(brief.inspect, view, "detail h0"))
        self.assertIn("{Block:diff()}", capture(brief.inspect, view, "detail h0"))
        self.assertNotIn("界面", capture(brief.inspect, view, "card h1"))
        self.assertEqual(stamp, step.key(obs))
        for asset in ("ui/energy/text_icon.png", "energy_text.svg", "text_energy.png"):
            entry.update(text="[img]res://test/" + asset + "[/img]")
            self.assertIn("界面 ⚡", capture(brief.inspect, view, "card h0"))
        entry.update(source="pile", text="选[img=14]res://custom/rune.png[/img]或[按住]。")
        self.assertIn("牌面 选[图:rune]或[按住]。", capture(brief.inspect, view, "card h0"))
        for invalid in (dict(id="OTHER"), dict(source="invalid"), dict(text=None),
                        dict(text="[center][/center]"), dict(text="CARD.FOO.description")):
            view["card_text"] = {"h0": dict(entry, **invalid)}
            self.assertIn("获得5格挡", capture(brief.inspect, view, "card h0"))

    def test_unused_mode_values_only_in_detail(self):
        obs = state()
        card = obs["frame"]["raw"]["hand"][0]
        card.update(stats={"block":16, "artifact":2}, keywords=["12345","Retain"])
        row = dict(id=card["id"], source="label", text="随机消耗1张状态牌。")
        obs["card_text"] = {"h0": row}
        shown = capture(brief.inspect, obs, "card h0")
        self.assertIn("随机消耗1张状态牌", shown)
        self.assertIn("Retain", shown)
        self.assertNotIn("artifact", shown)
        self.assertNotIn("12345", shown)
        detail = capture(brief.inspect, obs, "detail h0")
        self.assertIn('"artifact":2', detail)
        self.assertIn("12345", detail)
        row["text"] = "未解析{Block}"
        self.assertIn('"block":16', capture(brief.inspect, obs, "card h0"))

    def test_hidden_intent_drops_supplement(self):
        obs = state()
        obs["card_text"] = {"h0": {"source":"label", "text":"private"}}
        self.assertNotIn("card_text", step.public_view(obs, True))
        for changes in (dict(intent_hidden=True), dict(intents=[]), dict(intents=[dict(type="Unknown")])):
            redacted = copy.deepcopy(obs)
            redacted["frame"]["raw"]["enemies"][0].update(changes)
            self.assertNotIn("card_text", step.public_view(redacted))
            self.assertIn("card_text", redacted)

    def test_query_uses_one_observation(self):
        for command in ["power", "power 力量", "look power"]:
            api = Fake()
            api.get_for_read = Mock(return_value=api.current)
            capture(quick.Console(api).handle, command)
            api.get_for_read.assert_called_once_with(command)
        api = Fake()
        api.get_for_read = Mock(return_value=api.current)
        api.get = Mock(wraps=api.get)
        command = "look card h0 | detail h2"
        capture(quick.Console(api).handle, command)
        api.get_for_read.assert_called_once_with(command)
        api.get.assert_not_called()
        capture(quick.Console(api, hide=True).handle, command)
        self.assertEqual(api.get_for_read.call_count, 1)
        api.get.assert_called_once_with(ready=True)

    def test_slots(self):
        self.assertEqual(brief.slots([], 2), "[-]")
        self.assertEqual(brief.slots(["2"], 2), "=")
        self.assertEqual(brief.slots(["1→自"], 1), "=→自")
        self.assertEqual(brief.slots(["3→0"], 1), "[3→0]")
        self.assertEqual(brief.slots(["5→0", "6→1", "7→2"]), "[5-7→0-2]")
        for tokens in (["3→自", "4→0", "5→1"], ["2→1", "3→3", "4→4"],
                       ["0→1", "1→0", "2→2"], ["0→1", "2→2", "3→3"]):
            self.assertEqual(brief.slots(tokens), "["+",".join(tokens)+"]")

    def test_scry_keeps_holes_and_indices(self):
        opts=[option("scry",x=x,y=y) for x,y in [(0,2),(0,3),(0,6),(1,2),(1,3),(1,4)]]
        frame=dict(screen="SPHERE",options=opts,raw=dict(left=2,size="(8,8)",tool="Big"))
        self.assertIn("工具Big 剩2",brief.header(frame))
        frame["raw"]["context"] = dict(act=2, floor=5, ascension=10, room_type="Event")
        for dense in (False, True):
            header = brief.header(frame, dense=dense, lean=dense)
            self.assertIn("A2 F5 SPHERE (8,8) 工具Big 剩2", header)
            self.assertNotIn("HP", header)
        for query in ("deck", "relics"):
            self.assertIn("未提供", capture(brief.inspect, dict(frame=frame), query))
        self.assertEqual(brief.menu(frame)[2].splitlines()[-1],"0-1=0,2-3 2=0,6 3-5=1,2-4")
        for extra in (option("finish_sphere"),option("scry",x=0,y=1,cost=1),
                      option("scry",x=True,y=1)):
            self.assertIsNone(brief.scry_menu(opts+[extra]))
        frame.update(options=[option("finish_sphere")])
        frame["raw"]["left"] = 0
        self.assertIn("剩0", brief.header(frame))
        self.assertEqual(brief.menu(frame)[2],"0=finish_sphere")

    def test_dot_does_not_fetch_or_submit(self):
        api = Fake(None,"completed")
        api.get = Mock(wraps=api.get)
        with (patch.dict(sys.modules, {"play":api}), patch.object(sys,"argv",["quick","--loop"]),
              patch("builtins.input",side_effect=[".",".","1",".","quit"])):
            lines = capture(quick.main).splitlines()
        self.assertEqual(api.get.call_count, 3)
        self.assertEqual(len(api.calls),1)
        self.assertEqual([s for s in lines if s in ("·","§")],["§","·","·","§","·"])

    def test_dot_cannot_reauthorize_changed_frame(self):
        api = Fake(None,"completed")
        def commands():
            api.current["control"]["revision"] += 1
            yield "."
            yield "1"
            yield "quit"
        with (patch.dict(sys.modules, {"play":api}), patch.object(sys,"argv",["quick","--loop"]),
              patch("builtins.input",side_effect=commands())):
            self.assertIn("未提交",capture(quick.main))
        self.assertEqual(api.calls,[])

    def test_fill_only_unambiguous_stats(self):
        data = dict(stats=dict(damage=10,block=0,extra=3),preview_stats=dict(damage=14))
        before = copy.deepcopy(data)
        text, rest = brief.fill_numbers("造成{Damage}伤害，{Block}格挡，再打{Damage}。",data)
        self.assertEqual(text,"造成10伤害，0格挡，再打10。")
        self.assertEqual(rest,dict(stats=dict(extra=3),preview_stats=dict(damage=14)))
        self.assertEqual(data,before)
        for pattern in ("{Damage:choose(2):两次|{Damage}}","{Damage:energyIcons()}",
                        "{{Damage}}","{Block}{Damage}","{HitCount}","2{Damage}","{Damage}7"):
            self.assertEqual(brief.fill_numbers(pattern,data),(pattern,data))
        for stats in (dict(damage=3,Damage=5),dict(damage=True),dict(damage=-1)):
            sample = dict(stats=stats)
            self.assertEqual(brief.fill_numbers("{Damage}",sample),("{Damage}",sample))

    def test_drinks(self):
        obs = state()
        frame = obs["frame"]
        frame["raw"]["player"]["potions"] = [dict(index=2, name="火药"), dict(index=0, name="B")]
        frame["options"].extend([option("use_potion", potion_index=2, target_index=1),
                                 option("use_potion", potion_index=1, target_index=0)])
        initial = copy.deepcopy(obs)
        s = capture(lambda: brief.overview(obs, dense=True))
        self.assertIn("2火药[4→1] 0B[-]", s)
        self.assertIn("5=喝1→0", s)
        self.assertNotIn("4=喝", s)
        self.assertIn("4=喝2→1", capture(brief.overview, obs))
        self.assertEqual(obs, initial)

    def test_shop_tips_are_stock_bound_and_separate_from_inventory(self):
        obs = state()
        frame = obs["frame"]
        frame["screen"] = "SHOP"
        r = frame["raw"]
        r.update(decision="shop", relics=[dict(index=2, id="RELIC.SALE", cost=115, is_stocked=True)],
                 potions=[dict(index=0, id="POTION.SHOP", cost=24, is_stocked=True)])
        r["player"]["potions"] = [dict(index=0, id="POTION.OWNED")]
        obs["card_text"] = {slot: dict(id=mid, text=title, source="tooltip")
                            for slot, mid, title in [("sr2", "RELIC.SALE", "遗物说明"),
                                ("sp0", "POTION.SHOP", "药水说明"), ("p0", "POTION.OWNED", "自带药")]}
        text = capture(brief.inspect, obs, "card sr02 sp0")
        for s in ["遗物说明", "药水说明", "115", "24"]:
            self.assertIn(s, text)
        self.assertNotIn("自带药", text)
        self.assertIn("自带药", capture(brief.inspect, obs, "card p0"))
        obs["card_text"]["sr2"]["id"] = "RELIC.OTHER"
        self.assertNotIn("遗物说明", capture(brief.inspect, obs, "card sr2"))
        r["relics"][0]["is_stocked"] = False
        with self.assertRaises(ValueError):
            brief.inspect(obs, "card sr2")
        frame["screen"] = "COMBAT"
        with self.assertRaises(ValueError):
            brief.inspect(obs, "card sp0")

    def test_shop_menus_are_not_inventory_slots(self):
        obs = state()
        frame = obs["frame"]
        card = dict(index=5, name="剑", card_cost=1, cost=40, on_sale=True,
                    is_stocked=True, description="剑的说明")
        frame.update(screen="SHOP",raw=dict(cards=[dict(card,index=2,is_stocked=False),card],
                     player=dict(potions=[dict(index=3,name="旧药")]),
                     potions=[dict(index=1,name="火药",cost=35,is_stocked=True)],
                     shop_potions_full=True),
                     options=[option("discard_potion",potion_index=3),option("buy_card",card_index=5),
                              option("leave_room")])
        text = capture(lambda:brief.overview(obs,dense=True))
        for key in ("购牌 5剑@1$40*[1]","购药 1火药$35[-]","0=弃药3旧药","药槽已满","2=leave_room"):
            self.assertIn(key,text)
        self.assertIn("剑的说明",capture(brief.inspect,obs,"card c5"))
        with self.assertRaises(ValueError):
            brief.inspect(obs,"card c2")
        frame["options"][0] = option("buy_potion",potion_index=1)
        self.assertIsNone(brief.shop_menus(frame))
        frame["raw"]["shop_potions_full"] = False
        self.assertIn("购药 1火药$35[0]",capture(lambda:brief.overview(obs,dense=True)))
        self.assertIn("0=购药1",capture(brief.overview,obs))
        for extra in (option("buy_card",card_index=5),option("buy_relic",relic_index=6),
                      option("buy_card",card_index=5,variant=3)):
            self.assertIsNone(brief.shop_menus(dict(frame,options=frame["options"]+[extra])))

    def test_card_reward(self):
        frame = state()["frame"]
        frame.update(screen="CARD_SELECTION", raw=dict(decision="card_reward", can_skip=True,
                     cards=[dict(name="同名", cost=1)]*2, alternatives=[dict(label="跳过")]),
                     options=[option("select_card_reward",card_index=i) for i in range(2)]
                             +[option("skip_card_reward")])
        self.assertEqual(brief.reward_choices(frame),"0=c0同名@1 1=c1同名@1 2=跳过")
        frame["raw"]["cards"] = [dict(c,description=f"说明{i}") for i,c in enumerate(frame["raw"]["cards"])]
        def read(enabled):
            return capture(lambda:brief.overview(dict(frame=frame,control=dict(ready=True)),
                                                dense=True,reward_text=enabled))
        self.assertNotIn("说明0",read(False))
        for s in ("0=c0 同名@1 说明0", "1=c1 同名@1 说明1", "2=跳过"):
            self.assertIn(s,read(True))
        frame["raw"]["cards"][0].update(id="CARD.EXAMPLE", description="造成{Damage}点伤害。",
                                        stats={"damage": 6}, enchantment="ENCHANTMENT.GLAM", enchantment_amount=1)
        row = dict(id="CARD.EXAMPLE", text="[center]造成6点伤害。\n[gold]重放[/gold]1。[/center]", source="label")
        obs = dict(frame=frame,control=dict(ready=True),card_text=dict(c0=row))
        for dense in (True, False):
            display = capture(lambda:brief.overview(obs, dense=dense, reward_text=True))
            self.assertIn("0=c0 同名@1附GLAM1 界面 造成6点伤害。 重放1。", display)
            self.assertNotIn("基础{", display)
            self.assertIn("1=c1 同名@1 说明1", display)
        frame["options"][:2] = reversed(frame["options"][:2])
        self.assertIsNone(brief.reward_choices(frame))
        self.assertNotIn("说明1",read(True))
        frame["options"][:2] = reversed(frame["options"][:2])
        frame["raw"]["alternatives"].append(dict(label="替代"))
        self.assertIsNone(brief.reward_choices(frame))

    def test_reroll_reward_preserves_numbers_and_labels(self):
        obs = state()
        frame = obs["frame"]
        extra = option("choose_reward_alternative", alternative_index=1, label="重掷")
        frame.update(screen="CARD_SELECTION", raw=dict(decision="card_reward", can_skip=True,
                     cards=[dict(id="CARD.A", name="示例", cost=1, description="保留。")],
                     alternatives=[dict(index=0,label="跳过"),dict(index=1,label="重掷")]),
                     options=[option("select_card_reward",card_index=0),option("skip_card_reward"),extra])
        text = capture(lambda: brief.overview(obs, dense=True, reward_text=True))
        self.assertIn("0=c0 示例@1 保留。",text)
        self.assertIn("1=跳过 2=重掷",text)
        for bad in [dict(label="不同"),dict(alternative_index=0),dict(extra=True)]:
            extra["command"]["args"] = dict({"alternative_index":1,"label":"重掷"}, **bad)
            self.assertIsNone(brief.reward_choices(frame))

    def test_event_animation_tags_keep_visible_text(self):
        self.assertEqual(brief.event_body(dict(event_text="[sine][jitter]正文[/jitter][/sine][未知]")), "正文[未知]")

    def test_current_event_text(self):
        obs = state()
        raw = dict(decision="event_choice", event_name="TALK", event_text="[gold]正文[/gold]"+"字"*260+"末尾",
                   options=[dict(index=0,title="继续",description="")])
        obs["frame"].update(screen="EVENT",raw=raw,options=[option("choose_option",option_index=0)])
        text = capture(brief.overview,obs)
        self.assertIn("正文",text)
        self.assertIn("event 读全文",text)
        self.assertNotIn("末尾",text)
        self.assertIn("末尾",capture(brief.inspect,obs,"event"))
        raw["options"][0].update(description="明确选项")
        self.assertNotIn("正文",capture(brief.overview,obs))
        raw.pop("event_text")
        self.assertIn("无事件正文",capture(brief.inspect,obs,"event"))
        raw["event_text"] = "NEOW.pages.INITIAL.description"
        raw["options"][0].update(description="")
        self.assertNotIn("NEOW.pages",capture(brief.overview,obs))
        self.assertIn("无事件正文",capture(brief.inspect,obs,"event"))

    def test_public_intents_and_hp(self):
        o = state()
        e = o["frame"]["raw"]["enemies"][0]
        e.update(intent_hidden=True, current_move="secret")
        text = capture(lambda: brief.overview(step.public_view(o), dense=True))
        self.assertIn("25+0 未知", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("18/3", text)

    def make_console(self, change=None, ack="completed"):
        api = Fake(change, ack)
        raw = api.current["frame"]["raw"]
        raw["player"].update(id="CHARACTER.X", powers=[
            dict(id="POWER.LONG_POWER_NAME", amount=7, visible_amount=1)])
        cli = quick.Console(api)
        self.assertIn("First → Second", capture(cli.handle,"brief"))
        return cli

    def test_changed_layers(self):
        for key, val in [("amount",8), ("visible_amount",2)]:
            cli = self.make_console(lambda o:o["frame"]["raw"]["player"]["powers"][0].update({key:val}))
            text = capture(cli.handle,"1")
            self.assertNotIn("状态同前",text)
            self.assertIn("2 (amount=7)" if val==2 else "1 (amount=8)", text)

    def test_full_recovery_and_turn(self):
        cli = self.make_console()
        self.assertIn("状态同前",capture(cli.handle,"1"))
        full = capture(cli.handle,"brief")
        self.assertIn("LONG_POWER_NAME1 (amount=7)",full)
        self.assertIn("First → Second",full)
        for update in (dict(round=2), dict(bosses=[dict(id="First")]),
                       dict(floor=43),dict(bosses=[dict(id="New"),dict(id="Second")])):
            cli = self.make_console(lambda o:o["frame"]["raw"]["context"].update(update))
            text = capture(cli.handle,"1")
            self.assertIn("LONG_POWER_NAME1",text)
            if "bosses" in update:
                self.assertIn("New → Second" if len(update["bosses"])==2 else "首领信息不完整",text)

    def test_runtime_card_and_detail(self):
        obs = state()
        fixed = dict(id="hit", base_value=2, source="fixed", offset=0, explicit=True, upgradable=True)
        spec = dict(opcode="attack", schema_version=1, target="all",
                    values=[fixed, dict(fixed, id="limit", explicit=False),
                            dict(fixed, source="scale", offset=-1)], condition={"hp":4})
        card = dict(id="CARD.TEST", name="剑", description="造成两次伤害", stats={"hit":2},
                    runtime_specs=[spec], affliction="失衡")
        obs["frame"]["raw"]["cards"] = [card]
        full = capture(brief.inspect, obs, "detail c0")
        short = capture(brief.inspect, obs, "card c0")
        for key in ("造成两次伤害", "失衡", "hit", "detail c0"):
            self.assertIn(key, short)
        self.assertNotIn("opcode", short)
        self.assertIn(brief.compact(spec), full)
        for text in ("cards.TEST.description", ""):
            card.update(description=text)
            short = capture(brief.inspect, obs, "card c0")
            for key in ("CARD.TEST", "attack", "hit=2↑", "limit=2↑(隐式)", '"hp":4',
                        '"offset":-1', "detail c0"):
                self.assertIn(key, short)
        self.assertIn(brief.compact(spec), capture(brief.inspect, obs, "detail c0"))

    def test_unknown_specs_keep_raw_fields(self):
        for specs in ([{"opcode":"other","schema_version":2,"flags":["b"*300]}], "legacy", [3]):
            self.assertIn(brief.compact(specs), brief.concise_details(dict(runtime_specs=specs)))

    def test_pending(self):
        cli = self.make_console(ack="pending")
        text = capture(cli.handle,"1")
        self.assertIn("勿重发",text)
        self.assertIn("LONG_POWER_NAME1",text)
        self.assertIn("First → Second",text)

    def test_changed_identity(self):
        unit = dict(id="UNIT.ONE",powers=[dict(id="POWER.TEST_LONG_STATE",amount=4)])
        self.assertNotEqual(brief.buffs(unit,dict(unit,id="UNIT.TWO"),True),"状态同前")
        self.assertIn("力1",brief.buffs(dict(powers=[dict(id="POWER.STRENGTH_POWER", amount=1)]),dense=True))
        self.assertIn("STRENGTH1",brief.buffs(dict(powers=[dict(id="POWER.OTHER", name="STRENGTH_POWER",amount=1)]),dense=True))

    def test_numeric_power_names(self):
        unit = dict(powers=[dict(id="POWER.MOD_STANCE0_POWER",amount=8,visible_amount=2),
                            dict(id="POWER.MOD_BONUS",name="状态12",amount=0)])
        for dense in (True, False):
            self.assertEqual(brief.buffs(unit,dense=dense),"MOD_STANCE0×2 (amount=8) 状态12×0")
