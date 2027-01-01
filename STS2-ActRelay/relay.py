"""Optional per-act console for a single isolated STS2 run. No game launch or autoplay."""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time


def check(value, message):
    if not value:
        raise ValueError(message)


@contextlib.contextmanager
def owner(root, *, existing=False):
    """Only one relay console per run. The OS releases the lock even after a crash."""
    with (root / ".relay.lock").open("r+b" if existing else "a+b") as f:
        if not existing and not f.tell():
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("该局已有接力控制台或无法加锁，先确认旧进程已退出") from exc
        yield


def run_id(root):
    meta = json.loads((root / "session.json").read_bytes())
    fields = [meta.get(k) for k in ("profile", "character", "seed")]
    check(all(fields), "缺少隔离档、角色或种子")
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False), "utf8")
    temp.replace(path)


def act(obs):
    frame = obs["frame"]
    number = ((frame.get("raw") or {}).get("context") or {}).get("act")
    check(type(number) is int and number > 0,
          f"{frame.get('screen', '?')} 缺少有效幕号，未提交。请核对桥接版本和当前界面")
    return number


def ready(obs):
    ctrl = obs["control"]
    return (ctrl.get("ready") and not ctrl.get("busy") and not ctrl.get("counter_flashing")
            and not (obs.get("operation_timing") or {}).get("in_flight")
            and obs["frame"].get("reason") in ("decision_available", None, ""))


def marker(root):
    """Only bind the receipt. Do not carry old observations into the next agent."""
    path = root / "manual-trajectory.jsonl"
    last = None
    with path.open("rb") as f:
        for i, line in enumerate(f, 1):
            last = line
    check(last, "没有操作记录")
    row = json.loads(last)
    return dict(count=i, last=hashlib.sha256(last).hexdigest(), previous=row["raw"]["context"]["act"],
                action=row["action"]["action"], status=row["status"])


def boss_gate(frame):
    """Check the public map, including the exact menu destination, not a fixed floor."""
    if frame.get("screen") != "MAP":
        return False
    r = frame["raw"]
    ctx = r.get("context") or {}
    bosses = ctx.get("bosses") or []
    if ctx.get("act") != 3 or len(bosses) < 2 or ctx.get("current_boss"):
        return False
    pos = {k: bosses[0].get(k) for k in ("row","col")}
    picks = r.get("choices") or []
    menu = [o["command"].get("args") for o in frame["options"]
            if o["command"]["action"]=="select_map_node"]
    return (all(type(n) is int for n in pos.values()) and menu == [pos] and len(picks)==1
            and picks[0].get("type")=="Boss" and all(picks[0].get(k)==v for k,v in pos.items()))


def stage(number, boss=False, leg=0):
    return "3B" if boss else f"{number}.{leg}" if leg else str(number)


def last_mid(ctx, split):
    return ctx["bosses"][0]["row"] - (5 if split and ctx["act"] == 3 else 3)


def mid_map(frame, number, split):
    """Ordinary route choice only. Leave enough rooms to repay another cold start."""
    if frame.get("screen") != "MAP":
        return False
    raw = frame["raw"]
    ctx = raw.get("context") or {}
    floor = ctx.get("floor")
    bosses = ctx.get("bosses") or []
    choices = raw.get("choices") or []
    if (ctx.get("act") != number or type(floor) is not int or floor <= 0 or ctx.get("current_boss")
            or not bosses or type(bosses[0].get("row")) is not int
            or floor > last_mid(ctx, split)
            or not choices or any(not c.get("type") or c["type"] == "Boss" for c in choices)):
        return False
    coords = [{k:c.get(k) for k in ("row","col")} for c in choices]
    menu = [o["command"].get("args") for o in frame["options"]
            if o["command"]["action"]=="select_map_node"]
    return (all(type(c[k]) is int for c in coords for k in ("row","col"))
            and all(c["row"] < bosses[0]["row"] for c in coords)
            and len(coords)==len(menu) and all(coords.count(c)==menu.count(c)==1 for c in coords))


