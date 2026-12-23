"""Compact display for an already filtered, read-only observation."""
import re


def label(item):
    return item.get("name") or item.get("id", "").split(".")[-1]


def powers(unit):
    return ", ".join(f"{label(p)}={p['amount']}" for p in unit.get("powers") or [])


def compact(obs):
    frame = obs["frame"]
    raw = frame.get("raw") or {}
    player = raw.get("player") or {}
    ctx = raw.get("context") or {}
    potions = [(p.get("index"), label(p)) for p in player.get("potions") or []]
    print(frame["screen"], "floor", ctx.get("floor"), "HP", player.get("hp"),
          "gold", player.get("gold"), "potions", potions)
    if frame["screen"] == "COMBAT" and "hand" in raw:
        print("turn", ctx["round"], "energy", ctx["energy"], "block", player["block"],
              "draw", raw.get("draw_pile_count"), powers(player))
        for i, enemy in enumerate(raw["enemies"]):
            intents = [(a["type"], a.get("damage"), a.get("hits")) for a in enemy["intents"]]
            print(i, label(enemy), "HP", enemy["hp"], "block", enemy["block"], intents, powers(enemy))
        for i, card in enumerate(raw["hand"]):
            name = label(card)
            if card.get("upgraded") and not name.endswith("+"):
                name += "+"
            print(i, name, "cost", card.get("cost"), "" if card.get("can_play") else "不可打出",
                  card.get("enchantment") or "")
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
            text = re.sub(r"\[/?[a-z]+\]|:diff\(\)", "", card.get("description") or "")
            print(i, ("[已选] " if i in chosen else "") + label(card), card.get("cost"), text.replace("\n", " "), card.get("stats"),
                  card.get("keywords"), card.get("enchantment"))
        return
    omitted = {"context", "player", "map", "decision", "draw_pile_public",
               "discard_pile", "exhaust_pile", "draw_pile_count"}
    for key, value in raw.items():
        if key not in omitted:
            print(key, str(value)[:520])
