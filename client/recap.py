"""Per-run notes, live resumption and offline summaries. No bridge imports."""
import argparse
from collections import Counter
import json
import re
from pathlib import Path
import time

HERE = Path(__file__).resolve().parent
MARKS = ("sl", "tech", "pause", "compact")


def load(path):
    return json.loads(path.read_bytes()) if path.exists() else {}


def session(root):
    meta = load(root / "session.json")
    return [meta.get(k) for k in ("profile", "character", "seed")]


def records(root):
    path = root / "manual-trajectory.jsonl"
    if path.exists():
        with path.open("rb") as f:
            for line in f:
                yield json.loads(line)


def notes(root):
    data = load(root / ".play-notes.json")
    if data.get("run") != session(root):
        return {"run": session(root), "marks": []}
    return data


def annotate(command, view, root=HERE):
    kind, _, text = command.partition(" ")
    mark = None
    if kind == "mark":
        mark, _, text = text.partition(" ")
        if mark not in MARKS:
            raise ValueError("mark sl|tech|pause|compact 原因")
    if not 1 <= len(text.strip()) <= 500:
        raise ValueError("附 1~500 字说明")
    data = notes(root)
    if not all(data["run"]):
        raise ValueError("缺少本局身份，不能保存笔记")
    ctx = (view["frame"].get("raw") or {}).get("context") or {}
    entry = dict(floor=ctx.get("floor"), at=time.time(), text=text.strip())
    if mark:
        path = root / "manual-trajectory.jsonl"
        # The trajectory is created on the first action, after startup recovery.
        try:
            with path.open("rb") as f:
                count = sum(1 for _ in f)
        except FileNotFoundError:
            count = 0
        entry.update(after=count, kind=mark)
        data["marks"].append(entry)
    else:
        data["plan"] = entry
    tmp = root / ".play-notes.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(root / ".play-notes.json")
    print("已记", mark or "计划", entry.get("after", ""))


def resume(view=None, root=HERE):
    data = notes(root)
    p = data.get("plan") or {}
    print(data["run"][1] or "?", "计划@F", p.get("floor", "?"), p.get("text", "未记"))
    if view:
        ctx = (view["frame"].get("raw") or {}).get("context") or {}
        print("A", ctx.get("ascension"), "幕", ctx.get("act"))
    describe_marks(data)
    path = root / "manual-trajectory.jsonl"
    if path.exists() and path.stat().st_size:
        with path.open("rb") as f:
            size = f.seek(0, 2)
            length = 16384
            while True:
                f.seek(max(0, size-length))
                tail = f.read().splitlines()
                if len(tail) > 1 or length >= size:
                    break
                length *= 2
        last = json.loads(tail[-1])
        if view is None:
            raw = last.get("raw") or {}
            ctx = raw.get("context") or {}
            player = raw.get("player") or {}
            print("离线 · 末次操作前，禁止据此提交", "幕", ctx.get("act"), "F", ctx.get("floor"),
                  "R", ctx.get("round"), "HP", player.get("hp"), "金币", player.get("gold"),
                  "首领", " → ".join(b.get("id", "?") for b in ctx.get("bosses") or []) or "?")
        print("末次请求", last["screen"], last["action"]["action"],
              last["action"].get("args", {}), "回执", str(last["status"])[:50], "以当前画面为准")


def describe_marks(data):
    marks = data["marks"]
    count = Counter(e["kind"] for e in marks)
    print("已标记", " ".join(f"{k}={count[k]}" for k in MARKS) if marks else "无，不能据此认定无 SL")
    for m in marks[-2:]:
        print(f"L{m['after']} 后" if m["after"] else "首步前", m["kind"], m["text"][:100])


def report(root, detail=False):
    data = notes(root)
    describe_marks(data)
    uses, status = Counter(), Counter()
    total = bad_clock = 0
    pending_plays = {}
    for row in records(root):
        total += 1
        t = [row.get(k) for k in ("observed_at", "time", "ack_at")]
        bad_clock += not (all(type(v) in (int, float) for v in t) and 0 < t[0] <= t[1] <= t[2])
        state = row.get("status")
        status[state if state in ("completed", "pending") else "other"] += 1
        cmd = row.get("action") or {}
        if cmd.get("action") == "play_card":
            cards = (row.get("raw") or {}).get("hand") or []
            i = (cmd.get("args") or {}).get("card_index")
            c = cards[i] if type(i) is int and 0 <= i < len(cards) else {}
            name = c.get("name") or c.get("id") or "?"
            name += "+" if c.get("upgraded") and not re.search(r"\+\d*$", name) else ""
            if state == "completed":
                uses[name] += 1
            else:
                pending_plays.setdefault(name, []).append(f"L{total}")
    print("轨迹", total, dict(status), "计时异常", bad_clock)
    print("完成的手选出牌（含重打）", sum(uses.values()), "另有待核实", sum(map(len, pending_plays.values())),
          " ".join(f"{name}×{n}" for name, n in uses.most_common(None if detail else 8)))
    if detail:
        for name, lines in pending_plays.items():
            print("待核实", name, " ".join(lines))
    doc = load(root / "result.run")
    if not doc:
        print("无 result.run，胜负未核实")
        return
    players = doc.get("players") or []
    _, role, seed = data["run"]
    if (len(players) != 1 or not seed or not role or doc.get("seed") != seed
            or players[0].get("character","").removeprefix("CHARACTER.") != role.removeprefix("CHARACTER.")):
        raise ValueError("角色、种子或单人战绩不匹配")
    deck = players[0].get("deck") or []
    points = [pt for act in doc["map_point_history"] for pt in act]
    fights = Counter()
    unharmed = ambiguous = 0
    for point in points:
        rooms = [v for v in point["rooms"] if v["room_type"] in ("monster", "elite", "boss")]
        fights.update(v["room_type"] for v in rooms)
        damage = point["player_stats"][0].get("damage_taken")
        if rooms and (len(point["rooms"]) != 1 or damage is None):
            ambiguous += len(rooms)
        elif rooms and damage == 0:
            unharmed += 1
    last = points[-1]["player_stats"][0] if points else {}
    print("原生", seed, role, doc.get("build_id"), doc.get("game_mode"),
          "A", doc["ascension"], "胜", doc["win"], "放弃", doc["was_abandoned"],
          "终点", points[-1]["rooms"][-1].get("model_id") if points and points[-1]["rooms"] else "?",
          "HP", last.get("current_hp"), "/", last.get("max_hp"), "牌组", len(deck))
    print("战斗", sum(fights.values()), dict(fights), "确认无伤", unharmed, "伤害无法单列", ambiguous)
    if detail:
        for key in ("deck", "relics"):
            entries = Counter(c["id"] + "+" * c.get("current_upgrade_level", 0)
                              for c in players[0].get(key) or [])
            print(key, " ".join(f"{k}×{n}" for k, n in entries.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path, nargs="?", default=HERE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true", help="Full hand-play counts, final deck and relics")
    mode.add_argument("--resume", action="store_true", help="Last pre-action facts and plan, offline only")
    args = parser.parse_args()
    if args.resume:
        resume(root=args.client)
    else:
        report(args.client, args.all)
