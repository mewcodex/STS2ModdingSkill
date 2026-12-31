"""Compact display for an already filtered, read-only observation."""
import re


def label(item):
    return item.get("name") or item.get("id", "").split(".")[-1]


def _icon(match):
    path = match[1].strip().replace("\\", "/")
    name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    if (name.endswith("_energy_icon") or name in ("text_energy", "energy_text")
            or name == "text_icon" and "/energy/" in path):
        return "⚡"
    if name in ("star_icon", "star"):
        return "★"
    return "[图:" + name + "]"


def plain_text(text):
    text = re.sub(r"\[img(?:[ =][^\]]*)?\]([^\[]+)\[/img\]", _icon, text)
    tags = r"\[/?(?:center|color|font_size|font|b|i|u|s|outline_size|outline_color|wave|shake|jitter|sine|thinky_dots|url|gold|red|blue|green|purple|orange|yellow|gray|grey|white|pink|aqua|cyan)(?:[ =][^\]]*)?\]"
    return re.sub(tags, "", text).replace("\n", " ").strip()


def card_text(card):
    return plain_text(card.get("description") or "").replace(":diff()", "")


def power_value(p):
    amount, visible = p["amount"], p.get("visible_amount")
    if visible is None or visible == amount:
        return str(amount)
    return f"{visible} (amount={amount})"


def powers(unit):
    return ", ".join(f"{label(p)}={power_value(p)}" for p in unit.get("powers") or [])


def custom_targets(frame, index, card):
    if card.get("target_type") != "CustomSingle":
        return ""
    targets = []
    for option in frame.get("options", []):
        command = option["command"]
        args = command.get("args") or {}
        if command.get("action") == "play_card" and args.get("card_index") == index and "target_index" in args:
            targets.append(args["target_index"])
    return f" targets={targets}"


def card_label(card):
    name = label(card)
    return name + "+" if card.get("upgraded") and not re.search(r"\+\d*$", name) else name


def card_cost(card):
    energy = "X" if card.get("costs_x") else card.get("card_cost", card.get("cost", "?"))
    stars = "X" if card.get("star_costs_x") else card.get("star_cost")
    return f"{energy} + {stars}★" if stars else str(energy)


def fool_line(raw, compact=False):
    state = raw.get("fool")
    if state is None:
        return ""
    names = {"Wah": "哇", "Cho": "啾", "Ki": "叽"}
    held = state.get("melodies")
    labels = "未知" if held is None else "·".join(names.get(m, m) for m in held) or "无"
    if compact:
        return (f"箭{state.get('available_arrows','?')}/{state.get('arrow_slots','?')} "
                f"旋律{state.get('melody_count','?')}/3{labels}")
    return (f"箭 {state.get('available_arrows', '?')}/{state.get('arrow_slots', '?')}  "
            f"旋律 {state.get('melody_count', '?')}/3 {labels}")


def resources(raw, brief=False, *, show_fool=True, panel_lines=None, explain_disabled=False):
    if show_fool and (line := fool_line(raw, compact=brief)):
        print(line)
    if panel_lines:
        print(*panel_lines, sep="\n")
    panels = raw.get("combat_panels") or []
    for panel in [] if panel_lines else panels:
        if panel.get("unavailable"):
            print(panel["id"], "面板暂不可读")
        elif len(panels) > 1 or explain_disabled:
            print("面板", panel["id"])
        for gauge in panel.get("gauges", []):
            maximum = gauge.get("maximum")
            print(gauge["name"], str(gauge["value"]) + (f"/{maximum}" if maximum is not None else ""))
        for button in panel.get("buttons", []):
            ready = button.get("ready")
            state = "可用" if ready is True else "不可用" if ready is False else "状态未知"
            print(button["id"], button["name"], state,
                  plain_text(button.get("description") or "") if ready is True or explain_disabled else "")
    if (stars := (raw.get("context") or {}).get("stars")) is not None and (
            not brief or stars or (raw.get("player") or {}).get("id") == "CHARACTER.REGENT"
            or any(c.get("star_cost") or c.get("star_costs_x") for c in raw.get("hand") or [])):
        print("stars", stars)
    if (slots := raw.get("orb_capacity")) is not None and (slots or raw.get("orbs")):
        orbs = [(o["name"], o["passive_value"], o["evoke_value"]) for o in raw.get("orbs") or []]
        if brief:
            print("球", slots, " ".join(f"{name}{passive}/{evoke}" for name, passive, evoke in orbs))
        else:
            print("orbs", slots, orbs)
    for pet in raw.get("pets") or []:
        print(label(pet), pet["hp"], "/", pet["max_hp"], "block", pet["block"], powers(pet))


