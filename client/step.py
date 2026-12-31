"""Show or execute exactly one explicitly selected bridge option. No policy or retries."""
import argparse
import hashlib
import json


def public_view(obs, hide_intents=False):
    """Prepare enemy intents for display without changing the signed observation."""
    frame = obs["frame"]
    raw = frame.get("raw") or {}
    if hide_intents and "card_text" in obs:
        obs = {k: v for k, v in obs.items() if k != "card_text"}
    if not raw.get("enemies"):
        return obs

    def obscured(unit):
        if unit.get("intent_visible") is False or unit.get("intent_hidden"):
            return True
        return any(marker in str(power.get("id") or power.get("name", "")).upper()
                   for power in unit.get("powers") or []
                   for marker in ("HIDDEN_INTENT", "HIDE_INTENT", "INTENT_HIDDEN"))

    hide_all = hide_intents or obscured(raw) or obscured(raw.get("player") or {})
    enemies = []
    for enemy in raw["enemies"]:
        public = enemy.copy()
        # Internal move identifiers can reveal even a previously concealed move.
        public.pop("current_move", None)
        public.pop("public_move_history", None)
        if "intents" in public and (hide_all or obscured(enemy)):
            public["intents"] = [{"type": "未知", "damage": None, "hits": None}]
        enemies.append(public)
    if obs.get("card_text") and any(
        not e.get("intents") or any(a.get("type") in (None, "未知", "Unknown") for a in e["intents"])
        for e in enemies
    ):
        obs = {k: v for k, v in obs.items() if k != "card_text"}
    return {**obs, "frame": {**frame, "raw": {**raw, "enemies": enemies}}}


def key(obs):
    ctrl = obs["control"]
    frame = obs["frame"]
    data = [ctrl["session"], ctrl["revision"], frame["screen"], frame["options"], frame.get("raw")]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def choice(obs, stamp, index):
    if not obs["control"]["ready"] or stamp != key(obs):
        raise ValueError("Observation changed or not ready. Inspect again.")
    options = obs["frame"]["options"]
    if not 0 <= index < len(options):
        raise ValueError("Invalid menu index")
    return options[index]


def resolve(obs, stamp, token):
    """Resolve one explicit CLI choice. Never fall back to a different action."""
    if not obs["control"]["ready"] or key(obs) != stamp:
        raise ValueError("Observation changed or not ready. Inspect again.")
    options = obs["frame"]["options"]
    if token == "end":
        matches = [op for op in options if op["command"]["action"] == "end_turn"]
    elif token.startswith("play:"):
        parts = token.split(":", 3)
        frame = obs["frame"]
        raw = frame.get("raw") or {}
        hand = raw.get("hand") or []
        if (len(parts) != 4 or frame["screen"] != "COMBAT" or
                not parts[1].isdecimal() or int(parts[1]) >= len(hand)):
            raise ValueError("用 play:手牌槽:目标:牌名，目标填敌人编号、自或 -")
        index, target, name = int(parts[1]), parts[2], parts[3]
        card = hand[index]
        if (card.get("index", index) != index or not name or name not in (card.get("name"), card.get("id"))
                or card.get("can_play") is False):
            raise ValueError("手牌槽、牌名或可用性不符，未提交")
        args = {"card_index":index}
        if target == "自":
            args["target_index"] = -1
        elif target.isdecimal() and int(target) < len(raw.get("enemies") or []):
            args["target_index"] = int(target)
        elif target != "-":
            raise ValueError("目标无效，未提交")
        matches = [op for op in options if op["command"]["action"] == "play_card"
                   and op["command"].get("args") == args]
    elif token.startswith("card:"):
        _, index, name = token.split(":", 2)
        cards = (obs["frame"].get("raw") or {}).get("cards") or []
        if not index.isdecimal() or int(index) >= len(cards):
            raise ValueError("Card is missing. Inspect again.")
        card = cards[int(index)]
        if not name or name not in (card.get("name"), card.get("id")):
            if (name and card.get("upgraded") is True and card.get("name") == name + "+"
                    and card.get("id") and obs["frame"]["screen"] == "CARD_SELECTION"):
                raise ValueError(f"未选。当前为 {name}+，核对后用 card:{index}:{card['id']}")
            raise ValueError("Card identity changed. Inspect again.")
        matches = [op for op in options if op["command"]["action"] == "select_cards"
                   and str((op["command"].get("args") or {}).get("indices")) == index]
    else:
        selected = choice(obs, stamp, int(token))
        action = selected["command"]["action"]
        if action == "end_turn":
            raise ValueError("Use end explicitly to end the turn.")
        if action == "select_cards":
            indices = str((selected["command"].get("args") or {}).get("indices", ""))
            if indices.isdecimal() and (obs["frame"].get("raw") or {}).get("cards"):
                cards = obs["frame"]["raw"]["cards"]
                if int(indices) < len(cards):
                    card = cards[int(indices)]
                    raise ValueError(f"单选用 card:{indices}:{card.get('id') or card.get('name')}，先核对牌名")
                raise ValueError("单选用 card:编号:完整名")
        return selected
    if len(matches) != 1:
        raise ValueError("Expected exactly one legal action. Inspect again.")
    return matches[0]


