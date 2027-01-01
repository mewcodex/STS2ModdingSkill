"""In-memory frames and private fixture logs, never an active client."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_flow import fight, raw, Script, menus, option
from test_quick import capture, quick, step

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"STS2-ActRelay"))
import relay
import watch


def retained():
    a, b, _ = fight()
    raw(a)["hand"][0].update(target_type="AnyEnemy")
    a["control"].update(combat="battle", retained_from=1)
    p = deepcopy(a)
    p["control"].pop("retained_from")
    p["frame"]["screen"] = "CARD_SELECTION"
    r = raw(p)
    params = dict(min_select=1,max_select=1,can_skip=False)
    r.update(cards=[dict(c,can_play=False) for c in r.pop("hand")],decision="card_select",
             selection_context=dict(purpose="combat_choice",in_combat=True,provenance="gui_selector",
                                    source_zone="hand",complete_hand=True,**params),selected_count=0,**params)
    menus(p, *(option("select_cards", indices=str(i)) for i in range(3)))
    return p,a,b


class Efficiency(unittest.TestCase):
    def test_same_hand_and_target(self):
        for lean in (True,False):
            api = Script(*retained())
            con = quick.Console(api, lean=lean)
            text = capture(con.interact, "brief")
            self.assertIn("18/3段", text)
            self.assertIn("stay", text)
            out = capture(con.interact, "f c0 stay0@0")
            self.assertEqual([x["action"] for x in api.calls], ["select_cards","play_card"],out)
            self.assertEqual(api.calls[-1]["args"],dict(card_index=0,target_index=0))

    def test_keyword_change_is_explicit(self):
        for marker,expected in (("+key",2),("+other",1),("",1)):
            p,a,b = retained()
            raw(a)["hand"][0]["keywords"]=["key"]
            api=Script(p,a,b)
            con=quick.Console(api)
            capture(con.interact,"brief")
            capture(con.interact,f"f c0{marker} stay0@0")
            self.assertEqual(len(api.calls),expected)
        api=Script(p,a,b)
        con=quick.Console(api)
        capture(con.interact,"brief")
        self.assertIn("新增关键词 key", capture(con.interact,"f c0"))

    def test_x_cost_and_candidate_reading(self):
        for marker,expected in (("?e=2",2),("?e=1",1),("",0)):
            p,a,b=retained()
            for card in (raw(p)["cards"][0],raw(a)["hand"][0]):
                card.update(target_type="RandomEnemy",costs_x=True,cost=0)
            menus(a,option("play_card",card_index=0),option("end_turn"))
            api=Script(p,a,b)
            con=quick.Console(api,lean=True)
            capture(con.interact,"brief")
            text=capture(con.interact,"f c0 stay0"+marker)
            self.assertEqual(len(api.calls),expected,text)

    def test_single_card_reward(self):
        p,a,_=retained()
        raw(p)["decision"]="card_reward"
        menus(p,option("skip_card_reward"),option("select_card_reward",card_index=0))
        api=Script(p,a)
        con=quick.Console(api)
        capture(con.interact,"brief")
        capture(con.interact,"f c0")
        self.assertEqual(api.calls[0]["action"],"select_card_reward")

    def test_stay_guard(self):
        for case in ("missing","other","combat","changed","fee","intent","draw","target","masked","partial","unknown"):
            p,a,b = retained()
            if case=="missing": a["control"].pop("retained_from")
            if case=="other": a["control"]["retained_from"]=5
            if case=="combat": a["control"]["combat"]="next"
            if case=="changed": raw(a)["hand"][1]["id"]="OTHER"
            if case=="fee": raw(a)["hand"][0]["cost"]=0
            if case=="intent": raw(a)["enemies"][0]["intents"][0]["damage"]=45
            if case=="draw": raw(a)["hand"].append(dict(raw(a)["hand"][0],index=3))
            if case=="target": raw(a)["enemies"][0]["instance_id"]="new"
            if case=="partial": raw(p)["selection_context"]["complete_hand"]=False
            if case=="unknown": raw(p)["enemies"][0]["intents"]=[dict(type="未知")]
            api = Script(p,a,b)
            con = quick.Console(api,hide=case=="masked")
            text = capture(con.interact, "brief")
            if case=="masked": self.assertNotIn("18/3段",text)
            capture(con.interact,"f c0 stay0@0")
            self.assertEqual(len(api.calls),0 if case in ("masked","partial","unknown") else 1,case)

    def test_one_step_and_help(self):
        for lean in (True,False):
            p,a,b = retained()
            api = Script(p,a,b)
            con = quick.Console(api,lean=lean)
            capture(con.interact,"brief")
            for cmd in ("help", "help pick", "help f","help reward","help all","c0"):
                self.assertTrue(capture(con.interact,cmd))
            self.assertLess(len(capture(con.interact,"help")),len(quick.HELP)//4)
            self.assertEqual(api.calls,[])
            capture(con.interact,"f c0")
            capture(con.interact,"f 1")
            self.assertEqual(len(api.calls),2)
            with self.assertRaises(ValueError):
                quick.submit(api,api.get(),"stale","f 1")

    def test_notes_only_live_text(self):
        v = fight()[0]
        raw(v)["player"].update(relics=[dict(id="R")],powers=[dict(id="P",name="力量",amount=1)])
        v["card_text"] = {"r0":dict(id="R",source="tooltip",text="遗物原文"),
                          "power.-1.0":dict(id="P",source="tooltip",text="能力原文")}
        n = quick.CardNotes()
        for _ in range(2):
            n.remember(v,"card r0")
            n.remember(v,"power")
        self.assertNotIn("原文",str(n.hits))
        self.assertIn("r0",n.lookup(raw(v)))
        self.assertIn("能力原文",capture(n.show,v))
        v["card_text"]["r0"]["id"]="other"
        self.assertNotIn("遗物原文",capture(n.show,v))

    def test_profitable_early_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = object.__new__(relay.Relay)
            q.log=Path(tmp)/"sample"
            q.log_start=0
            q.number=1
            q.adaptive=True
            q.leg=q.boss=q.kept=q.defer=q.postpone=q.split=False
            q.director="normal"
            from test_director import room
            f=room(1,7)["frame"]
            q.log.write_text(json.dumps(dict(command="brief",display="x"*28800)))
            self.assertFalse(q.due(f))
            f["raw"]["map"]=dict(rows=[[dict(row=i,col=3,type="Monster",children=[dict(row=i+1,col=3)])]
                                         for i in range(8,16)])
            self.assertTrue(q.due(f))
            q.leg=1
            self.assertFalse(q.due(f))
            q.leg=0
            for row in f["raw"]["map"]["rows"][1:]:
                row[0]["type"]="Treasure"
            f["raw"]["context"]["bosses"]=f["raw"]["context"]["bosses"][:1]
            self.assertFalse(q.due(f))

    def test_watch_last_action_and_handoff_are_distinct_from_read_only_polls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"session.json").write_text(json.dumps(dict(profile="Agent115-"+"b"*32)))
            (root/"pid.txt").write_text("17")
            (root/".relay.json").write_text(json.dumps(dict(act=2,phase="handoff",leg=1,plan="private")))
            probe=lambda *_:(1100,800)
            recent = dict(raw=dict(context=dict(act=2,floor=7)),action=dict(action="play_card"),
                          ack_at=1,status="pending")
            trail = root/"manual-trajectory.jsonl"
            trail.write_bytes(json.dumps(recent).encode() + b'\n{"incomplete')
            log = root/"console-sample.jsonl"
            log.write_text(json.dumps(dict(command="help",done=2,room=[2,8,"Shop"]))+"\n")
            row = watch.sample(root,300,probe)
            self.assertEqual(row["status"],"running")
            self.assertEqual(row["floor"],8)
            text = watch.summary("snapshot",3100,5500,[row])
            for item in ("待接2.1","PID17","play_card/pending","3100/5500"):
                self.assertIn(item,text)
            self.assertNotIn("private",text)
            trail.write_text(json.dumps(dict(recent,status="private message",ack_at=4))+"\n")
            row = watch.sample(root,300,probe)
            self.assertEqual(row["floor"],7)
            self.assertEqual(row["reason"],"action_unverified")
            self.assertNotIn("private message",json.dumps(row))
            self.assertEqual(watch.decision([row],8000,8000,1500,2500,1),("check",0))
            (root/"result.run").touch()
            finish = watch.sample(root,300,lambda *_:None)
            self.assertEqual(finish["status"], "finish_check")
            self.assertIn("进程未核实",watch.summary("finish_check",3000,5100,[finish]))

    def test_watch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"session.json").write_text(json.dumps(dict(profile="Agent115-"+"a"*32)))
            (root/"pid.txt").write_text("17")
            probe=lambda pid,p:(1200,1000)
            log=root/"console-sample.jsonl"
            log.write_bytes(b'{"room":[2,5,"Shop"]}\n{"incom')
            row = watch.sample(root,100,probe)
            self.assertEqual(row["floor"],5)
            self.assertEqual(watch.decision([row],4000,5000,1800,1500,0),(None,1))
            self.assertEqual(watch.decision([row],4000,5000,1800,1500,1),("capacity",2))
            self.assertEqual(watch.decision([row],4000,1500,1800,1500,1),("pressure",0))
            self.assertEqual(watch.sample(root,100,lambda *_:None)["status"],"check")
            (root/".sl-request.json").touch()
            self.assertEqual(watch.decision([watch.sample(root,100,probe)],5000,5000,1800,1500,1),(None,0))
            log.write_bytes(b'{"director_end":"RELAY_END 2 after=123"}\n')
            self.assertEqual(watch.sample(root,100,probe)["status"],"finish_check")