def target_label(raw, index):
    targets = raw.get("enemies") or []
    if type(index) is not int or not 0 <= index < len(targets):
        return "目标信息缺失，请重读"
    unit = targets[index]
    slot = unit.get("combat_index")
    where = f"战斗位{slot} " if slot is not None else ""
    block = f"+{unit['block']}盾" if unit.get("block") else ""
    return f"候选{index} {where}{label(unit)} {unit.get('hp','?')}血{block}"


def compact(obs):
    frame = obs["frame"]
    raw = frame.get("raw") or {}
    player = raw.get("player") or {}
    ctx = raw.get("context") or {}
    potions = [(p.get("index"), label(p)) for p in player.get("potions") or []]
    print(frame["screen"], "floor", ctx.get("floor"), "HP", player.get("hp"),
          "gold", player.get("gold"), "potions", potions)
    if frame["screen"] != "COMBAT" and (line := fool_line(raw)):
        print(line)
    if frame["screen"] == "COMBAT" and "hand" in raw:
        print("turn", ctx["round"], "energy", ctx["energy"], "block", player["block"],
              "draw", raw.get("draw_pile_count"), powers(player))
        resources(raw)
        if raw.get("commands_unavailable"):
            print("命令堆暂不可读")
        elif "commands" in raw:
            print("命令堆", len(raw["commands"]))
            for i, card in enumerate(raw["commands"]):
                print(f"  [{i}]", card_text(card) or label(card))
        for i, enemy in enumerate(raw["enemies"]):
            intents = [(a["type"], a.get("damage"), a.get("hits")) for a in enemy["intents"]]
            print(i, label(enemy), "HP", enemy["hp"], "block", enemy["block"], intents, powers(enemy))
        for i, card in enumerate(raw["hand"]):
            print(i, card_label(card) + custom_targets(frame, i, card), "cost", card_cost(card), "" if card.get("can_play") else "不可打出",
                  card.get("enchantment") or "")
        return
    if frame["screen"] == "TARGET_SELECTION":
        for i in range(len(raw.get("enemies") or [])):
            print(target_label(raw, i))
        return
    if frame["screen"] == "MAP":
        print(raw.get("choices"))
        rows = (raw.get("map") or {}).get("rows", [])
        marked = [(p["row"], p["col"]) for row in rows for p in row if p.get("marked")]
        if marked:
            print("地图标记 (行, 列)", marked)
        return
    if frame["screen"] == "CARD_SELECTION" and "cards" in raw:
        if raw.get("decision") == "card_reward":
            print("卡牌奖励", [a["label"] for a in raw.get("alternatives", [])])
        else:
            print(raw.get("selection_context"), "selected", raw.get("selected_count"),
                  "min", raw.get("min_select"), "max", raw.get("max_select"))
        chosen = set(raw.get("selected_indices", []))
        if "can_confirm" in raw:
            print("可确认" if raw["can_confirm"] else "尚不可确认")
        for i, card in enumerate(raw["cards"]):
            text = card_text(card)
            print(i, ("[已选] " if i in chosen else "") + card_label(card), card_cost(card), text, card.get("stats"),
                  card.get("keywords"), card.get("enchantment"))
        return
    if frame["screen"] == "SHOP" and "cards" in raw:
        for card in raw["cards"]:
            if card.get("is_stocked"):
                print("card", card["index"], card_label(card), "cost", card_cost(card),
                      "price", card["cost"], "特价" if card.get("on_sale") else "")
        raw = {k: v for k, v in raw.items() if k != "cards"}
    omitted = {"context", "player", "map", "decision", "draw_pile_public",
               "discard_pile", "exhaust_pile", "draw_pile_count"}
    for key, value in raw.items():
        if key not in omitted:
            print(key, str(value)[:520])