def boss_line(view):
    """Display the current map's public lineup, independent of action indices."""
    raw = view["frame"].get("raw") or {}
    ctx = raw.get("context") or {}
    if not ctx:
        return ""
    bosses = ctx.get("bosses") or (raw.get("map") or {}).get("bosses") or []
    ids = [b.get("id") or "?" for b in bosses]
    double = ctx.get("act") == 3 and (ctx.get("ascension") or 0) >= 10
    if not ids and not double:
        return ""
    if double and len(ids) < 2:
        # The legacy boss field can still point at boss one during boss two.
        ids = (ids or [(ctx.get("boss") or {}).get("id") or "?"]) + ["?"]
    line = "本幕首领 " + " → ".join(ids)
    if ctx.get("current_boss"):
        line += "  当前交战 " + ctx["current_boss"]
    if "?" in ids:
        line += "  首领信息不完整，请核对游戏地图和桥接版本"
    return line


END_DAMAGE = {"CARD.WITHER":"凋萎", "CARD.INFECTION":"感染", "CARD.BURN":"灼伤"}


def panel_index(frame):
    """Match every registered button to this screen's exact menu and targets, or fail closed."""
    raw = frame.get("raw") or {}
    panels = raw.get("combat_panels")
    if frame["screen"] != "COMBAT" or not isinstance(panels, list) or not panels:
        return None
    seen, index = set(), {}
    for panel in panels:
        if (not isinstance(panel, dict) or set(panel) != {"id", "buttons", "gauges"}
                or not isinstance(panel["id"], str) or not panel["id"] or panel["id"] in seen
                or not isinstance(panel["buttons"], list) or not panel["buttons"]
                or not isinstance(panel["gauges"], list)):
            return None
        seen.add(panel["id"])
        ids = set()
        for obj in panel["gauges"] + panel["buttons"]:
            if (not isinstance(obj, dict) or not isinstance(obj.get("id"), str) or not obj["id"]
                    or obj["id"] in ids or not isinstance(obj.get("name"), str) or not obj["name"]):
                return None
            ids.add(obj["id"])
        for gauge in panel["gauges"]:
            if (set(gauge) - {"id","name","value","maximum"} or type(gauge.get("value")) is not int
                    or gauge.get("maximum") is not None and type(gauge["maximum"]) is not int):
                return None
        for b in panel["buttons"]:
            if (set(b) != {"id","name","description","ready","targeted"}
                    or type(b["ready"]) is not bool or type(b["targeted"]) is not bool
                    or not isinstance(b["description"], str)):
                return None
            index[panel["id"], b["id"]] = (b, [])
    for i, opt in enumerate(frame["options"]):
        cmd = opt["command"]
        if cmd["action"] != "panel_action":
            continue
        a = cmd.get("args") or {}
        if (not isinstance(a.get("panel"), str) or not isinstance(a.get("button"), str)
                or (a["panel"], a["button"]) not in index):
            return None
        b, choices = index[a["panel"], a["button"]]
        if not b["ready"] or set(a) != ({"panel","button","target_index"} if b["targeted"] else {"panel","button"}):
            return None
        if b["targeted"] and (type(a["target_index"]) is not int
                              or not -1 <= a["target_index"] < len(raw.get("enemies") or [])):
            return None
        choices.append((i, a))
    if any(b["ready"] != bool(choices) or len({a.get("target_index") for _,a in choices}) != len(choices)
           for b, choices in index.values()):
        return None
    return index


