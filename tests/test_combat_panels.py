"""Public combat buttons only. Menu numbers must always refer to this screen."""
from copy import deepcopy
import unittest

from test_chains import menus, option, run
from test_continuations import play, selected
from test_flow import Script, fight, raw
from test_quick import capture, quick, step


def panel(obs, active=True, name="extra", value=2):
    obs["control"]["combat"] = "one"
    panel = dict(id=name, gauges=[dict(id="meter",name="充能",value=value,maximum=4)],
                 buttons=[dict(id="aim", name="指定", description="造成[gold]两点[/gold]伤害",
                               targeted=True, ready=active),
                          dict(id="wait", name="等待", description="保留", targeted=False, ready=False)])
    raw(obs).setdefault("combat_panels", []).append(panel)
    if active:
        obs["frame"]["options"].extend(option("panel_action", panel=name, button="aim", target_index=i)
                                        for i in (-1,0))
    return panel


class Panels(unittest.TestCase):
    def test_fresh_menu_and_descriptions_even_on_pending(self):
        for lean in (False, True):
            a,b,c = fight()
            panel(a)
            panel(b, value=0)
            panel(c)["buttons"][0]["description"] = "改成三点"
            api = Script(a,b,c,pending=(1,2))
            con = quick.Console(api, lean=lean)
            full = capture(con.interact, "brief")
            self.assertIn("造成两点伤害",full)
            self.assertNotIn("[gold]", full)
            s = capture(con.interact, "4")
            for shown in ("pending", "勿重发", "充能0/4", "指定[2→自,3→0]", "不可用 等待"):
                self.assertIn(shown,s)
            self.assertNotIn("造成两点伤害",s)
            self.assertEqual(len(api.calls),1)
            s = capture(con.interact, "3")
            for shown in ("pending", "充能2/4", "指定[1→自,2→0]", "改成三点", "E0仍有面板动作"):
                self.assertIn(shown,s)
            self.assertEqual([x["args"]["target_index"] for x in api.calls],[-1,0])
            self.assertIn("改成三点",capture(con.interact,"brief"))
            self.assertIn("等待 不可用 保留",capture(con.interact,"resources"))
            self.assertEqual(len(api.calls),2)

    def test_first_activation_and_other_panels(self):
        a,b,_ = fight()
        panel(a, active=False)
        panel(b)
        panel(b, name="second")
        api = Script(a,b)
        _, out = play(api,True,"1")
        for s in ("extra 充能", "second 充能", "指定[2→自,3→0]", "指定[4→自,5→0]", "造成两点伤害"):
            self.assertIn(s, out)
        self.assertEqual(len(api.calls),1)

    def test_no_loss_on_ambiguous_menu(self):
        for case in ("unreadable","missing","extra","no_target","duplicate","different"):
            a,b,_ = fight()
            p = panel(b)
            if case=="unreadable": p["unavailable"]=True
            if case=="missing": p["buttons"][1].pop("ready")
            if case=="extra": b["frame"]["options"][-1]["command"]["args"]["other"]=4
            if case=="no_target": p["buttons"][0]["targeted"]=False
            if case=="duplicate": p["buttons"][1]["id"]="aim"
            if case=="different": p["buttons"][0]["ready"]=False
            self.assertIsNone(step.panel_index(b["frame"]),case)
            _, out = play(Script(a,b), True, "1")
            self.assertIn("2=extra/aim→自 3=extra/aim→0", out, case)

    def test_explicit_end_only_with_unchanged_inactive_panel(self):
        for cmd,expected in (("f 1 3 e",3),("f 1 e!",2),("f 1 e",1),("chain 1 end!",1)):
            a,b,c = fight()
            for obs in (a,b,c): panel(obs, active=False)
            api = Script(a,b,c,a)
            out = run(api,cmd)
            self.assertEqual(len(api.calls),expected,(cmd,out))
            if expected > 1: self.assertEqual(api.calls[-1]["action"],"end_turn")
        for case in ("active","new","gone","unknown","missing","change","ready","option","commands","lethal"):
            for cmd in ("f 1 3 e","f 1 3 e!"):
                a,b,c = fight()
                for obs in (a,b,c): panel(obs, active=case=="active")
                if case=="new": raw(a).pop("combat_panels")
                if case=="gone": raw(c).pop("combat_panels")
                if case=="unknown":
                    for obs in (a,b,c): raw(obs)["combat_panels"]=[dict(id="extra",unavailable=True)]
                if case in ("missing","ready"):
                    for obs in (a,b,c):
                        button=raw(obs)["combat_panels"][0]["buttons"][0]
                        if case=="missing": button.pop("ready")
                        else: button["ready"]=True
                if case=="change": raw(b)["combat_panels"][0]["gauges"][0]["value"]=1
                if case=="option": c["frame"]["options"].append(option("panel_action",panel="extra",button="wait"))
                if case=="commands": raw(c)["commands_unavailable"]=True
                if case=="lethal":
                    for obs in (a,b,c): raw(obs)["player"]["hp"]=1
                api=Script(a,b,c,a)
                out=run(api,cmd)
                self.assertEqual(len(api.calls),2,(case,cmd,out))

    def test_explicit_picked_after_button(self):
        for lean in (False,True):
            for case in ("valid","other_combat","new_combat","invalid","same_id","changed","pending_pick"):
                a,p,b,last = selected()
                # A panel click, unlike a card play, leaves all original hand slots present.
                panel(a)
                raw(b)["hand"].insert(0,deepcopy(raw(a)["hand"][0]))
                for i,card in enumerate(raw(b)["hand"]): card["index"]=i
                menus(b,option("play_card",card_index=3,target_index=0),option("end_turn"))
                p["control"]["combat"] = b["control"]["combat"] = "one"
                if case=="other_combat": p["control"]["combat"]="two"
                if case=="new_combat": b["control"]["combat"]="two"
                if case=="invalid": raw(a)["combat_panels"][0]["unavailable"]=True
                if case=="same_id": raw(a)["hand"][0]["id"]="CARD.NEW"
                if case=="changed": raw(b)["hand"][0]["upgraded"]=False
                api=Script(a,p,b,last,pending=(1,2) if case=="pending_pick" else (1,))
                _, text=play(api,lean,"4","f c0 picked@0")
                expected = 3 if case=="valid" else 2 if case in ("changed","pending_pick","new_combat") else 1
                self.assertEqual(len(api.calls), expected, (case,text))
                self.assertEqual(api.calls[0]["action"],"panel_action")
                if case=="valid":
                    self.assertEqual(api.calls[-1]["args"],dict(card_index=3,target_index=0))
