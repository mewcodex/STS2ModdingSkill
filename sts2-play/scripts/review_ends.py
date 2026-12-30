"""离线复核单人手选轨迹。只看公开操作和牌面，不解读意图或推导隐藏信息。"""

import argparse
from collections import Counter
import heapq
import json
from pathlib import Path
import sys


def records(path):
    with path.open(encoding="utf-8-sig") as stream:
        for n, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError(f"L{n} JSON 不完整") from None
            if not (
                isinstance(row, dict)
                and isinstance(row.get("raw"), dict)
                and isinstance(row.get("action"), dict)
                and row["action"].get("action")
            ):
                raise ValueError(f"L{n} 缺少单人手选记录")
            raw = row["raw"]
            if (
                any(
                    raw.get(k) is not None and not isinstance(raw[k], dict)
                    for k in ("context", "player", "selection_context")
                )
                or not isinstance(row["action"].get("args") or {}, dict)
                or not isinstance(row["action"]["action"], str)
            ):
                raise ValueError(f"L{n} 记录格式错误")
            yield n, row


def boundaries(path):
    """Only trust marks paired with this client's session and conventional file."""
    note, session = path.with_name(".play-notes.json"), path.with_name("session.json")
    if path.name != "manual-trajectory.jsonl" or not note.exists() or not session.exists():
        return None
    data, meta = json.loads(note.read_bytes()), json.loads(session.read_bytes())
    if not isinstance(meta, dict) or not isinstance(data, dict):
        raise ValueError("本局会话或标记格式错误")
    identity = [meta.get(k) for k in ("profile", "character", "seed")]
    if not all(identity) or identity != data.get("run"):
        return None
    marks = data.get("marks", [])
    if not isinstance(marks, list) or not all(isinstance(m, dict) for m in marks):
        raise ValueError("本局标记格式错误")
    cuts = [m.get("after") for m in marks if m.get("kind") in ("sl", "tech")]
    if not all(type(n) is int and n >= 0 for n in cuts):
        raise ValueError("本局恢复记录缺少有效行号")
    return set(cuts)


def position(row):
    c = row["raw"].get("context") or {}
    if (
        row.get("screen") == "CARD_SELECTION"
        and (row["raw"].get("selection_context") or {}).get("in_combat") is False
    ):
        return
    key = tuple(c.get(k) for k in ("act", "floor", "round"))
    if row.get("screen") in ("COMBAT", "CARD_SELECTION") and all(type(v) is int for v in key) and key[-1] > 0:
        return key


def label(item):
    return item.get("name") or item.get("id") or "?"


def selected(raw, args):
    context = raw.get("selection_context") or {}
    source = "/".join(str(context[k]) for k in ("purpose", "source_zone") if context.get(k))
    cards = raw.get("cards") or []
    items = []
    for token in str(args.get("indices", "?")).split(","):
        token = token.strip()
        if token.isdecimal() and int(token) < len(cards):
            card = cards[int(token)]
            if card.get("index", int(token)) == int(token):
                token += " " + label(card)
        items.append(token)
    return " ".join(filter(None, ("选牌", source, ", ".join(items))))


def chosen(row):
    action = row["action"]
    args = action.get("args") or {}
    kind = action["action"]
    if kind == "play_card":
        slot = args.get("card_index")
        hand = row["raw"].get("hand") or []
        if type(slot) is int and 0 <= slot < len(hand):
            kind = f"h{slot} {label(hand[slot])}"
    elif kind == "use_potion":
        slot = args.get("potion_index", "?")
        potions = (row["raw"].get("player") or {}).get("potions") or []
        potion = next((p for p in potions if p and p.get("index") == slot), None)
        kind = f"用药 p{slot}" + (f" {label(potion)}" if potion else "")
    elif kind == "select_cards":
        kind = selected(row["raw"], args)
    elif kind == "panel_action":
        kind = f"{args.get('panel')}/{args.get('button')}"
    target = args.get("target_index")
    if target == -1 and action["action"] == "play_card":
        target = "自"
    return kind + (f" →{target}" if target is not None else "")