def combat_checks(view, *, dense=False, checked_damage=False):
    """Display public counters and legal hand slots. Never decide or send a move."""
    frame = view["frame"]
    raw = frame.get("raw") or {}
    if frame["screen"] != "COMBAT":
        return
    hand = raw.get("hand") or []
    if (raw.get("fool") or {}).get("available_arrows") == 0:
        shots = [i for i, card in enumerate(hand) if card.get("shoot")]
        if shots:
            yield (f"无可用箭 h{slot_ranges(shots)} 不计射击" if dense
                   else f"无可用箭 · hand{shots} 有射击标签，出牌前核对箭源，别把射击伤害计入斩杀")
    for enemy in raw.get("enemies") or []:
        for power in enemy.get("powers") or []:
            pid = power.get("id")
            value = power.get("visible_amount")
            if pid == "POWER.SANDPIT_POWER":
                # Older bridges only report the actual countdown for Sandpit.
                if value is None:
                    value = power.get("amount")
                escape = [i for i, c in enumerate(hand) if c.get("id") == "CARD.FRANTIC_ESCAPE"]
                note = f" · 狂乱逃离 hand{escape}" if escape else ""
                yield f"沙坑 {value if value is not None else '?'} · 归零致死，格挡无效{note}"
            elif pid == "POWER.WITHERING_PRESENCE_POWER":
                # amount is the period, not the number of plays remaining.
                left = value if value is not None else "?"
                yield (f"距凋萎{left}张，计额外出牌" if dense
                       else f"凋萎存在 · 距触发 {left} 张，检查额外出牌")
    for power in (raw.get("player") or {}).get("powers") or []:
        pid = power.get("id")
        if pid == "POWER.SLOTH_POWER":
            used = power.get("visible_amount")
            cap = power.get("amount")
            if used is not None and cap is not None:
                yield f"懒惰 · 本轮已出 {used}/{cap} 张"
            else:
                yield "懒惰 · 核对本轮已出张数和上限"
        elif pid == "POWER.TENDER_POWER":
            yield "柔嫩 · 出牌后重看力量、敏捷和后续多段"
    for cid, name in END_DAMAGE.items():
        if checked_damage and cid in ("CARD.BURN", "CARD.INFECTION"):
            continue
        amounts = [(c.get("stats") or {}).get("damage") for c in hand if c.get("id") == cid]
        if amounts:
            parts = "+".join(str(x) if type(x) is int else "?" for x in amounts)
            if len(amounts) > 1 and all(type(x) is int for x in amounts):
                parts += f"={sum(amounts)}"
            yield f"回合末{name}面值 {parts}" + ("" if dense else "，另核对来伤与盾")
    if any(c.get("affliction") == "AFFLICTION.TAINTED" for c in hand):
        for i, enemy in enumerate(raw.get("enemies") or []):
            power = next((p for p in enemy.get("powers") or [] if p.get("id") == "POWER.VITAL_SPARK_POWER"), None)
            if not power:
                continue
            n = power.get("visible_amount")
            if n is None:
                n = power.get("amount")
            hits = [a.get("hits") for a in enemy.get("intents") or [] if a.get("damage") is not None]
            if type(n) is int and n > 0 and hits and all(type(h) is int and h > 0 for h in hits):
                yield (f"污染→敌{i}力+{n}×{sum(hits)}段" if dense else
                       f"每打污染牌核对敌{i}力量 +{n}×{sum(hits)}段，修正前约+{n*sum(hits)}")
    if (raw.get("context") or {}).get("energy") == 0:
        slots = set()
        buttons = set()
        for opt in frame.get("options") or []:
            cmd = opt.get("command") or {}
            i = (cmd.get("args") or {}).get("card_index")
            if cmd.get("action") == "play_card" and isinstance(i, int) and 0 <= i < len(hand):
                slots.add(i)
            elif cmd.get("action") == "panel_action":
                args = cmd.get("args") or {}
                buttons.add(f"{args.get('panel')}/{args.get('button')}")
        if buttons:
            yield ("E0仍有面板动作" if dense else "能量为 0，仍有面板动作 · " + "、".join(sorted(buttons)))
        if slots:
            yield (f"E0仍能出 h{slot_ranges(sorted(slots))}，查代价" if dense
                   else f"能量为 0，仍可出 hand{sorted(slots)} · 核对代价再决定是否停手")


