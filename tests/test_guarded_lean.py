"""Offline, deliberately malformed transitions are never submitted twice."""
import copy
import unittest
from test_chains import Recorded, combat, run, screen, option
from test_quick import quick, step, brief, capture


class Guards(unittest.TestCase):
    def test_cost_binds_to_original_slot(self):
        a,b,c = combat()
        b["frame"]["raw"]["hand"][1]["cost"] = 0
        for suffix, n in [("?h2.cost=0",2),("?h1.cost=0",1),("?h2.cost=1",1),("",1)]:
            api = Recorded(a,b,c)
            run(api, "chain 1 3"+suffix)
            self.assertEqual(len(api.calls), n, suffix)
        for cmd in ("chain 1 3?h0.cost=0","chain 1 3?h4.cost=1","chain 1?h1.cost=1 3",
                    "chain 1 3?h1.cost=2,h1.cost=0","chain 1 3?h1.cost=-1"):
            api = Recorded(a,b,c)
            with self.assertRaises(ValueError):
                run(api,cmd)
            self.assertFalse(api.calls)
        a["frame"]["raw"]["hand"][2]["costs_x"] = True
        with self.assertRaises(ValueError):
            run(Recorded(a,b,c),"chain 1 3?h2.cost=0")

    def test_extra_damage(self):
        for changes, n in ((dict(hp=11),2),(dict(hp=10),1),(dict(hp=0),1),
                           (dict(hp=11,id="OTHER"),1),(dict(hp=11,intents=[]),1),
                           (dict(hp=11,block=1),1)):
            a,b,c = combat()
            b["frame"]["raw"]["enemies"][0].update(changes)
            api=Recorded(a,b,c)
            run(api,"chain 1 3?rng=4")
            self.assertEqual(len(api.calls),n)
        for cmd in ("chain 1 3?rng=0","chain 1 3?t0=12,rng=4","chain 1 end!?rng=4","chain 1?rng=4 3"):
            api=Recorded(*combat())
            with self.assertRaises(ValueError):
                run(api,cmd)
            self.assertFalse(api.calls)

    def test_untouched_only(self):
        for slot,key,n in [(0,"block",2),(1,"block",1),(0,"hitcount",1),(0,"other",1)]:
            a,b,c=combat()
            a["frame"]["raw"]["hand"][slot+1]["preview_stats"] = {key:5}
            b["frame"]["raw"]["hand"][slot]["preview_stats"] = {key:7}
            api=Recorded(a,b,c)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls),n)
        self.assertEqual(quick.chains.remaining_slots(4,[(dict(card_index=i),{}) for i in [2,0,1]]),{0,2,3})
        for field in ("enemy_index","id","cost"):
            a,b,c = combat()
            x,y = a["frame"]["raw"]["hand"][1], b["frame"]["raw"]["hand"][0]
            x["preview_by_target"]=[dict(enemy_index=0,stats=dict(block=5))]
            y["preview_by_target"]=[dict(enemy_index=0,stats=dict(block=6))]
            if field=="enemy_index":
                y["preview_by_target"][0][field]=1
            else:
                y[field]=42
            api=Recorded(a,b,c)
            run(api,"chain 1 3")
            self.assertEqual(len(api.calls),1)

    def test_end_damage_and_hidden_hits(self):
        for cid in step.END_DAMAGE:
            a,b,c=combat()
            for r,i in ((a,1),(b,0)):
                r["frame"]["raw"]["hand"][i].update(id=cid, stats={"damage":3})
            api=Recorded(a,b,c)
            run(api,"chain 1 end!")
            self.assertEqual(len(api.calls),1)
        a,b,c=combat()
        raw=a["frame"]["raw"]
        raw["hand"][0]["affliction"]="AFFLICTION.TAINTED"
        raw["enemies"][0]["powers"]=[dict(id="POWER.VITAL_SPARK_POWER",amount=3)]
        for item in raw["hand"][1:]:
            item.update(id="CARD.INFECTION",stats={"damage":3})
        for hide in (True,False):
            text=" ".join(step.hand_effects(step.public_view(a,hide)))
            self.assertIn("感染面值 3+3=6",text)
            self.assertEqual("约+9" in text,not hide)


class ShortScreens(unittest.TestCase):
    def test_names_and_queries(self):
        for literal in (False,True):
            name = "打击 >> piles" if literal else "打击"
            x=screen("CARD_SELECTION","card_select",[option("select_cards",indices="0")],
                     cards=[dict(index=0,name=name,id="CARD.STRIKE")])
            api=Recorded(x,combat()[0])
            con=quick.Console(api)
            capture(con.handle,"brief")
            output=capture(con.handle,"card:0:打击 >> piles")
            self.assertEqual("discard_pile" in output,not literal)
            self.assertEqual(len(api.calls),1)
        api=Recorded(*combat())
        con=quick.Console(api)
        capture(con.handle,"brief")
        with self.assertRaises(ValueError):
            capture(con.handle,"play:0:0:挥砍 >> end")
        self.assertFalse(api.calls)
        self.assertIn("discard_pile",capture(con.handle,"play:0:0:挥砍 >> piles"))

    def test_variant_and_repeat(self):
        aliases={}
        c=dict(index=0,id="A",name="特别长的名字",cost=1)
        label=brief.item(c,True)
        self.assertIn("#1:",brief.short_card(c,label,aliases))
        self.assertEqual(brief.short_card(dict(c,index=1),label,aliases),"#1@1")
        self.assertIn("#2:",brief.short_card(dict(c,id="B"),label,aliases))
        cards=[dict(c,index=i) for i in range(10)]
        a=screen("CARD_SELECTION","card_select",[option("select_cards",indices="0")],
                 selection_context=dict(purpose="combat_choice"), cards=cards)
        b=copy.deepcopy(a)
        b["frame"]["raw"].update(selected_indices=[0],selected_count=1)
        b["frame"]["options"]=[option("select_cards",indices=str(i)) for i in (0,2,4)]
        for change in (True,False):
            after=copy.deepcopy(b)
            if change:
                after["frame"]["raw"]["cards"][5]["id"]="NEW"
            api=Recorded(a,after)
            con=quick.Console(api,lean=True)
            capture(con.handle,"brief")
            output=capture(con.handle,"card:0:特别长的名字")
            self.assertEqual("可点 c0,2,4" in output,not change)
            self.assertNotIn("顺序与牌面同前",capture(con.handle,"brief"))
