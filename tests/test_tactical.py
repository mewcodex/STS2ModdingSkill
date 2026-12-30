"""No game or native saves. A private launcher and handoff are simulated on disk."""
from pathlib import Path
import copy
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_quick import step, state
import tactical

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"STS2-ActRelay"))
import relay
import check as gate


class ObservationConflict(RuntimeError):
    pass


class Tactical(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, APPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(tmp.name)/"client"
        self.root.mkdir()
        meta = dict(profile="Agent115-"+"a"*32,seed="S",character="C",bridge_port=19012)
        self.write("session.json",meta)
        self.save = Path(tmp.name)/meta["profile"]/"default/1/modded/profile1/saves/current_run.save"
        self.save.parent.mkdir(parents=True)
        self.save.write_bytes(b"opaque")
        self.pid = os.getpid()
        self.launch = "e"*32
        self.write("pid.txt",self.pid)
        self.owner = dict(pid=self.pid,launch=self.launch,session=tactical.sha((self.root/"session.json").read_bytes()))
        self.write(tactical.OWNER,self.owner)
        self.first = state()
        self.now = copy.deepcopy(self.first)
        self.now["frame"]["raw"]["context"]["round"]=4
        self.first["control"]["session"]="fresh"
        row = dict(self.first["frame"],status="completed",action={"action":"play_card"})
        self.write(tactical.TRACK,row)
        self.traj = (self.root/tactical.TRACK).read_bytes()

    def write(self,name,obj):
        (self.root/name).write_text(json.dumps(obj)+"\n","utf8")

    def request(self):
        return tactical.prepare(self.root,self.now,step.key(self.now),"少打一次攻击留盾",False,self.pid,False)

    def restore(self, root, req, publish=tactical.publish):
        publish(root, req)
        _, digest = tactical.verify(root, self.pid, self.launch)
        tactical.archive(root, self.pid, self.launch, digest)
        self.write("pid.txt", self.pid + 1)
        self.write(tactical.OWNER, dict(self.owner, pid=self.pid + 1, launch="b"*32))

    def test_rejected_startup_reads_repeat_without_resubmission(self):
        rejected = ObservationConflict("/observation?card_text=reward HTTP 409: request_rejected")
        api = SimpleNamespace(reward_text=True, pid=self.pid, ObservationConflict=ObservationConflict,
                              get=Mock(side_effect=[self.now, self.now, rejected, rejected, self.first]))
        console = SimpleNamespace(stamp=step.key(self.now), hide=False)

        def reload(module):
            module.pid = self.pid + 1
            module.reward_text = False

        with patch.object(tactical, "HERE", self.root), patch.object(tactical, "publish", side_effect=self.restore) as submit, \
                patch.object(tactical.importlib, "reload", reload), patch.object(tactical.time, "sleep"), \
                patch("builtins.print"):
            self.assertIs(tactical.restart(console, api, "留盾"), self.first)
        submit.assert_called_once()
        self.assertTrue(api.reward_text)
        self.assertEqual(api.get.call_count, 5)
        self.assertIsNone(console.stamp)
        self.assertFalse((self.root/tactical.REQUEST).exists())
        marks = tactical.recap.notes(self.root)["marks"]
        self.assertEqual([(m["kind"], m["after"]) for m in marks], [("sl", 1)])

    def test_reconnect_deadline_and_invalid_opening(self):
        req = self.request()
        self.restore(self.root, req)
        api = SimpleNamespace(reward_text=True, pid=self.pid + 1, ObservationConflict=ObservationConflict)
        now = [0.]
        with patch.object(tactical.importlib, "reload"), \
                patch.object(tactical.time, "monotonic", lambda: now[0]), \
                patch.object(tactical.time, "sleep", lambda s: now.__setitem__(0, now[0]+s)):
            api.get = Mock(side_effect=ObservationConflict("HTTP 409"))
            with self.assertRaisesRegex(ValueError, "限时.*409"):
                tactical.reconnect(self.root, req, api, timeout=.6)
            self.assertEqual(api.get.call_count, 3)
            self.assertEqual(now[0], .6)
            for response, error in ((RuntimeError("HTTP 403"), RuntimeError), (self.now, ValueError)):
                api.get = Mock(side_effect=[response, self.first])
                with self.assertRaises(error):
                    tactical.reconnect(self.root, req, api)
                api.get.assert_called_once_with(ready=True)

    def test_explicit_and_stable(self):
        for reason,stamp,pid in [("",step.key(self.now),self.pid),("x","old",self.pid),
                                 ("x",step.key(self.now),self.pid+1)]:
            with self.assertRaises(ValueError):
                tactical.prepare(self.root,self.now,stamp,reason,False,pid,False)
        self.now["control"]["busy"]=True
        with self.assertRaises(ValueError):
            self.request()
        self.now["control"]["busy"]=False
        (self.root/tactical.OWNER).unlink()
        with self.assertRaises(ValueError):
            self.request()
        self.assertFalse((self.root/tactical.REQUEST).exists())

    def test_changed_request_or_save_never_archived(self):
        req=self.request()
        tactical.publish(self.root,req)
        with self.assertRaises(FileExistsError):
            tactical.publish(self.root,req)
        _, digest=tactical.verify(self.root,self.pid,self.launch)
        for name,data in [(tactical.TRACK,b"{}"),("session.json",b"{}"),("pid.txt",b"0"),
                          (tactical.REQUEST,b"{}"),("result.run",b"{}"),("stop-test",b"1"),
                          (self.save,b"other")]:
            path=self.root/name
            old=path.read_bytes() if path.exists() else None
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                tactical.archive(self.root,self.pid,self.launch,digest)
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)
        self.assertFalse((self.root/"sl-1").exists())
        self.assertEqual((self.root/tactical.TRACK).read_bytes(),self.traj)
        self.assertTrue((self.root/"pid.txt").exists())
        with self.assertRaises(ValueError):
            tactical.verify(self.root,self.pid,"b"*32)
        self.write(tactical.REQUEST,dict(req,created=0))
        with self.assertRaises(ValueError):
            tactical.verify(self.root,self.pid,self.launch)

    def test_archive_and_public_postcondition(self):
        req=self.request()
        tactical.publish(self.root,req)
        _, digest=tactical.verify(self.root,self.pid,self.launch)
        dest=tactical.archive(self.root,self.pid,self.launch,digest)
        self.assertEqual(tactical.read(dest/tactical.REQUEST),req)
        self.assertEqual((self.root/tactical.TRACK).read_bytes(),self.traj)
        self.assertEqual(self.save.read_bytes(),b"opaque")
        self.assertFalse((self.root/"pid.txt").exists())
        tactical.verify_opening(self.root,req,self.first)
        for change in ("pid","hand","hp","menu","floor","session"):
            bad=copy.deepcopy(self.first)
            raw=bad["frame"]["raw"]
            if change=="pid":
                bad["control"]["ready"]=False
            elif change=="hand":
                raw["hand"].pop()
            elif change=="hp":
                raw["player"]["hp"]-=1
            elif change=="menu":
                bad["frame"]["options"].pop()
            elif change=="floor":
                raw["context"]["floor"]+=1
            else:
                bad["control"]["session"]=req["previous"]
            with self.assertRaises(ValueError):
                tactical.verify_opening(self.root,req,bad)

    def test_finish_checks_native_before_signalling(self):
        with relay.owner(self.root):
            self.write(".relay.json",dict(run=relay.run_id(self.root),phase="playing",act=3,
                       adaptive=True,leg=1,boss=False,settings=[False,True,False,True]))
        history=self.save.parent/"history"
        history.mkdir()
        result=dict(seed="S",ascension=10,game_mode="standard",is_custom_game=False,
                    players=[dict(character="CHARACTER.C",deck=[],relics=[])],was_abandoned=False,
                    win=True,build_id="v0.115.0",map_point_history=[[dict(player_stats=[dict(current_hp=5,max_hp=70)])]])
        src=history/"result.run"
        self.write(src,result)
        with self.assertRaises(ValueError):
            gate.finish(self.root,stop=True)
        self.save.unlink()
        with self.assertRaises(ValueError):
            gate.finish(self.root,seed="OTHER",stop=True)
        self.assertFalse((self.root/"stop-test").exists())
        self.assertFalse((self.root/"result.run").exists())
        self.assertIn("已归档",gate.finish(self.root))
        self.assertEqual(src.read_bytes(),(self.root/"result.run").read_bytes())
        self.write(src,dict(result,win=False))
        with self.assertRaises(ValueError):
            gate.finish(self.root,stop=True)
        self.assertFalse((self.root/"stop-test").exists())
        self.write(src,result)
        self.write("pid.txt",98765)
        self.write(tactical.OWNER, dict(self.owner,pid=98765))
        self.assertIn("已通知",gate.finish(self.root,stop=True))
        self.assertTrue((self.root/"stop-test").exists())

    def test_handoff_locked_validation(self):
        r=relay.marker(self.root)
        self.write(".relay.json",dict(run=relay.run_id(self.root),phase="handoff",act=3,
                   adaptive=True,leg=1,boss=False,receipt=r,plan="x",settings=[False,True,False,True]))
        self.write("console-sample.jsonl",dict(command="handoff x",display="RELAY_READY 3.1 after=1"))
        with relay.owner(self.root):
            line=gate.inspect(self.root,"3.1",locked=True,after=1)
            self.assertIn("--leg 1",line)
            for label,n in (("3",1),("3.1",2)):
                with self.assertRaises(ValueError):
                    gate.inspect(self.root,label,locked=True,after=n)
            with self.assertRaises(ValueError):
                self.request()
