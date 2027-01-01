"""An explicit same-room restart via the existing isolated launcher. No move selection."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import time
import uuid

import recap
import step

HERE = Path(__file__).resolve().parent
REQUEST = ".sl-request.json"
OWNER = ".sl-owner.json"
TRACK = "manual-trajectory.jsonl"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signature(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def room(raw):
    context = raw["context"]
    return {k:context.get(k) for k in ("act","floor","room_type","ascension","current_boss")}


def opening(frame, hide):
    view = step.public_view({"frame":frame}, hide)["frame"]
    # Use only the public observation and menu commands, not transient option IDs.
    return signature([view["screen"], view["raw"], [o["command"] for o in view["options"]]])


def is_opening(frame):
    """A combat can start at an untouched hand picker, before the first playable turn."""
    raw = frame.get("raw") or {}
    if (raw.get("context") or {}).get("round") != 1 or not frame.get("options"):
        return False
    if frame["screen"] == "COMBAT":
        return True
    if frame["screen"] != "CARD_SELECTION" or raw.get("decision") != "card_select":
        return False
    src = raw.get("selection_context") or {}
    cards = raw.get("cards") or []
    if (src.get("provenance") != "gui_selector" or src.get("in_combat") is not True
            or src.get("source_zone") != "hand" or src.get("purpose") not in ("combat_choice", "discard")
            or raw.get("selected_count") != 0 or raw.get("selected_indices") or not cards
            or any(k not in raw or k not in src or src[k] != raw[k]
                   for k in ("min_select", "max_select", "can_skip"))):
        return False
    # Do not sign a partial prompt. The bridge exposes one option per unselected card.
    commands = [o["command"] for o in frame["options"]]
    indices = [(cmd.get("args") or {}).get("indices") for cmd in commands if cmd["action"] == "select_cards"]
    return (all(c.get("id") and c.get("index") == i for i, c in enumerate(cards))
            and sum(cmd["action"] == "confirm_selection" for cmd in commands) == raw.get("can_confirm")
            and indices == [str(i) for i in range(len(cards))])


def combat_step(row):
    # Target and effect pickers belong to the current fight, but cannot start it.
    screen, decision = row["screen"], row["raw"].get("decision")
    return (screen in ("COMBAT", "CARD_SELECTION")
            or (screen == "TARGET_SELECTION" and decision == "choose_target")
            or (screen == "EFFECT_CHOICE" and decision == "effect_choice"))


def history(root, where, hide):
    data = (root/TRACK).read_bytes()
    lines = data.splitlines()
    require(lines and data.endswith(b"\n"), "缺完整末次回执")
    last = json.loads(lines[-1])
    require(last["status"] in ("completed","pending") and combat_step(last)
            and room(last["raw"]) == where, "末次回执不在当前战斗或状态异常")
    first = None
    for line in reversed(lines):
        row = json.loads(line)
        if room(row["raw"]) != where or not combat_step(row):
            break
        first = row
    require(first and is_opening(first),
            "首轮公开战斗画面不完整，改用人工核验")
    return dict(count=len(lines), trajectory=sha(data), opening=opening(first,hide))


def native(root, meta):
    profile = meta["profile"]
    require(re.fullmatch(r"Agent115-[0-9a-f]{32}", profile), "非独立档")
    saves = Path(os.environ["APPDATA"])/profile/"default/1/modded/profile1/saves"
    path = saves/"current_run.save"
    require(not (root/"result.run").exists() and not any((saves/"history").glob("*.run")),
            "已有原生结算，不能读档")
    require(path.is_file() and not path.is_symlink() and path.stat().st_size>0, "无原生存档")
    # Never parse the save or inspect hidden state.
    return sha(path.read_bytes())


def ownership(root):
    owner = read(root/OWNER)
    pid = int((root/"pid.txt").read_text("ascii").strip())
    require(pid > 0 and owner["pid"] == pid and re.fullmatch("[a-f0-9]{32}",owner["launch"])
            and owner["session"] == sha((root/"session.json").read_bytes()), "启动器身份不符")
    require(not (root/"stop-test").exists(), "已请求结束本局")
    return owner


def relay_key(root):
    path = root/".relay.json"
    if path.exists():
        require(read(path)["phase"]=="playing", "接力未在游玩阶段")
        return sha(path.read_bytes())
    return None


def ready(obs, *, restored=False):
    ctrl = obs["control"]
    frame = obs["frame"]
    return (ctrl.get("ready") and not ctrl.get("busy") and not ctrl.get("counter_flashing")
            and not (obs.get("operation_timing") or {}).get("in_flight")
            and frame.get("reason") in ("decision_available",None,"") and frame.get("options")
            and (is_opening(frame) if restored else frame["screen"]=="COMBAT"))


def prepare(root, obs, stamp, reason, hide, pid, relay):
    require(1 <= len(reason.strip()) <= 500, "sl 后写重打原因和准备改变的打法")
    require((root/OWNER).exists(), "本局未开启 -AllowTacticalReload，未提交")
    own = ownership(root)
    require(obs["frame"]["screen"] == "COMBAT", "只能在出牌画面发起重打，当前选择未改变")
    require(own["pid"]==int(pid) and ready(obs) and step.key(obs)==stamp, "原会话或画面已变，先核对")
    where = room(obs["frame"]["raw"])
    require(all(type(where[k]) is int for k in ("act","floor","ascension")), "幕、层或难度不明")
    meta = read(root/"session.json")
    key = relay_key(root)
    require((key is not None)==relay, "接力与普通入口不符")
    visible = step.public_view(obs,hide)["frame"]
    snapshot = dict(screen=visible["screen"],raw=visible["raw"],
                    commands=[o["command"] for o in visible["options"]])
    request = dict(owner=own, room=where, hide=hide, reason=reason.strip(), relay=key, snapshot=snapshot,
                   previous=obs["control"]["session"], stamp=stamp, created=time.time(),
                   save=native(root,meta), **history(root,where,hide))
    require(not (root/REQUEST).exists() and not (root/f"sl-{request['count']}").exists(),
            "本步已有重打请求，先核对，勿重发")
    return request


def verify(root, pid, launch, expected=None):
    data = (root/REQUEST).read_bytes()
    req = json.loads(data)
    require((not expected and 0 <= time.time()-req["created"] <= 25) or expected==sha(data),
            "请求超时或已改变")
    require(req["owner"]==ownership(root) and req["owner"]["pid"]==pid
            and req["owner"]["launch"]==launch, "并非当前启动器持有的游戏")
    require(req["save"]==native(root,read(root/"session.json")), "原生存档有变化")
    require(req["relay"]==relay_key(root), "接力阶段有变化")
    require(all(req[k]==v for k,v in history(root,req["room"],req["hide"]).items()),
            "操作记录发生变化")
    require(not (root/f"sl-{req['count']}").exists(), "该边界已留档")
    return req, sha(data)


def archive(root, pid, launch, expected):
    req, _ = verify(root,pid,launch,expected)
    dest = root/f"sl-{req['count']}"
    dest.mkdir()
    for name in ("save","trajectory"):
        (dest/(name+".sha256")).write_text(req[name],encoding="ascii")
    if req["relay"]:
        (dest/"relay-at-stop.json").write_bytes((root/".relay.json").read_bytes())
    for name in ("stdout.log","stderr.log","trial.log","pid.txt",OWNER,REQUEST):
        if not (root/name).exists():
            continue
        # PowerShell may briefly hold a redirected log after the game process exits.
        # Never retry verification, game actions or an identity-file error.
        for attempt in range(31):
            try:
                (root/name).rename(dest/name)
                break
            except PermissionError as exc:
                if (not name.endswith(".log") or getattr(exc, "winerror", None) != 32
                        or attempt == 30):
                    raise
                time.sleep(.1)
    return dest


def publish(root, req):
    # The unique temporary file and no-overwrite link prevent racing submissions.
    tmp = root/(".sl-"+uuid.uuid4().hex+".tmp")
    try:
        tmp.write_text(json.dumps(req,ensure_ascii=False),"utf8")
        os.link(tmp, root/REQUEST)
    finally:
        tmp.unlink(missing_ok=True)


def verify_opening(root, req, obs):
    require(ready(obs, restored=True) and obs["control"].get("session") and obs["control"]["session"]!=req["previous"],
            "未收到新会话的首轮出牌或初始换牌画面")
    require(room(obs["frame"]["raw"])==req["room"] and opening(obs["frame"],req["hide"])==req["opening"],
            "房间、起手、状态或菜单不匹配，停止操作")
    require(sha((root/TRACK).read_bytes())==req["trajectory"] and req["relay"]==relay_key(root),
            "接力状态或操作前缀变化")


def reconnect(root, req, api, timeout=65):
    deadline = time.monotonic()+timeout
    reward = api.reward_text
    conflict = None
    while time.monotonic()<deadline:
        if (root/"stop-test").exists():
            raise ValueError("本局已请求关闭")
        if (root/".sl-error.json").exists():
            raise ValueError("启动器拒绝请求，查启动器输出")
        try:
            new = ownership(root)
            if new["launch"]!=req["owner"]["launch"]:
                require(new["pid"]!=req["owner"]["pid"] and new["session"]==req["owner"]["session"]
                        and read(root/f"sl-{req['count']}"/REQUEST)==req, "启动器或归档不符")
                importlib.reload(api)
                api.reward_text = reward
                require(int(api.pid)==new["pid"], "新的连接 PID 不符")
                # The port may answer before the restored scene can be observed.
                # Retry only this read under the original deadline. Never republish.
                try:
                    obs = api.get(ready=True)
                except api.ObservationConflict as exc:
                    conflict = str(exc)[:100]
                else:
                    if obs["control"].get("ready") or obs["frame"]["screen"]=="GAME_OVER":
                        verify_opening(root,req,obs)
                        return obs
        except (FileNotFoundError, ConnectionError, json.JSONDecodeError):
            pass
        except OSError as exc:
            # urllib wraps startup connection refusal. Retry reads only.
            if not isinstance(getattr(exc, "reason", None), ConnectionError):
                raise
        time.sleep(max(0, min(.25, deadline-time.monotonic())))
    raise ValueError("未在限时内核实续局" + (f"，曾遇到 {conflict}" if conflict else ""))


def restart(console, api, reason, *, relay=False):
    first = api.get(ready=True)
    req = prepare(HERE,first,console.stamp,reason,console.hide,api.pid,relay)
    again = api.get(ready=True)
    require(ready(again) and step.key(again)==req["stamp"], "画面改变，未请求读档")
    console.stamp = None
    publish(HERE,req)
    try:
        new = reconnect(HERE,req,api)
        marks = recap.notes(HERE)["marks"]
        if not any(m.get("kind")=="sl" and m.get("after")==req["count"] for m in marks):
            recap.annotate("mark sl "+req["reason"],first,root=HERE)
        print(f"SL 已复核 · 第{req['count']}步后，原房间起手、轨迹前缀一致")
        return new
    except Exception as exc:
        # Never return control to a stale console, even when the launcher is still waiting.
        raise SystemExit(f"读档请求已提交，核验中断 · {str(exc)[:130]}。核对归档和标记，勿重发") from exc


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase",choices=("verify","archive"))
    parser.add_argument("pid",type=int)
    parser.add_argument("launch")
    parser.add_argument("digest",nargs="?")
    args = parser.parse_args()
    if args.phase=="verify":
        print(verify(HERE,args.pid,args.launch)[1])
    else:
        require(args.digest, "缺请求摘要")
        print(archive(HERE,args.pid,args.launch,args.digest).name)
