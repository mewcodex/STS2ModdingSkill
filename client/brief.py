"""Short single-player displays. All renderers take step.public_view, never a live client."""
from collections import Counter, defaultdict
import json

import g
import step


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def item(card):
    tag = card.get("enchantment") or ""
    if tag and card.get("enchantment_amount") is not None:
        tag += str(card["enchantment_amount"])
    return f"{g.card_label(card)}@{g.card_cost(card)}{tag}" + ("↗" if card.get("shoot") else "")


def intent(enemy):
    parts = []
    for a in enemy.get("intents") or []:
        damage, hits = a.get("damage"), a.get("hits")
        kind = a.get("type") or "?"
        if damage is not None:
            kind = ("" if kind == "Attack" else kind) + str(damage)
            if hits != 1:
                # BridgeObservation.damage = GetTotalDamage, not damage per hit.
                kind += f"/{hits if hits is not None else '?'}段"
        elif hits is not None:
            kind += f"?/{hits}段"
        parts.append(kind)
    return "+".join(parts) or "?"


def lineup(view):
    ctx = (view["frame"].get("raw") or {}).get("context") or {}
    return step.boss_line(view) if ctx else ""


def header(frame, short=False):
    raw = frame.get("raw") or {}
    ctx, p = raw.get("context") or {}, raw.get("player") or {}
    potions = " ".join(f"{v.get('index','?')}{g.label(v).removesuffix('_POTION')}" for v in p.get("potions") or [])
    if short:
        return (f"{p.get('hp','?')}R{ctx.get('round','?')}E{ctx.get('energy','?')}"
                f"B{p.get('block','?')}D{raw.get('draw_pile_count','?')} 药{potions or '-'}")
    screen = frame["screen"]
    title = (f"R{ctx.get('round','?')} E{ctx.get('energy','?')} B{p.get('block','?')} "
             f"D{raw.get('draw_pile_count','?')}" if screen == "COMBAT" else screen)
    return (f"F{ctx.get('floor','?')} {title} HP{p.get('hp','?')}/{p.get('max_hp','?')} "
            f"${p.get('gold','?')} 药{potions or '-'}")


def target(args):
    if "target_index" not in args:
        return ""
    i = args["target_index"]
    return "→自" if i == -1 else f"→{i}"


ACTIONS = {"buy_card": ("购牌", "card_index"), "buy_relic": ("购遗物", "relic_index"),
           "buy_potion": ("购药", "potion_index"), "select_card_reward": ("拿c", "card_index"),
           "ui_claim_reward": ("领", "reward_index"), "choose_option": ("选", "option_index")}


def menu(frame):
    """Fold play/selection options into the corresponding slots, preserving menu IDs."""
    raw = frame.get("raw") or {}
    hand, cards = raw.get("hand") or [], raw.get("cards") or []
    plays, picks, other = defaultdict(list), set(), []
    for i, opt in enumerate(frame["options"]):
        cmd = opt["command"]
        action, args = cmd["action"], cmd.get("args") or {}
        slot = args.get("card_index")
        if (action == "play_card" and frame["screen"] == "COMBAT" and
                isinstance(slot, int) and 0 <= slot < len(hand) and
                args.keys() <= {"card_index", "target_index"}):
            plays[slot].append(f"{i}{target(args)}")
            continue
        if action == "select_cards" and frame["screen"] == "CARD_SELECTION":
            token = str(args.get("indices", ""))
            if token.isdecimal() and int(token) < len(cards):
                picks.add(int(token))
                continue
        if action == "end_turn":
            other.append("end")
            continue
        if action in ACTIONS and set(args) == {ACTIONS[action][1]}:
            prefix, key = ACTIONS[action]
            desc = prefix + str(args[key])
        elif action in ("use_potion", "discard_potion") and "potion_index" in args:
            desc = ("喝" if action == "use_potion" else "弃药") + str(args["potion_index"]) + target(args)
            if action == "discard_potion":
                potions = (raw.get("player") or {}).get("potions") or []
                desc += next((g.label(p) for p in potions if p.get("index") == args["potion_index"]), "")
        elif action == "choose_target":
            desc = g.target_label(raw, args.get("target_index"))
        elif action == "cancel_target":
            desc = "取消选目标"
        elif action == "close_cards_view":
            desc = "关闭卡牌预览"
        elif action == "panel_action":
            desc = f"{args['panel']}/{args['button']}{target(args)}"
        elif action == "ui_proceed_rewards" and raw.get("rewards"):
            desc = "离开并放弃余奖"
        elif action == "select_map_node":
            point = next((p for p in raw.get("choices") or []
                          if (p["row"], p["col"]) == (args["row"], args["col"])), {})
            desc = f"{args['row']},{args['col']}{point.get('type','?')}" + ("*" if point.get("marked") else "")
        else:
            desc = action + (compact(args) if args else "")
        other.append(f"{i}={desc}")
    return plays, picks, " ".join(other)