def available(row):
    if not row.get("options"):
        return "缺选项记录"
    hand = row["raw"].get("hand") or []
    slots, other = {}, {}
    for option in row.get("options") or []:
        cmd = option["command"]
        action = cmd["action"]
        index = (cmd.get("args") or {}).get("card_index")
        if action == "play_card" and isinstance(index, int) and 0 <= index < len(hand):
            slots[index] = label(hand[index])
        elif action == "panel_action":
            args = cmd.get("args") or {}
            other[f"{args.get('panel')}/{args.get('button')}"] = None
        elif action != "end_turn":
            other[action] = None
    cards = " ".join(f"{i}{name}" for i, name in sorted(slots.items()))
    return " ".join(filter(None, (cards, *other)))


def held(row):
    counts = Counter(label(c) for c in row["raw"].get("hand") or [] if c.get("type") in ("Status", "Curse"))
    if not counts:
        return ""
    return " · 状态/诅咒 " + " ".join(f"{k}×{v}" if v > 1 else k for k, v in counts.items())


def describe(row, number, show_all=False):
    if (row.get("action") or {}).get("action") != "end_turn":
        return
    data = row["raw"]
    ctx, player = data.get("context") or {}, data.get("player") or {}
    actions, energy = available(row), ctx.get("energy")
    if not show_all and not actions and energy == 0:
        return
    # Never read intents or derive damage from hidden information.
    enemies = " ".join(f"{e.get('hp')}/{e.get('block')}" for e in data.get("enemies") or [])
    return (
        f"L{number} F{ctx.get('floor')} R{ctx.get('round')} {row.get('status', '?')} "
        f"{energy}费 我血/盾 {player.get('hp')}/{player.get('block')} "
        f"敌血/盾 {enemies} 可选 {actions or '仅结束'}"
    )


def turns(rows, cuts):
    """Group contiguous decision frames. A submitted end also closes extra turns."""
    group = []
    for n, row in rows:
        pos = position(row)
        if group and (
            pos != group[-1][2]
            or group[-1][0] in cuts
            or n != group[-1][0] + 1
            or not same_room(group[-1][1], row)
            or group[-1][1]["action"]["action"] == "end_turn"
        ):
            yield group, (n, row, pos)
            group = []
        if pos:
            group.append((n, row, pos))
    if group:
        yield group, None


def same_room(a, b):
    first, second = (x["raw"].get("context") or {} for x in (a, b))
    return all(first.get(k) == second.get(k) for k in ("room_type", "current_boss"))


def next_hp(group, following, cuts):
    n, end, (act, floor, turn) = group[-1]
    if (
        end["action"]["action"] != "end_turn"
        or n in cuts
        or not following
        or end.get("status") != "completed"
        or end.get("screen") != "COMBAT"
    ):
        return
    next_n, after, pos = following
    if next_n != n + 1 or pos != (act, floor, turn + 1) or not same_room(end, after):
        return
    before_hp, after_hp = [(x["raw"].get("player") or {}).get("hp") for x in (end, after)]
    if type(before_hp) is int and type(after_hp) is int:
        return before_hp, after_hp


def losses(groups, cuts, counts):
    for group, following in groups:
        n, end, (act, floor, turn) = group[-1]
        if end["action"]["action"] != "end_turn":
            continue
        counts["结束"] += 1
        pair = next_hp(group, following, cuts)
        if not pair:
            continue
        before_hp, after_hp = pair
        next_n = following[0]
        counts["可比"] += 1
        if before_hp <= after_hp:
            continue
        counts["净降"] += 1
        last = next(
            (f"L{i} {chosen(x)}" for i, x, _ in reversed(group) if x["action"]["action"] == "play_card"),
            "无出牌记录",
        )
        menu = available(end) or "仅结束"
        delta = before_hp - after_hp
        energy = end["raw"]["context"].get("energy", "?")
        yield delta, (
            f"L{n}→{next_n} 第{act}幕 F{floor} R{turn} 血{before_hp}→{after_hp} "
            f"(-{delta}) 留{energy}费 可选 {menu}{held(end)} · 末次出牌请求 {last}"
        )