class Relay:
    def __init__(self, root, api, number, hide=False, descriptions=False, split=False, boss=False, *, adaptive=False, leg=0, director=None):
        self.director = director
        self.terminal = False
        self.root, self.api, self.number = root, api, number
        check(not boss or (split and number==3), "双首领接管需 --split-boss --act 3 --boss")
        self.split, self.boss = split,boss
        check(leg == 0 or (leg == 1 and adaptive and not boss), "分段接管需 --adaptive --leg 1")
        self.adaptive, self.leg = adaptive, leg
        self.defer = False
        self.postpone = None
        self.strong = False
        self.offered = None
        self.kept = False
        self.log = root / "console-sample.jsonl"
        self.path = root / ".relay.json"
        self.run = run_id(root)
        self.hide, self.descriptions = hide, descriptions
        self.console = self.new_console()
        self.closed = True
        self.session = None

    def new_console(self):
        if self.director == "normal":
            import quick
            return quick.Console(self, self.hide, self.descriptions)
        import lean
        return lean.Console(self, self.hide, self.descriptions)

    def observe(self, obs):
        if self.director:
            self.terminal = (obs["frame"].get("screen") == "GAME_OVER"
                             and obs["control"]["session"] == self.session)
        return obs

    def get(self, ready=True):
        return self.observe(self.api.get(ready=ready))

    def get_for_read(self, command):
        read = getattr(self.api, "get_for_read", None)
        return self.observe(read(command)) if read else self.get()

    def due(self, frame):
        import lean
        # Only completed console rows count. No mid-combat stop or second split per act.
        if (not self.adaptive or self.leg or self.boss or self.kept or self.defer
                or not mid_map(frame, self.number, self.split)):
            return False
        traffic = lean.traffic(self.log,self.log_start) or 0
        ctx = frame["raw"]["context"]
        if self.postpone:
            at, until, baseline = self.postpone
            if ctx["floor"] <= at or (ctx["floor"] < until and traffic < baseline + 6000):
                return False
        row, floor = ctx["bosses"][0]["row"], ctx["floor"]
        if traffic >= 21000 or (traffic >= 15000 and floor*2 >= row):
            return True
        # Look ahead only when a long remaining route clears the same payback
        # test. Do not stop a chain at an early, uncertain opportunity.
        if traffic >= 12000 and floor*3 >= row:
            return lean.advice(self.log, self.log_start, frame, bool(self.director), self.split, False)[1]
        return False

    def mid_offer(self):
        if self.offered and self.offered[0] == self.console.stamp:
            return self.offered[1]
        return self.due(self.console.last_frame or {})

    def before_chain_step(self, obs, option):
        if obs["frame"]["screen"] == "MAP":
            try:
                self.boundary(obs, option)
            except (ValueError,RuntimeError) as exc:
                raise ValueError(f"{exc}，选路未提交") from exc

    def apply(self, obs, option):
        self.boundary(obs, option)
        return self.api.apply(obs, option)

    def boundary(self, obs, option):
        # Also enforced for every nested chain step, before the native one-step arm.
        check(not self.closed and self.session == obs["control"]["session"] and ready(obs),
              "交接未完成、会话已变或画面未就绪")
        current = act(obs)
        check(current == self.number or (self.number == 3 and current == 4 and self.extra),
              "已换幕，停止操作。核对地图后 handoff")
        import step
        if self.adaptive and obs["frame"]["screen"] == "MAP" and (
                self.offered[1] if self.offered and self.offered[0] == step.key(obs) else self.due(obs["frame"])):
            # A nested chain cannot select the first node of the next segment.
            raise RuntimeError("已到幕中交接点，先核对地图后 handoff 或 keep")
        if self.split and self.number == 3 and not (self.boss or self.kept) and obs["frame"]["screen"]=="MAP":
            r = obs["frame"]["raw"]
            picks = r.get("choices") or []
            bosses = r["context"].get("bosses") or []
            args = option["command"].get("args") or {}
            check(not boss_gate(obs["frame"]) and not any(c.get("type")=="Boss" for c in picks)
                  and not any(all(c.get(k)==args.get(k) for k in ("col","row")) for c in bosses),
                  "双首领前停止操作，请核对地图后 handoff")

    def map_check(self, number, boss=False, mid=False, lookup=""):
        import step
        seen = self.console.stamp
        check(seen, "请先 brief 取得可操作画面")
        for attempt in range(2):
            obs = self.get_for_read("look " + lookup) if lookup and attempt else self.get()
            frame = obs["frame"]
            check(ready(obs) and step.key(obs) == seen and self.session == obs["control"]["session"],
                  "交接画面变化，先 brief 核对")
            if mid:
                check(self.adaptive and mid_map(frame, number, self.split), "仅允许在幕中普通选路前交接")
                continue
            if boss:
                check(number == 3 and boss_gate(frame), "仅允许在第三幕第一位首领前交接")
                continue
            check(act(obs) == number and frame["screen"] == "MAP" and
                  frame["raw"]["context"]["floor"] == 0 and
                  any(op["command"]["action"] == "select_map_node" for op in frame["options"]),
                  "仅允许在新幕第一步选路前交接")
        return obs

    def start(self, recover=False, extra=False):
        import brief, step
        self.extra = extra
        settings = [self.hide, self.descriptions, extra] + ([True] if self.split else [])
        data = json.loads(self.path.read_bytes()) if self.path.exists() else {}
        if data:
            check(data.get("director") == self.director, "Director 模式不符，核对接管参数")
            check(data.get("run") == self.run and data.get("act") == self.number, "局次或接力幕次不符")
            check(data.get("boss",False) == self.boss, "接管阶段不符，请核对 --boss")
            check(data.get("adaptive",False)==self.adaptive and data.get("leg",0)==self.leg,
                  "须沿用 --adaptive 和正确段号 --leg")
            check(data.get("settings") == settings, "须沿用隐藏意图、奖励牌文和第四幕设置")
            check(data.get("phase") == "handoff" or (data.get("phase") == "playing" and recover),
                  "已有本幕进度，确认旧控制台已退出，恢复原幕用 --recover")
        else:
            check(self.number == 1 and not self.leg and not recover, "未找到交接，须从第一幕接力")
            history = self.root / "manual-trajectory.jsonl"
            check(not history.exists() or not history.stat().st_size, "本局已有操作，不能当作新局")
        self.kept = bool(data.get("kept")) and recover and data.get("phase") == "playing"
        self.log_start = self.log.stat().st_size if self.log.exists() else 0
        if recover and data.get("phase") == "playing" and (self.adaptive or self.split):
            self.defer = bool(data.get("defer"))
            self.postpone = data.get("postpone")
            if self.postpone is not None:
                p = self.postpone
                check(self.adaptive and not (self.leg or self.boss or self.defer or self.kept)
                      and isinstance(p,list) and len(p)==3 and all(type(v) is int for v in p)
                      and 0 < p[0] < p[1] <= p[0]+2 and p[2] >= 0, "暂缓记录异常")
            pos = data.get("log_start")
            check(type(pos) is int and 0 <= pos <= self.log_start, "分段日志不完整")
            self.log_start = pos
        initial = self.get()
        self.session = initial["control"]["session"]
        check(ready(initial), "首屏未就绪，请稍后重开控制台")
        if data.get("phase") == "handoff":
            check(data["stamp"] == step.key(initial) and data["receipt"] == marker(self.root),
                  "交接后的现场或记录已变，拒绝接管")
        else:
            current = act(initial)
            check(current == self.number or (recover and self.number < 3 and current == self.number+1)
                  or (recover and extra and self.number == 3 and current == 4), "现场幕次不符")
        if self.director:
            print(f"Director {self.director} · {stage(self.number,self.boss,self.leg)} · 退出后仅回报末行标志")
        # Only print the detailed graph after the existing double stamp check.
        show_map = data.get("phase") == "handoff" and not self.boss and hasattr(brief, "map_details")
        if show_map:
            self.console.handle("brief", defer_map=True)
        else:
            self.console.handle("brief")
        check(self.console.stamp == step.key(initial), "首次观察期间画面改变，请重新核对")
        if (not data and initial["frame"]["screen"] == "EVENT"
                and not (initial["frame"]["raw"].get("map") or {}).get("rows")):
            print("开场尚无连线，进入地图再查 map。")
        if data.get("phase") == "handoff":
            query = ""
            if not self.hide and hasattr(getattr(self.console, "notes", None), "lookup"):
                self.console.notes.restore(data.get("consulted"))
                query = self.console.notes.lookup(initial["frame"]["raw"], 2)
            initial = self.map_check(self.number,self.boss, bool(self.leg), lookup=query)
            if show_map:
                brief.map_details(step.public_view(initial, self.hide)["frame"], short=self.console.lean)
            print("交接核对通过，上一位的计划仅供参考。", data["plan"])
            r = data["receipt"]
            print("上段末次请求", r["count"], r["action"], r["status"], "已在交接地图，切勿重发")
        if (self.number > 1 or self.leg or recover) and initial["frame"]["raw"].get("player"):
            # The startup screen has already passed the session, stamp and map checks.
            view = step.public_view(initial, self.hide)
            for query in ("deck","relics"):
                brief.inspect(view,query)
        if recover:
            if self.kept:
                print("本局已选择由第三幕原操作者继续")
            if data.get("plan"):
                print("交接时的计划（后续以现场与新笔记为准）", data["plan"])
            self.console.handle("resume")
            self.offer()
        if not self.hide and hasattr(self.console, "notes"):
            self.console.notes.restore(data.get("consulted"))
            if data.get("phase") == "handoff" and self.console.notes.hits:
                self.console.notes.show(step.public_view(initial), handoff=True)
        marks = self.notes()
        print("已记录", "战术SL", marks.count("sl"), "技术恢复", marks.count("tech"))
        save(self.path, dict(run=self.run, act=self.number, settings=settings, boss=self.boss, phase="playing",
                             adaptive=self.adaptive, leg=self.leg, defer=self.defer, postpone=self.postpone, log_start=self.log_start,
                             kept=self.kept, plan=data.get("plan", ""),
                             consulted=data.get("consulted", {}),
                             **({"director": self.director} if self.director else {})))
        self.closed = False

    def notes(self):
        import recap
        return [m.get("kind") for m in recap.notes(self.root).get("marks", [])]

    def handoff(self, text):
        mid = self.mid_offer()
        boss = not mid and self.number == 3 and self.split and not (self.boss or self.kept)
        check(not self.closed and (self.number < 3 or boss or mid) and 1 <= len(text.strip()) <= 500,
              "交接点无效或未附 1~500 字计划")
        target = self.number if mid or boss else self.number+1
        receipt = marker(self.root)
        check(receipt["previous"] == self.number and receipt["status"] in ("completed", "pending"),
              "末次请求与幕次不符或异常，先核对日志")
        self.map_check(target,boss,mid)
        data = json.loads(self.path.read_bytes())
        check(run_id(self.root) == self.run == data["run"] and data["act"] == self.number
              and data["phase"] == "playing" and data.get("leg",0) == self.leg and marker(self.root) == receipt, "记录已变，停止交接")
        data.update(phase="handoff", act=target, boss=boss, leg=int(mid), defer=False, postpone=None, receipt=receipt, plan=text.strip(),
                    stamp=self.console.stamp)
        if not self.hide and hasattr(self.console, "notes"):
            data["consulted"] = self.console.notes.hits
        save(self.path, data)
        self.closed = True
        return f"RELAY_READY {stage(target,boss,int(mid))} after={receipt['count']}"

    def keep(self, reason="", *, later=False):
        """Continue with the same operator. No game action or new session."""
        import lean
        mid = not self.closed and self.mid_offer()
        if later and not mid:
            print("later 仅用于有后续机会的幕中提示，未选路。")
            return
        if (not later and self.director == "lean" and self.strong and self.offered
                and self.console.stamp == self.offered[0] and not reason.strip()):
            print("预计交接收益较高，输入 handoff 计划。获准留任且确有必要时用 keep 简短理由。未选路。")
            return
        if mid:
            receipt = marker(self.root)
            obs = self.map_check(self.number, mid=True)
            data = json.loads(self.path.read_bytes())
            check(data.get("phase")=="playing" and data["act"]==self.number and data.get("adaptive")
                  and not data.get("leg") and data["run"]==run_id(self.root)==self.run
                  and receipt==marker(self.root) and receipt["previous"]==self.number
                  and receipt["status"] in ("completed","pending"), "局次或记录已变")
            if later:
                ctx = obs["frame"]["raw"]["context"]
                floor = ctx["floor"]
                until = min(last_mid(ctx, self.split), floor + 2)
                if until <= floor:
                    print("最后一个幕中机会，请 handoff 或按授权 keep。未选路。")
                    return
                delay = [floor, until, int(lean.traffic(self.log, self.log_start))]
                save(self.path, dict(data, postpone=delay))
                self.postpone = delay
                self.offered = None
                print(f"暂缓至第{until}层，推进后新增约6k可提前重评。未选路。")
                return
            save(self.path,dict(data,defer=True,postpone=None))
            self.defer = True
            self.postpone = self.offered = None
            print("本幕不再提示幕中交接，未选路。换幕与双首领交接不变。")
            return
        check(self.number == 3 and self.split and not (self.boss or self.kept or self.closed),
              "仅第三幕双首领交接点可用 keep")
        old = marker(self.root)
        self.map_check(3, True)
        data = json.loads(self.path.read_bytes())
        check(data.get("phase")=="playing" and data["act"]==3 and not data.get("boss")
              and data["run"]==run_id(self.root)==self.run and old==marker(self.root)
              and old["previous"]==3 and old["status"] in ("completed","pending"), "局次或记录已变")
        save(self.path,dict(data,kept=True,postpone=None))
        self.kept = True
        self.postpone = self.offered = None
        print("继续当前阶段，未选路。当前操作者负责完成结算。")

    def handle(self, cmd):
        check(not self.closed, "控制台已交接")
        if cmd == "sl" or cmd.startswith("sl "):
            import step, tactical
            check(self.session == self.get()["control"]["session"], "原会话已变，先复核")
            fresh = tactical.restart(self.console,self.api,cmd[2:].strip(),relay=True)
            # Preserve ownership, leg, plan, notes and the original usage offset.
            self.session = fresh["control"]["session"]
            self.offered = None
            notes = getattr(self.console, "notes", None)
            automatic = getattr(self.console, "auto", True)
            self.console = self.new_console()
            self.console.auto = automatic
            if notes is not None:
                self.console.notes = notes
            self.console.handle("brief")
            if self.console.stamp != step.key(fresh):
                raise SystemExit("恢复后画面改变，停止并重新核对")
            return
        if cmd == "later":
            return self.keep(later=True)
        if cmd == "keep" or cmd.startswith("keep "):
            if ">>" in cmd or len(cmd[4:].strip()) > 120:
                print("keep 须单独提交，理由限120字。未选路。")
                return
            return self.keep(cmd[4:].strip())
        if cmd.startswith("handoff "):
            print(self.handoff(cmd[8:]))
            return
        getattr(self.console, "interact", self.console.handle)(cmd)
        self.offer()

    def offer(self):
        import lean
        f = self.console.last_frame or {}
        due = self.due(f)
        self.strong = False
        self.offered = (self.console.stamp, due) if f.get("screen") == "MAP" else None
        gate = self.split and not (self.boss or self.kept) and boss_gate(f)
        if due or gate:
            ctx = f["raw"]["context"]
            later = due and ctx["floor"] < last_mid(ctx, self.split)
            delay = min(2, last_mid(ctx, self.split) - ctx["floor"]) if later and not self.postpone else 0
            hint, self.strong = lean.advice(self.log, self.log_start, f, bool(self.director), self.split, later,
                                            delay=delay)
            if hint:
                print(hint)
            label = f"幕中交接 {self.number}.1" if due else "双首领前"
            keep = "keep 简短理由" if self.strong and self.director == "lean" else "keep"
            delay = "，暂缓用 later" if later else ""
            print(f"{label}，选路前 handoff 计划。获准留任可用 {keep}{delay}。")
        if (self.number < 3 and f.get("screen") == "MAP" and
                f["raw"]["context"].get("act") == self.number+1):
            print("已换幕，禁止选路。核对后输入 handoff 策略摘要")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--client", type=Path, required=True, help="isolated run's client directory")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--act", type=int, choices=(1,2,3))
    mode.add_argument("--next", metavar="STAGE", help="validate the reported handoff and inherit its flags under one lock")
    mode.add_argument("--resume", metavar="STAGE", help="Director only, resume the same interrupted stage")
    p.add_argument("--director", choices=("normal", "lean"), help="first Director stage only")
    p.add_argument("--after", type=int, help="required receipt count for --next")
    p.add_argument("--hide-intents", action="store_true")
    p.add_argument("--reward-text", action="store_true")
    p.add_argument("--extra-act", action="store_true", help="third player also owns optional act 4")
    p.add_argument("--split-boss",action="store_true",help="handoff again before the first of two act 3 bosses")
    p.add_argument("--boss",action="store_true",help="receive the 3B handoff")
    p.add_argument("--adaptive", action="store_true", help="allow one additional mid-act map handoff per act")
    p.add_argument("--leg", type=int, choices=(0,1), default=0, help="1 only for a mid-act recipient")
    p.add_argument("--recover", action="store_true", help="resume the same interrupted owner")
    a = p.parse_args()
    root = a.client.resolve(strict=True)
    for name in ("quick.py", "step.py", "play.py", "session.json", "pid.txt", "chains.py"):
        check((root / name).is_file(), "缺少 "+name)
    sys.path.insert(0, str(root))
    check((a.next is None)==(a.after is None), "--next 与 --after 必须成对使用")
    with owner(root, existing=a.next is not None or a.resume is not None):
        if a.director or a.resume is not None:
            from director import bind
            bind(a, root)
        if a.next is not None:
            check(a.next and a.after > 0 and not any((a.recover,a.hide_intents,a.reward_text,
                  a.extra_act,a.split_boss,a.boss,a.adaptive,a.leg)), "--next 自动沿用设置，不附加模式或恢复参数")
            from check import inspect
            inspect(root, a.next, locked=True, after=a.after)
            state = json.loads((root/".relay.json").read_bytes())
            a.director = state.get("director")
            if a.director is not None:
                from director import available, state_for
                state_for(root, a.next)
                available(root)
            a.act, a.leg, a.boss = state["act"],state.get("leg",0),state.get("boss",False)
            a.adaptive = state.get("adaptive",False)
            a.hide_intents, a.reward_text, a.extra_act = state["settings"][:3]
            a.split_boss = len(state["settings"]) == 4
            if a.director:
                print(f"已核对 {a.next} after={a.after}。中断恢复用 --resume {a.next}")
            else:
                print(f"已核对 {a.next} after={a.after}。恢复参数 --act {a.act}" +
                      "".join(f" {flag}" for enabled,flag in (
                          (a.leg,"--leg 1"),(a.boss,"--boss"),(a.adaptive,"--adaptive"),
                          (a.split_boss,"--split-boss"),(a.hide_intents,"--hide-intents"),
                          (a.reward_text,"--reward-text"),(a.extra_act,"--extra-act")) if enabled))
        import quick
        check(not a.adaptive or "h2.cost" in quick.HELP, "动态接力需要新版完整 client")
        check("end!" in quick.HELP and hasattr(quick.chains, "NOTES"), "请使用支持 end! 和 --lean 的完整新版 client")
        import play
        play.reward_text = a.reward_text and not a.hide_intents
        relay = Relay(root, play, a.act, a.hide_intents, play.reward_text, a.split_boss, a.boss,
                      adaptive=a.adaptive, leg=a.leg, director=a.director)
        cmd = "start"
        while True:
            before = time.time()
            output = io.StringIO()
            end = {}
            relay.terminal = False
            with contextlib.redirect_stdout(output):
                if cmd == "start":
                    relay.start(a.recover, a.extra_act)
                elif cmd == ".":
                    print("·")
                else:
                    try:
                        relay.handle(cmd)
                    except (OSError, RuntimeError, ValueError, IndexError, KeyError, TypeError) as exc:
                        relay.console.stamp = None
                        print(type(exc).__name__, str(exc)[:140], "先 brief 核对，勿自动重发")
                if relay.terminal and not relay.closed:
                    from director import end_flag, state_for
                    state = state_for(root, stage(a.act, a.boss, a.leg))
                    receipt = marker(root)
                    flag = end_flag(state, receipt)
                    end = dict(director_end=flag, receipt=receipt)
                    print(flag)
                    relay.closed = True
                if cmd != "." and not relay.closed:
                    print("§")
            display = output.getvalue()
            if not relay.closed and relay.console.stamp:
                import lean
                tag = lean.room_tag(relay.console.last_frame)
                if tag:
                    end["room"] = tag
            with (root / "console-sample.jsonl").open("a", encoding="utf8") as log:
                print(json.dumps(dict(submit=before, done=time.time(), command=cmd, display=display, **end),
                                 ensure_ascii=False), file=log)
            print(display, end="", flush=True)
            if relay.closed:
                return
            try:
                cmd = input().strip() or "brief"
            except EOFError:
                return
            if cmd == "quit":
                return
            if cmd == "start":
                cmd = "brief"


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
        sys.exit("未接管 · "+str(exc)[:180])