def buffs(unit):
    return " ".join(f"{g.label(v).removesuffix('_POWER')}{g.power_value(v)}"
                    for v in unit.get("powers") or [])


def combat(view, plays):
    raw = view["frame"]["raw"]
    if powers := buffs(raw.get("player") or {}):
        print(powers)
    g.resources(raw, brief=True)
    if raw.get("commands_unavailable"):
        print("命令堆暂不可读")
    for i, card in enumerate(raw.get("commands") or []):
        print(f"命令{i}", g.card_text(card) or g.label(card))
    for i, e in enumerate(raw.get("enemies") or []):
        print(f"{i}{g.label(e)} {e.get('hp','?')}+{e.get('block','?')} {intent(e)}", buffs(e))
    print(" ".join(f"{i}{item(c)}[{','.join(plays[i]) or '-'}]"
                   for i, c in enumerate(raw.get("hand") or [])))
    for line in step.hand_effects(view):
        print(line)


def candidates(raw, picks):
    ctx = raw.get("selection_context") or {}
    print(ctx.get("purpose") or raw.get("decision"), ctx.get("source_zone", ""),
          f"已选{raw.get('selected_count',0)} 要求{raw.get('min_select','?')}~{raw.get('max_select','?')}",
          "可确认" if raw.get("can_confirm") else "", "可跳过" if raw.get("can_skip") else "")
    chosen = set(raw.get("selected_indices") or [])
    # One entry per instance, including disabled, selected and off-screen cards.
    print(" ".join(f"c{i}{'*' if i in chosen else ''}{item(c)}"
                   + ("!" if i in picks else "") for i, c in enumerate(raw.get("cards") or [])))
    for a in raw.get("alternatives") or []:
        print(a.get("label", "?"))


def overview(view, show_boss=True, short=False):
    frame = view["frame"]
    raw = frame.get("raw") or {}
    screen = frame["screen"]
    if show_boss and (line := lineup(view)):
        print(line)
    print(header(frame, short))
    plays, picks, others = menu(frame)
    if screen == "COMBAT":
        combat(view, plays)
    else:
        if line := g.fool_line(raw):
            print(line)
        if screen == "CARD_SELECTION":
            candidates(raw, picks)
        elif screen == "CARDS_VIEW" and raw.get("cards"):
            print("仅查看", " ".join(f"c{i}{item(c)}" for i, c in enumerate(raw["cards"])))
        elif screen == "SHOP" and "cards" in raw:
            for key in ("cards", "relics", "potions"):
                print(key, " ".join(f"{c['index']}{item(c) if key=='cards' else g.label(c)}"
                                    f"${c['cost']}{'*' if c.get('on_sale') else ''}"
                                    for c in raw.get(key) or [] if c.get("is_stocked")))
            print("删牌", raw.get("card_removal_cost", "?"))
            if raw.get("shop_potions_full"):
                print("药槽已满，弃药不会自动购买，腾空后再选购药。"
                      if any(o["command"]["action"] == "discard_potion" for o in frame["options"])
                      else "药槽已满，当前不能弃药。")
        elif screen == "MAP":
            marks = [(p["row"], p["col"]) for row in (raw.get("map") or {}).get("rows", [])
                     for p in row if p.get("marked")]
            if marks:
                print("标记", marks)
        elif raw.get("options"):
            print(raw.get("event_name") or screen)
            for v in raw["options"]:
                locked = v.get("is_locked") or v.get("is_enabled") is False
                print(v.get("index"), v.get("title"), g.card_text(v),
                      "锁定" if locked else "", "致死" if v.get("will_kill_player") else "")
        elif raw.get("rewards"):
            for v in raw["rewards"]:
                print(v["index"], v["reward_type"], v["description"], "不可领" if not v.get("claimable") else "")
        if raw.get("blocked_potion"):
            print("药水受阻", compact(raw["blocked_potion"]))
    if frame.get("reason") and frame["reason"] != "decision_available":
        print(frame["reason"])
    if others:
        print(others)
    if not view["control"]["ready"]:
        print("未就绪")