def slot_ranges(slots):
    """Sorted nonnegative slots only. Preserve gaps."""
    groups = []
    for i in slots:
        if groups and i == groups[-1][1] + 1:
            groups[-1][1] = i
        else:
            groups.append([i, i])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in groups)


def hand_effects(view, *, dense=False, checked_damage=False):
    """Keep combat warnings and visible afflictions together in compact displays."""
    yield from combat_checks(view, dense=dense, checked_damage=checked_damage)
    frame = view["frame"]
    raw = frame.get("raw") or {}
    if frame["screen"] != "COMBAT":
        return
    powers = (raw.get("player") or {}).get("powers") or []
    groups = {}
    for index, card in enumerate(raw.get("hand") or []):
        effect = card.get("affliction")
        if effect:
            groups.setdefault(str(effect), []).append(index)
    if any(p.get("id") == "POWER.RINGING_POWER" for p in powers):
        yield "昏眩 RINGING · 本回合总共只能打 1 张，零费也计入"
    for effect, slots in groups.items():
        hint = " · 魂缚牌每回合合计限打 1 张" if effect == "AFFLICTION.BOUND" else ""
        if dense:
            yield f"{effect.removeprefix('AFFLICTION.')} h{slot_ranges(slots)}{hint}"
        else:
            yield f"{effect} hand[{', '.join(map(str, slots))}]{hint}"


def labels(frame):
    raw = frame.get("raw") or {}
    for i, opt in enumerate(frame["options"]):
        cmd = opt["command"]
        action, args = cmd["action"], cmd.get("args") or {}
        extra = ["use end"] if action == "end_turn" else []
        if action == "select_cards":
            for token in str(args.get("indices", "")).split(","):
                if token.isdigit() and int(token) < len(raw.get("cards", [])):
                    card = raw["cards"][int(token)]
                    name = card.get("name") or card.get("id")
                    extra.append(f"card[{token}]={name}")
                    if str(args["indices"]) == token:
                        extra.append(f"use card:{token}:{name}")
        if action == "ui_claim_reward":
            reward = next((r for r in raw.get("rewards", []) if r["index"] == args.get("reward_index")), None)
            if reward:
                extra.append(f"{reward['reward_type']} {reward['description']}")
        if action == "ui_proceed_rewards" and raw.get("rewards"):
            extra.append("离开，放弃剩余奖励")
        if action == "panel_action":
            for panel in raw.get("combat_panels") or []:
                if panel["id"] == args["panel"]:
                    extra.extend(b["name"] for b in panel.get("buttons", []) if b["id"] == args["button"])
        if action in ("play_card", "panel_action"):
            if args.get("target_index") == -1:
                extra.append("目标为自己")
            for arg, zone in [("card_index","hand"),("target_index","enemies")]:
                j = args.get(arg)
                if isinstance(j, int) and 0 <= j < len(raw.get(zone, [])):
                    obj = raw[zone][j]
                    extra.append(f"{zone}[{j}]={obj.get('name') or obj.get('id')}")
        yield f"menu[{i}] {action} {args} " + " ".join(extra)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--hide-intents", action="store_true", help="Mask all enemy intents for this display")
    cli.add_argument("stamp", nargs="?")
    cli.add_argument("index", nargs="?", help="menu index, end, or card:INDEX:NAME")
    args = cli.parse_args()
    if (args.stamp is None) != (args.index is None):
        cli.error("Supply both the displayed stamp and the menu index")
    import play
    import g
    obs = play.get(ready=True)
    if args.stamp is not None:
        play.apply(obs, resolve(obs, args.stamp, args.index))
        obs = play.get(ready=True)
    view = public_view(obs, args.hide_intents)
    if line := boss_line(view):
        print(line)
    g.compact(view)
    if view["frame"].get("reason"):
        print("reason", view["frame"]["reason"])
    for line in hand_effects(view):
        print(line)
    print("stamp", key(obs), "ready", obs["control"]["ready"])
    for line in labels(view["frame"]):
        print(line)


if __name__ == "__main__":
    main()