def details(raw):
    # Never use per-target previews, enemy moves or draw order in an audit.
    if raw.get("hand"):
        print("  手牌基础值，不含目标修正。能否打出看本行可选项。")
        for slot, card in enumerate(raw["hand"]):
            cost = "X" if card.get("costs_x") else card.get("cost", "?")
            star = "X" if card.get("star_costs_x") else card.get("star_cost")
            stats = card.get("stats") or {}
            parts = [f"h{slot}", label(card), str(card.get("type", "")), f"@{cost}"]
            if star:
                parts.append(f"星{star}")
            if card.get("affliction"):
                parts.append(f"{card['affliction']}×{card.get('affliction_amount', '?')}")
            parts.extend(f"{k}={stats[k]}" for k in ("damage", "hitcount", "block", "cards") if k in stats)
            print("  " + " ".join(parts))
    player = raw.get("player") or {}
    for key, name, count in (
        ("powers", "自身状态", "amount"),
        ("relics", "遗物", "counter"),
        ("potions", "药水", None),
    ):
        items = []
        for x in player.get(key) or []:
            if not x:
                continue
            slot = f"p{x.get('index', '?')} " if key == "potions" else ""
            suffix = f"×{x[count]}" if count and x.get(count) is not None else ""
            items.append(slot + label(x) + suffix)
        if items:
            print(f"  {name} " + " ".join(items))


def show_turn(groups, line, cuts, detail=False):
    for group, following in groups:
        if group[0][0] > line:
            break
        if group[-1][0] < line:
            continue
        act, floor, turn = group[0][2]
        print(f"第{act}幕 F{floor} R{turn} · 提交前状态，h 和可选牌数字为手牌槽，pending 另核对回执")
        for n, x, _ in group:
            if x["action"]["action"] == "end_turn":
                print(describe(x, n, True) + held(x))
            else:
                raw = x["raw"]
                p = raw.get("player") or {}
                choices = f" · 可选 {available(x) or '仅结束'}" if x.get("screen") == "COMBAT" else ""
                print(
                    f"L{n} {x.get('status', '?')} 血/盾 {p.get('hp')}/{p.get('block')} "
                    f"{raw['context'].get('energy', '?')}费 {chosen(x)}{choices}{held(x)}"
                )
            if n == line and detail:
                details(x["raw"])
        pair = next_hp(group, following, cuts)
        if pair:
            print(f"停手至下轮首屏 血{pair[0]}→{pair[1]}（含回血）")
        else:
            print("本段没有可直接比较的停手与下轮首屏。")
        return
    raise ValueError(f"L{line} 不在有幕、层、回合记录的战斗或选牌画面内")


def line_number(value):
    if value.startswith(("L", "l")):
        value = value[1:]
    if not value.isdecimal():
        raise argparse.ArgumentTypeError("需要正整数行号，如 L42")
    return int(value)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path, help="manual-trajectory.jsonl")
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--all", action="store_true", help="包括零费且无其他操作的结束请求")
    modes.add_argument(
        "--losses", type=int, metavar="N", help="列出停手后至紧邻下一轮首次观察净掉血最多的 N 次"
    )
    modes.add_argument(
        "--turn", type=line_number, metavar="L", help="查看指定行所在回合的提交顺序，如 L42，行号从 1 开始"
    )
    cli.add_argument(
        "--detail", action="store_true", help="配合 --turn，仅展开指定行的手牌基础值、自身状态、遗物和药水"
    )
    args = cli.parse_args()
    if args.detail and args.turn is None:
        cli.error("--detail 需要 --turn 行号")
    rows = records(args.path)
    if args.losses is None and args.turn is None:
        for i, row in rows:
            if text := describe(row, i, args.all):
                print(text)
        return
    if args.turn == 0 or (args.losses is not None and args.losses < 1):
        cli.error("数量和行号应为正整数")
    cuts = boundaries(args.path)
    if cuts is None:
        print("缺少匹配的本局标记，需另核对重打和重连分界。", file=sys.stderr)
        cuts = set()
    groups = turns(rows, cuts)
    if args.turn:
        show_turn(groups, args.turn, cuts, args.detail)
        return
    counts = Counter()
    for _, entry in heapq.nlargest(args.losses, losses(groups, cuts, counts), key=lambda x: x[0]):
        print(entry)
    print(
        f"结束 {counts['结束']} 次，可比 {counts['可比']} 次，净降 {counts['净降']} 次。"
        "含重打尝试，跳过未确认、跨标记或未紧邻下一轮的结束。净变化含回血，不能直接归因。",
        file=sys.stderr,
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