def grouped(cards):
    groups = Counter()
    for c in cards:
        name = g.card_label(c) + str(c.get("enchantment") or "")
        groups[(c.get("id"), name, compact(c.get("stats")))] += 1
    return " ".join(name + (f"×{n}" if n > 1 else "") for (_, name, _), n in groups.items())


def inspect(view, query):
    """Whitelisted public fields only. No generic raw dump or arbitrary code."""
    frame = view["frame"]
    r = frame.get("raw") or {}
    p = r.get("player") or {}
    op, *args = query.split()
    zones = {"h": r.get("hand"), "c": r.get("cards"), "d": p.get("deck"),
             "p": p.get("potions"), "r": p.get("relics"), "a": r.get("commands")}
    if op == "card" and args:
        for token in args:
            if token[:1] not in zones or not token[1:].isdecimal():
                raise ValueError("card h0 c1 d2 p0 r0 a0")
            items = zones[token[0]] or []
            i = int(token[1:])
            c = (next((v for v in items if v.get("index") == i), None)
                 if token[0] == "p" else items[i] if i < len(items) else None)
            if c is None:
                raise ValueError(f"{token} 不存在")
            keys = ("id", "type", "target_type", "rarity", "stats", "keywords", "enchantment",
                    "affliction", "vars", "counter", "can_use", "runtime_specs", "shoot")
            if (token[0] == "h" and r.get("enemies") and all(e.get("intents") and all(
                    a.get("type") not in (None, "未知", "Unknown") for a in e["intents"])
                    for e in r.get("enemies") or [])):
                keys += ("preview_stats", "preview_by_target", "preview_unavailable")
            print(token, item(c) if token[0] not in "pr" else g.label(c), g.card_text(c),
                  compact({k: c[k] for k in keys if c.get(k) is not None}))
    elif op == "power":
        for who, unit in enumerate([p, *(r.get("enemies") or [])], -1):
            for v in unit.get("powers") or []:
                if not args or any(s in g.label(v) or s in v.get("id","") for s in args):
                    print("自" if who == -1 else who, g.label(v), g.power_value(v), g.card_text(v))
    elif op == "deck":
        deck = p.get("deck") or []
        print(len(deck), " ".join(f"d{i}{item(c)}" for i, c in enumerate(deck)) if args else grouped(deck))
    elif op == "relics":
        print(" ".join(f"r{i}{g.label(v)}" + (f"={v['counter']}" if v.get("counter") is not None else "")
                       for i, v in enumerate(p.get("relics") or [])))
    elif op == "piles":
        for k in ("draw_pile_public", "discard_pile", "exhaust_pile"):
            print(k, grouped(sorted(r.get(k) or [], key=lambda c: c.get("id",""))))
    elif op == "map":
        print(lineup(view) or "首领未知")
        if not (r.get("map") or {}).get("rows"):
            print("当前没有地图连线")
        for row in (r.get("map") or {}).get("rows") or []:
            print(" ".join(f"{v['row']},{v['col']}{v['type']}"
                           + ("*" if v.get("marked") else "") + ("@" if v.get("current") else "")
                           + ">" + ",".join(str(j["col"]) for j in v.get("children") or []) for v in row))
    elif op == "choices":
        if frame["screen"] == "CARD_SELECTION":
            candidates(r, menu(frame)[1])
        print(*step.labels(frame), sep="\n")
    elif op == "full":
        print(lineup(view))
        g.compact(view)
        print(*step.hand_effects(view), *step.labels(frame), sep="\n")
    elif op in ("status", "diagnose"):
        print(header(frame), lineup(view), "ready", view["control"]["ready"],
              "选项", len(frame["options"]), frame.get("reason") or "")
        if op == "diagnose":
            print("revision", view["control"]["revision"], "decision", r.get("decision"),
                  Counter(v["command"]["action"] for v in frame["options"]))
    else:
        raise ValueError("未知查询，用 help 查看命令")
