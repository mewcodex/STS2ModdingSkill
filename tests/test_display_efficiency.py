"""Dense single-player display must remain unambiguous at every decision."""

import copy
import unittest

from test_quick import brief, capture, Fake, option, quick, state, step


class DisplayEfficiency(unittest.TestCase):
    def test_x_hint_refreshes_on_zero_and_never_hides_the_menu(self):
        a = state()
        hand = a["frame"]["raw"]["hand"]
        hand[0].update(costs_x=True)
        view = step.public_view(a)
        old = copy.deepcopy(view["frame"]["raw"])
        def display():
            return capture(lambda: brief.overview(view,dense=True,previous=old))
        s = display()
        self.assertIn("@X[1]",s)
        self.assertNotIn("X末牌", s)
        view["frame"]["raw"]["context"]["energy"] = 0
        self.assertIn("X=0单发",display())
        self.assertIn("X末牌", capture(brief.overview,view))

    def test_potion_names_never_reuse_old_slot_numbers_or_targets(self):
        obs = state()
        frame = obs["frame"]
        player = frame["raw"]["player"]
        player["potions"] = [
            dict(index=2, id="POTION.FAIRY_IN_A_BOTTLE", name="FAIRY_IN_A_BOTTLE"),
            dict(index=0, id="POTION.VULNERABLE_POTION", name="VULNERABLE_POTION"),
        ]
        previous = copy.deepcopy(frame["raw"])
        frame["options"] = [
            option("use_potion", potion_index=0, target_index=1),
            option("play_card", card_index=0),
            option("use_potion", potion_index=0, target_index=0),
        ]

        def display():
            return capture(lambda: brief.overview(obs, short=True, dense=True, previous=previous))

        self.assertIn("药同前 2[-] 0[0→1,2→0]", display())
        self.assertIn("FAIRY_IN_A_BOTTLE", capture(brief.overview, obs))
        player["hp"] -= 1
        self.assertIn("FAIRY_IN_A_BOTTLE", display())
        player["hp"] += 1
        player["potions"].reverse()
        self.assertNotIn("药同前", display())
        player["potions"].reverse()
        player["potions"][0]["can_use"] = False
        self.assertNotIn("药同前", display())

    def test_same_turn_single_enemy_never_hides_hp_intent_or_a_new_unit(self):
        obs = state()
        raw = obs["frame"]["raw"]
        enemy = raw["enemies"][0]
        enemy.pop("name")
        enemy.update(id="MONSTER.LONG_NAME")
        before = copy.deepcopy(raw)

        def dense():
            return capture(
                lambda: brief.overview(step.public_view(obs), short=True, dense=True, previous=before)
            )

        enemy.update(hp=17, block=3)
        self.assertIn("敌0 17+3 18/3段", dense())
        self.assertIn("0LONG_NAME", capture(brief.overview, obs))
        enemy.update(intent_hidden=True, current_move="DO_NOT_REVEAL")
        short = dense()
        self.assertIn("17+3 未知", short)
        self.assertNotIn("DO_NOT_REVEAL", short)
        self.assertNotIn("18/3段", short)
        enemy["id"] = "MONSTER.OTHER_FORM"
        self.assertIn("0OTHER_FORM", dense())
        raw["enemies"].append(dict(enemy))
        self.assertIn("1OTHER_FORM", dense())

    def test_duplicate_powers_keep_order_and_both_values(self):
        shared = "SOME_MOD_POWER_"
        effects = [
            dict(id="POWER." + shared + name, amount=n, visible_amount=1)
            for name, n in (("HIT", 18), ("BLOCK", 1), ("HIT", 24))
        ]
        text = brief.buffs(dict(powers=effects), dense=True)
        self.assertEqual(text, shared + "[HIT1 (amount=18) BLOCK1 HIT1 (amount=24)]")
        self.assertEqual(brief.buffs(dict(powers=effects)).count(shared), 3)
        effects[1]["name"] = "named"
        self.assertNotIn("[", brief.buffs(dict(powers=effects), dense=True))

    def test_repeat_enchantment_is_local_to_one_line_and_keeps_amount(self):
        cards = [
            dict(
                name="剑", cost=i, enchantment="ENCHANTMENT.SOME_LONG_ENCHANTMENT_NAME", enchantment_amount=i
            )
            for i in (1, 2)
        ]
        original = copy.deepcopy(cards)
        self.assertEqual(
            list(brief.card_items(cards, True)), ["剑@1附SOME_LONG_ENCHANTMENT_NAME1", "剑@2附同2"]
        )
        self.assertEqual(cards, original)
        self.assertNotIn("附同", " ".join(brief.card_items(cards[1:], True)))
        cards.append(dict(cards[0], enchantment="ENCHANTMENT.OTHER"))
        self.assertNotIn("附同", " ".join(brief.card_items(cards, True)))

    def test_picker_ranges_preserve_indices_and_selectability(self):
        cards = [dict(id="CARD.X", name="防御", cost=1, index=i) for i in range(6)]
        raw = dict(cards=cards, selection_context=dict(source_zone="deck"))

        def show():
            return capture(lambda: brief.candidates(raw, {0, 1, 2, 3, 5}, dense=True))

        self.assertIn("c0~3防御@1! c4防御@1 c5防御@1!", show())
        self.assertIn("c1防御@1!", capture(brief.candidates, raw, set(range(6))))
        raw["selected_indices"] = [1]
        self.assertIn("c0防御@1! c1*防御@1! c2~3防御@1!", show())
        cards[3]["description"] = "不同效果"
        self.assertNotRegex(show(), r"c\d+~")
        cards[3].pop("description")
        self.assertNotRegex(
            capture(brief.candidates, raw, set(range(4)), True, None, {"c3": dict(text="不同")}), r"c\d+~"
        )
        raw["selection_context"]["source_zone"] = "hand"
        self.assertNotRegex(show(), r"c\d+~")

    def test_applying_dense_display_does_not_change_selections_or_the_stamp(self):
        obs = state()
        raw = dict(
            cards=[dict(index=i, id="CARD.X", name="甲", cost=1) for i in range(4)],
            selection_context=dict(source_zone="deck"),
        )
        obs["frame"].update(
            screen="CARD_SELECTION",
            raw=raw,
            options=[option("select_cards", indices=str(i)) for i in range(4)],
        )
        stamp = step.key(obs)
        self.assertIn("c0~3", capture(lambda: brief.overview(obs, dense=True)))
        self.assertEqual(step.key(obs), stamp)
        for i in range(4):
            self.assertEqual(step.resolve(obs, stamp, f"card:{i}:甲"), obs["frame"]["options"][i])

    def test_short_power_prefixes_keep_order_and_distinct_amounts(self):
        unit = dict(powers=[dict(id="POWER.AB_POWER_FIRST_POWER", amount=2),
                            dict(id="POWER.AB_POWER_SECOND_POWER", amount=4, visible_amount=0),
                            dict(id="POWER.STRENGTH_POWER", amount=1),
                            dict(id="POWER.AB_POWER_FIRST_POWER", amount=3)])
        self.assertEqual(brief.buffs(unit,dense=True),
                         "AB_POWER_[FIRST2 SECOND0 (amount=4)] 力1 AB_POWER_FIRST3")
        self.assertIn("AB_POWER_FIRST2 AB_POWER_SECOND0",brief.buffs(unit))

    def test_pending_choice_not_automatically_confirmed(self):
        def pick(obs):
            obs["frame"]["screen"] = "CARD_SELECTION"
            r = obs["frame"]["raw"]
            r.update(
                decision="card_select",
                selection_context=dict(in_combat=True, source_zone="hand"),
                cards=[dict(id="CARD.X", index=0, name="乙", cost=1)],
            )
            obs["frame"]["options"] = [option("select_cards", indices="0")]

        api = Fake(pick, "pending")
        console = quick.Console(api)
        capture(console.handle, "brief")
        text = capture(console.handle, "1")
        self.assertIn("pending", text)
        self.assertIn("勿重发", text)
        self.assertIn("c0乙@1!", text)
        self.assertNotIn("First → Second", text)
        self.assertIn("First → Second", capture(console.handle, "brief"))
        self.assertEqual(api.calls, [0])  # Menu 1 is hand slot 0 in this frame.

    def test_partial_chains_or_changed_rooms_restore_the_full_title(self):
        old = ("session", "COMBAT", 3, 2, 80, 50, "fight-a", "First → Second")
        room = (old[0], "CARD_SELECTION", *old[2:])
        raw = {"selection_context": {"in_combat": True}}
        self.assertTrue(quick.ready_picker(old, room, raw, "已提交2/2 pending decision_available"))
        self.assertFalse(quick.ready_picker(old, room, raw, "已提交1/2 pending decision_available"))
        self.assertFalse(quick.ready_picker(old, room, {}, "pending"))
        for slot in (0, 2, 3, 4, 5, 6, 7):
            newer = list(room)
            newer[slot] = "changed"
            self.assertFalse(quick.ready_picker(old, tuple(newer), raw, "pending"))

    def test_new_combat_on_the_same_floor_restores_names(self):
        api = Fake(lambda obs: obs["control"].update(combat="fight-b"))
        api.current["control"].update(combat="fight-a")
        raw = api.current["frame"]["raw"]
        raw["player"]["potions"] = [dict(index=2, id="POTION.FAIRY_IN_A_BOTTLE")]
        enemy = raw["enemies"][0]
        del enemy["name"]
        enemy["id"] = "MONSTER.LONG_NAME"
        console = quick.Console(api)
        capture(console.handle, "brief")
        text = capture(console.handle, "1")
        for name in ("FAIRY_IN_A_BOTTLE", "LONG_NAME", "First → Second"):
            self.assertIn(name, text)
        self.assertEqual(api.calls, [0])

    def test_shoot_marker_stays_visible_and_detail_preserves_the_field(self):
        v = state()
        v["frame"]["raw"]["hand"][0].update(shoot=True, description="射击一次。")
        compact = capture(brief.inspect, v, "card h0")
        self.assertIn("↗", compact)
        self.assertNotIn('"shoot":true', compact)
        self.assertIn('"shoot":true', capture(brief.inspect, v, "detail h0"))

    def test_ranges_keep_gaps_and_full_warnings_are_unchanged(self):
        obs = state()
        raw = obs["frame"]["raw"]
        raw["context"]["energy"] = 0
        for i in (0, 2):
            raw["hand"][i]["affliction"] = "AFFLICTION.BOUND"
        full = " ".join(step.hand_effects(obs))
        dense = " ".join(step.hand_effects(obs, dense=True))
        self.assertIn("AFFLICTION.BOUND hand[0, 2]", full)
        self.assertIn("BOUND h0,2", dense)
        self.assertIn("魂缚", dense)
        self.assertIn("h0-2", dense)
        self.assertEqual(len(list(step.hand_effects(obs))), len(list(step.hand_effects(obs, dense=True))))

    def test_draw_labels_do_not_infer_upgrade_or_order_from_other_zones(self):
        b = "CARD.EXTREMELY_LONG_NAMESPACE_CARD_B"
        raw = dict(
            draw_pile_public=[dict(id=b), dict(id="CARD.A"), dict(id=b)],
            player=dict(deck=[dict(id="CARD.A", name="甲+", upgraded=True), dict(id=b, name="乙")]),
        )
        self.assertEqual(brief.draw_labels(raw), "甲 乙×2")
        raw["draw_pile_public"].sort(key=lambda c: c["id"])
        raw["hand"] = [dict(id="CARD.A", name="另一张")]
        self.assertEqual(brief.draw_labels(raw), "A 乙×2")
        raw["hand"] = [dict(id="CARD.A", name="乙")]
        self.assertIsNone(brief.draw_labels(raw))
        raw["draw_pile_public"][0]["upgraded"] = True
        self.assertIsNone(brief.draw_labels(raw))

    def test_equal_integer_previews_merge_but_fractional_ones_stay_distinct(self):
        data = dict(
            preview_stats={"damage": 12.0},
            preview_by_target=[
                dict(enemy_index=0, stats={"damage": 12}),
                dict(enemy_index=1, stats={"damage": 12.25}),
            ],
        )
        line = brief.concise_details(data)
        self.assertIn('预览=目标0{"damage":12}', line)
        self.assertIn('目标1{"damage":12.25}', line)
