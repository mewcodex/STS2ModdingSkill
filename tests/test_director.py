"""Isolated CLI tests. No game, network, real saves or agent tools."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_quick import state, option

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "STS2-ActRelay"
FAKE = '''
import json
from pathlib import Path
home = Path(__file__).parent
def get(ready=True):
    if (home/"drift.json").exists() and (home/"console-sample.jsonl").exists():
        last = json.loads((home/"console-sample.jsonl").read_bytes().splitlines()[-1])
        if last["command"]=="0":
            return json.loads((home/"drift.json").read_bytes())
    return json.loads((home/"screen.json").read_bytes())
def get_for_read(command):
    return json.loads((home/"read.json").read_bytes()) if (home/"read.json").exists() else get()
def apply(obs, op):
    assert op in obs["frame"]["options"] and obs == get()
    with (home/"manual-trajectory.jsonl").open("a", encoding="utf8") as f:
        print(json.dumps(dict(obs["frame"], action=op["command"], status="completed")), file=f)
    if (home/"traffic").exists():
        with (home/"console-sample.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(dict(command="brief", display="X"*55000)), file=f)
    (home/"next.json").replace(home/"screen.json")
    for i in (2, 3):
        path = home/f"next{i}.json"
        if path.exists():
            path.replace(home/("next.json" if i == 2 else "next2.json"))
    return "completed"
'''


def room(act, floor=0, boss=False):
    obs = state()
    f = obs["frame"]
    ctx = f["raw"]["context"]
    bosses = [dict(id="A", row=16, col=3), dict(id="B", row=17, col=3)]
    ctx.update(act=act, floor=floor, bosses=bosses, current_boss=None)
    pos = dict(row=16 if boss else floor+1, col=3)
    f.update(screen="MAP", options=[option("select_map_node", **pos)])
    f["raw"].update(decision="map_select", choices=[dict(pos, type="Boss" if boss else "Monster")])
    f["raw"]["player"].update(deck=[], relics=[], max_hp=40, gold=50)
    obs["control"]["revision"] = act*100 + floor
    return obs


def sphere(left):
    # This overlay never supplies a player snapshot, even after leaving rewards.
    obs = room(2, 5)
    obs["control"]["revision"] += 2-left
    context = dict(act=2, floor=5, ascension=10, room_type="Event", bosses=[dict(id="B", col=3, row=16)])
    obs["frame"].update(screen="SPHERE", raw=dict(context=context, size="(11, 11)", tool="Big", left=left),
                        options=[option("scry", x=5, y=5) if left else option("finish_sphere")])
    return obs


class Director(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"isolated client"
        self.root.mkdir()
        for f in (REPO/"client").glob("*.py"):
            if f.name != "play.py":
                shutil.copyfile(f, self.root/f.name)
        (self.root/"play.py").write_text(FAKE, encoding="utf8")
        self.profile = "Agent115-" + "a"*32
        self.write("session.json", dict(profile=self.profile, character="C", seed="S"))
        self.write("pid.txt", os.getpid())
        self.write("screen.json", room(1))

    def write(self, name, obj):
        (self.root/name).write_text(json.dumps(obj)+"\n", encoding="utf8")

    def cli(self, flags, commands="quit\n", *, fail=False, tool="relay"):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(TOOLS/(tool+".py")),
                               "--client", str(self.root), *flags.split()],
                              input=commands, cwd=self.root, encoding="utf8", capture_output=True,
                              env=dict(os.environ, APPDATA=str(self.root)), timeout=10)
        self.assertEqual(bool(proc.returncode), fail, proc.stdout+proc.stderr)
        return (proc.stdout+proc.stderr).strip()

    def data(self):
        return json.loads((self.root/".relay.json").read_bytes())

    def over(self, path="next.json"):
        obs = room(1, 1)
        obs["control"]["ready"] = False
        obs["frame"] = dict(screen="GAME_OVER", options=[], reason="run_finished_or_player_unavailable")
        self.write(path, obs)

    def test_known_cards_survive_handoff_without_storing_text(self):
        for name, act in (("screen", 1), ("next", 2)):
            obs = room(act)
            obs["frame"]["raw"]["player"]["deck"] = [
                dict(id="CARD.TEST", index=0, name="熟牌", type="Skill", cost=1, description="查过的牌文")]
            self.write(name+".json", obs)
        self.cli("--act 1 --director normal", "card d0\ncard d0\n0\nhandoff 计划\n")
        counts = self.data()["consulted"]
        self.assertEqual(list(counts.values()), [2])
        self.assertNotIn("牌文", str(counts))
        text = self.cli("--next 2 --after 1")
        self.assertIn("熟牌 查过的牌文", text)

    def test_handoff_prints_current_public_graph_once_without_playing(self):
        view = room(2)
        r = view["frame"]["raw"]
        r["map"] = dict(rows=[[dict(row=i, col=3, type="Monster" if i<16 else "Boss",
                                    marked=i==2, children=[dict(row=i+1,col=3)] if i<16 else [])]
                              for i in range(1,17)])
        self.write("next.json", view)
        self.cli("--act 1 --director lean", "0\nhandoff 到地图\n")
        before = (self.root/"manual-trajectory.jsonl").read_bytes()
        text = self.cli("--next 2 --after 1")
        self.assertIn("2|3怪*>3", text)
        self.assertIn("16|3boss>", text)
        self.assertEqual(text.count("到boss示例"), 1)
        self.assertIn("本幕首领 A → B",text)
        self.assertEqual(before,(self.root/"manual-trajectory.jsonl").read_bytes())

    def test_opening_event_defers_map_until_visible(self):
        opening = room(1, 1)
        opening["frame"].update(screen="EVENT", options=[])
        opening["frame"]["raw"].update(decision="event", choices=[], event_id="TEST")
        self.write("screen.json", opening)
        out = self.cli("--act 1 --director lean")
        self.assertIn("进入地图再查 map", out)
        self.assertFalse((self.root/"manual-trajectory.jsonl").exists())

    def test_sphere_before_and_after_rewards(self):
        self.write("next.json", room(2))
        self.cli("--act 1 --director lean", "0\nhandoff 计划\n")
        self.write("next.json", sphere(1))
        self.write("next2.json", dict(control=dict(session="test", ready=True, revision=207),
                   frame=dict(screen="REWARD", reason="decision_available", options=[option("ui_proceed_rewards")],
                              raw=dict(context=sphere(1)["frame"]["raw"]["context"], decision="rewards",
                                       rewards=[], player=dict(hp=40, max_hp=50, gold=30)))))
        self.write("next3.json", sphere(0))
        text = self.cli("--next 2 --after 1", "0\n0\n0\nquit\n")
        self.assertNotIn("ValueError", text)
        self.assertEqual(text.count("A2 F5 SPHERE"), 2)
        self.assertIn("0=finish_sphere", text)
        self.assertEqual(self.cli("--director-status", tool="check"), "RELAY_PAUSED 2")
        self.write("next.json", room(2, 5))
        text = self.cli("--resume 2", "0\nquit\n")
        self.assertIn("剩0", text)
        self.assertIn("MAP", text)
        rows = [json.loads(x) for x in (self.root/"manual-trajectory.jsonl").read_bytes().splitlines()]
        self.assertEqual([x["action"]["action"] for x in rows[2:]],
                         ["scry", "ui_proceed_rewards", "finish_sphere"])
        self.assertEqual([x["raw"]["context"]["act"] for x in rows], [1, 2, 2, 2, 2])

    def test_sphere_never_infers_missing_or_wrong_act(self):
        wrong = sphere(1)
        self.write("next.json", wrong)
        text = self.cli("--act 1 --director normal", "0\n0\nquit\n")
        self.assertIn("已换幕", text)
        wrong["frame"]["raw"].pop("context")
        self.write("screen.json", wrong)
        self.assertIn("缺少有效幕号", self.cli("--resume 1", fail=True))
        self.assertEqual(len((self.root/"manual-trajectory.jsonl").read_bytes().splitlines()), 1)

    def test_terminal_on_read_still_binds_session(self):
        self.write("next.json", room(1, 1))
        self.over("read.json")
        other = json.loads((self.root/"read.json").read_bytes())
        other["control"]["session"] = "other"
        self.write("read.json", other)
        self.assertNotIn("RELAY_END", self.cli("--act 1 --director normal", "0\npower\nquit\n"))
        self.over("read.json")
        self.assertIn("RELAY_END 1 after=1", self.cli("--resume 1", "power\n"))

    def test_lean_seven_legs(self):
        (self.root/"traffic").touch()
        flags = "--act 1 --director lean --reward-text --extra-act"
        for n, (stage, screen) in enumerate((("1.1",room(1,8)), ("2",room(2)), ("2.1",room(2,8)),
                                            ("3",room(3)), ("3.1",room(3,8)), ("3B",room(3,15,True))),1):
            self.write("next.json", screen)
            text = self.cli(flags, "0\nhandoff 计划\n0\n")
            self.assertEqual(text.splitlines()[-1], f"RELAY_READY {stage} after={n}", text[-500:])
            self.assertEqual(len((self.root/"manual-trajectory.jsonl").read_bytes().splitlines()), n)
            self.assertIn("Director lean", text)
            self.assertEqual(self.data()["settings"], [False, True, True, True])
            self.assertTrue(self.data()["adaptive"])
            if stage == "1.1":
                self.cli("--resume 1.1", fail=True)
                self.cli("--next 1.1 --after 2", fail=True)
                self.cli("--next 1.1 --after 1 --director normal", fail=True)
                self.cli("--next 2 --after 1", fail=True)
            flags = f"--next {stage} --after {n}"
        self.assertIn("Director lean · 3B", self.cli(flags))
        self.cli(flags, fail=True)
        self.assertIn("Director lean · 3B", self.cli("--resume 3B"))

    def test_normal_legacy_and_recovery(self):
        self.write("next.json", room(2))
        cmd = "--act 1 --director normal"
        self.assertIn("RELAY_READY 2 after=1", self.cli(cmd, "0\nhandoff plan\n"))
        self.assertEqual(self.cli("--director-status", tool="check"), "RELAY_READY 2 after=1")
        self.assertFalse(self.data()["adaptive"])
        self.assertEqual(len(self.data()["settings"]), 3)
        self.assertIn("Director normal · 2", self.cli("--next 2 --after 1"))
        self.cli(cmd, fail=True)
        self.assertIn("RELAY_PAUSED 2", self.cli("--director-status", tool="check"))
        self.cli("--director-status --character other", fail=True, tool="check")
        self.cli("--resume 1", fail=True)
        self.cli("--resume 2 --adaptive", fail=True)
        self.cli("--act 2 --recover", fail=True)
        self.assertIn("Director normal · 2", self.cli("--resume 2"))
        self.write(".sl-request.json", {})
        self.cli("--director-status", fail=True, tool="check")
        self.cli("--resume 2", fail=True)

    def test_explicit_normal_split_and_recovery(self):
        (self.root/"traffic").touch()
        self.write("next.json", room(1, 8))
        text = self.cli("--act 1 --director normal --split-boss --adaptive", "0\nkeep\nquit\n")
        self.assertIn("Director 试算", text)
        self.assertTrue(self.data()["defer"])
        self.assertIn("Director normal · 1", self.cli("--resume 1"))
        self.assertTrue(self.data()["defer"])
        self.assertTrue(self.data()["adaptive"])
        self.write("session.json", dict(profile=self.profile, character="OTHER", seed="S"))
        self.cli("--director-status", fail=True, tool="check")
        self.cli("--resume 1", fail=True)

    def test_later_resume_recheck_and_reset(self):
        (self.root/"traffic").touch()
        self.write("next.json", room(1, 8))
        out = self.cli("--act 1 --director normal --adaptive --split-boss", "0\nlater\nbrief\n")
        self.assertIn("暂缓至第10层", out)
        self.assertEqual(out.count("幕中交接 1.1"), 1)
        self.assertEqual(self.data()["postpone"][:2], [8, 10])
        (self.root/"traffic").unlink()
        self.write("next.json", room(1, 9))
        self.assertNotIn("幕中交接 1.1", self.cli("--resume 1", "0\n"))
        self.write("next.json", room(1, 10))
        out = self.cli("--resume 1", "0\nhandoff boss准备\n")
        self.assertIn("幕中交接 1.1", out)
        self.assertIn("RELAY_READY 1.1 after=3", out)
        self.assertIsNone(self.data()["postpone"])
        self.assertNotIn("幕中交接 1.1", self.cli("--next 1.1 --after 3"))

    def test_later_early_recheck_and_last_floor(self):
        (self.root/"traffic").touch()
        for i, floor in enumerate((10, 11, 12)):
            self.write(("next", "next2", "next3")[i]+".json", room(1, floor))
        text = self.cli("--act 1 --director lean", "0\nlater\n0\nlater\n0\nlater\n")
        self.assertIn("暂缓至第12层", text)
        self.assertEqual(text.count("暂缓至第13层"), 2)
        self.write("next.json", room(1, 13))
        text = self.cli("--resume 1", "0\nlater\nhandoff plan\n")
        self.assertIn("最后一个幕中机会", text)
        self.assertIn("RELAY_READY 1.1 after=4", text)

    def test_later_does_not_skip_act_or_boss(self):
        (self.root/"traffic").touch()
        self.write("next.json", room(2))
        self.write("next2.json", room(3))
        self.write("next3.json", room(3, 15, True))
        self.assertIn("RELAY_READY 2 after=1", self.cli("--act 1 --director lean", "0\nlater\nhandoff a\n"))
        self.assertIn("RELAY_READY 3 after=2", self.cli("--next 2 --after 1", "0\nhandoff b\n"))
        text = self.cli("--next 3 --after 2", "0\nlater\nkeep\n")
        self.assertIn("later 仅用于", text)
        self.assertIn("预计交接收益较高", text)
        self.assertFalse(self.data()["kept"])
        text = self.cli("--resume 3", "keep 特殊计数需要连续追踪\n")
        self.assertIn("建议 handoff", text)
        self.assertTrue(self.data()["kept"])
        self.assertEqual(len((self.root/"manual-trajectory.jsonl").read_bytes().splitlines()), 3)

    def test_director_recommendation_on_public_map(self):
        (self.root/"traffic").touch()
        screen = room(1, 8)
        raw = screen["frame"]["raw"]
        raw["context"].update(room_type="Elite", bosses=raw["context"]["bosses"][:1])
        raw["map"] = dict(rows=[[dict(row=i, col=3, type="Monster", children=[dict(row=i+1,col=3)])]
                                for i in range(9,16)])
        self.write("next.json", screen)
        text = self.cli("--act 1 --director lean", "0\nkeep\nhandoff plan\n")
        self.assertIn("建议 handoff", text)
        self.assertIn("预计交接收益较高", text)
        self.assertIn("RELAY_READY 1.1 after=1", text)
        rows = [json.loads(x) for x in (self.root/"console-sample.jsonl").read_bytes().splitlines()]
        self.assertEqual(next(r["room"] for r in rows if r["command"]=="0"), [1,8,"Elite"])

    def test_normal_high_advice_allows_keep(self):
        (self.root/"traffic").touch()
        for i, screen in enumerate((room(2), room(3), room(3,15,True))):
            self.write(("next","next2","next3")[i]+".json", screen)
        self.cli("--act 1 --director normal --adaptive --split-boss", "0\nhandoff a\n")
        self.cli("--next 2 --after 1", "0\nhandoff b\n")
        text = self.cli("--next 3 --after 2", "0\nkeep\n")
        self.assertIn("建议 handoff", text)
        self.assertTrue(self.data()["kept"])
        self.assertNotIn("建议 handoff", self.cli("--resume 3"))

    def test_later_invalid_record_and_stale_map(self):
        (self.root/"traffic").touch()
        self.write("next.json", room(1, 8))
        self.write("drift.json", room(1, 9))
        text = self.cli("--act 1 --director lean", "0\nlater\n")
        self.assertIn("交接画面变化", text)
        self.assertIsNone(self.data()["postpone"])
        self.write(".relay.json", dict(self.data(), postpone=[8, 13, 12345]))
        self.assertIn("暂缓记录异常", self.cli("--resume 1", fail=True))

    def test_legacy_no_auto_end(self):
        self.over()
        text = self.cli("--act 1", "0\nquit\n")
        self.assertNotIn("RELAY_END", text)
        self.assertNotIn("director", self.data())
        self.cli("--resume 1", fail=True)

    def test_terminal_receipt_needs_native_record(self):
        self.over()
        text = self.cli("--act 1 --director normal", "0\n0\n")
        self.assertEqual(text.splitlines()[-1], "RELAY_END 1 after=1", text)
        self.assertEqual(self.cli("--director-status", tool="check"), "RELAY_END 1 after=1")
        self.cli("--resume 1", fail=True)
        end = "--finish --stop --end-stage 1 --after 1"
        self.cli(end, fail=True, tool="check")
        history = self.root/self.profile/"default/1/modded/profile1/saves/history"
        history.mkdir(parents=True)
        result = dict(build_id="v0.115.0",seed="S",ascension=10,game_mode="standard",is_custom_game=False,
                      players=[dict(character="CHARACTER.C", deck=[], relics=[])],was_abandoned=False,
                      win=False, map_point_history=[[dict(player_stats=[dict(current_hp=0,max_hp=40)])]])
        self.write(history/"result.run", result)
        for bad in ("--finish --stop", "--finish --end-stage 2 --after 1", "--finish --end-stage 1",
                    "--finish --end-stage 1 --after 9", end+" --seed OTHER"):
            self.cli(bad, fail=True, tool="check")
        path = self.root/"manual-trajectory.jsonl"
        before = path.read_bytes()
        self.write(path, dict(json.loads(before), status="pending"))
        self.cli(end, fail=True, tool="check")
        path.write_bytes(before)
        self.assertFalse((self.root/"stop-test").exists())
        self.assertFalse((self.root/"result.run").exists())
        self.assertIn("已归档", self.cli(end, tool="check"))
        self.assertTrue((self.root/"stop-test").exists())
        self.assertEqual((history/"result.run").read_bytes(), (self.root/"result.run").read_bytes())
