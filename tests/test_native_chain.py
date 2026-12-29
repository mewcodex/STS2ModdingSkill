"""Guarded, explicit, same-turn continuation without guessing a future hand."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_chains import combat, Recorded, run


def debuff(kind="vulnerable", inc=2, old=0):
    a, b, c = combat()
    r, s = (x["frame"]["raw"] for x in (a, b))
    for card in (r["hand"][0], s["discard_pile"][-1]):
        card.update(target_type="AnyEnemy")
        card["stats"][kind+"power"] = inc
    def power(amount):
        return dict(id=f"POWER.{kind.upper()}_POWER", amount=amount, visible_amount=amount)
    if old:
        r["enemies"][0]["powers"] = [power(old)]
    s["enemies"][0]["powers"] = [power(old+inc)]
    if kind == "weak":
        s["enemies"][0]["intents"][0]["damage"] = 12
    elif kind == "vulnerable":
        for card, d in ((r["hand"][1],6),(s["hand"][0],9)):
            card.update(preview_by_target=[dict(enemy_index=0,stats=dict(damage=d))])
    return a,b,c


class TestNativeChain(unittest.TestCase):
    def test_signed_powers_only(self):
        for key,side in (("p.Dexterity","player"), ("t0.Strength","enemies")):
            for expected in ("-1","-2","0","off"):
                a,b,c = combat()
                target = b["frame"]["raw"][side]
                target = target[0] if side=="enemies" else target
                target["powers"] = [dict(id="POWER."+key.split(".")[1].upper()+"_POWER",
                                         visible_amount=-1,amount=-1)]
                api = Recorded(a,b,c)
                run(api,"chain 1 3?"+key+"="+expected)
                self.assertEqual(len(api.calls),2 if expected=="-1" else 1)
        for invalid in ("e=-1","hp=-1","b=-1","out=-1","t0=-1","s0=-1","p.Dexterity=-0"):
            api = Recorded(*combat())
            with self.assertRaises(ValueError):
                run(api,"chain 1 3?"+invalid)
            self.assertEqual(len(api.calls),0)

    def test_pile_notes_never_enable_continuation(self):
        for change, note in ((dict(cost=4),"实际4费"), (dict(upgraded=True),"已升级"),
                             (dict(cost=4,id="CARD.OTHER"),""), (dict(cost=4, stats={}),"")):
            first,after,last = combat()
            first["frame"]["raw"]["hand"][0].update(upgraded=False)
            card = after["frame"]["raw"]["discard_pile"][-1]
            card.update(upgraded=False)
            card.update(change)
            api = Recorded(first,after,last)
            text = run(api,"chain 1 3")
            self.assertEqual(len(api.calls),1)
            self.assertIn("弃牌堆",text)
            if note:
                self.assertIn("挥砍",text)
                self.assertIn(note,text)
            else:
                self.assertNotIn("实际",text)

    def test_printed_debuff(self):
        for kind in ("weak","vulnerable","poison"):
            for old in (0,1):
                api = Recorded(*debuff(kind,old=old))
                self.assertEqual(run(api,"chain 1 3"),"completed")
                self.assertEqual(len(api.calls),2)

    def test_poison_checks_exact_visible_increment(self):
        for update in (dict(amount=4),dict(visible_amount=3),dict(id="POWER.MOD_POISON_POWER")):
            a,b,c=debuff("poison",inc=3,old=2)
            b["frame"]["raw"]["enemies"][0]["powers"][0].update(update)
            api=Recorded(a,b,c)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls),1)
        api=Recorded(*debuff("poison",inc=3,old=2))
        run(api,"chain 1 3?t0.Poison=3")
        self.assertEqual(len(api.calls),1)

    def test_guards_override(self):
        for cmd in ("chain 1 3?t0.Vulnerable=1", "chain 1 3?e=0", "chain 1 3?t0=10"):
            api = Recorded(*debuff())
            run(api,cmd)
            self.assertEqual(len(api.calls),1)

    def test_unexpected_debuff_or_preview(self):
        for change in [
            lambda s:s["enemies"][0]["powers"][0].update(amount=1),
            lambda s:s["enemies"][0]["powers"][0].update(visible_amount=4),
            lambda s:s["enemies"][0]["powers"].append(dict(id="POWER.STRENGTH_POWER",amount=1)),
            lambda s:s["enemies"][0]["intents"][0].update(damage=20),
            lambda s:s["enemies"][0].update(hp=0),
            lambda s:s["hand"][0]["preview_by_target"][0]["stats"].update(block=12),
            lambda s:s["hand"][0]["preview_by_target"][0].update(enemy_index=1),
            lambda s:s["hand"].append(dict(s["hand"][0])),
        ]:
            frames=debuff()
            change(frames[1]["frame"]["raw"])
            api=Recorded(*frames)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls),1)

    def test_weak_no_intent_swap(self):
        for change in [dict(type="Buff"),dict(damage=22),dict(hits=4)]:
            frames=debuff("weak")
            frames[1]["frame"]["raw"]["enemies"][0]["intents"][0].update(change)
            api=Recorded(*frames)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls),1)

    def test_star_cost(self):
        for after in (0,1,2):
            a,b,c=combat()
            r,s=a["frame"]["raw"],b["frame"]["raw"]
            r["context"]["stars"]=3
            s["context"]["stars"]=after
            r["hand"][0]["star_cost"]=s["discard_pile"][-1]["star_cost"]=2
            api=Recorded(a,b,c)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls),2 if after==1 else 1)

    def test_explicit_star_total(self):
        for guard, after, count in [("", 3, 1), ("?stars=3", 3, 2), ("?stars=2", 3, 1),
                                    ("?stars=1", True, 1), ("?stars=2", None, 1)]:
            a,b,c=combat()
            a["frame"]["raw"]["context"]["stars"]=1
            b["frame"]["raw"]["context"]["stars"]=after
            api=Recorded(a,b,c)
            run(api,"chain 1 3"+guard)
            self.assertEqual(len(api.calls),count)

    def test_no_guessing_stars(self):
        for change in (dict(star_cost=2),dict(star_costs_x=True),dict(star_cost=-1),dict(shoot=True)):
            a,b,c=combat()
            a["frame"]["raw"]["context"]["stars"]=1
            a["frame"]["raw"]["hand"][0].update(change)
            api=Recorded(a,b,c)
            with self.assertRaises(ValueError):
                run(api,"chain 1 3")
            self.assertEqual(api.calls,[])
