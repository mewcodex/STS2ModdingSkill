"""Compact local decision text. Full data remains available via show."""
from collections import Counter
import json


def name(x):
    k = x.get("id", "").split(".")[-1]
    v = x.get("name") or k or "?"
    s = {"VULNERABLE_POWER": "易", "WEAK_POWER": "弱", "TAG_TEAM_POWER": "夹标",
         "STRENGTH_POWER": "力", "DEXTERITY_POWER": "敏", "ARTIFACT_POWER": "人工",
         "FRAIL_POWER": "脆", "FLEX_POTION": "力量药"}.get(k, v.removesuffix("_POWER"))
    s = {"防御":"防", "打击":"打", "进阶之灾":"灾"}.get(s, s)
    return s + ("+" if x.get("upgraded") and not s.endswith("+") else "")


def powers(unit):
    return "".join(name(p) + str(p.get("amount", "")) +
                   ("@" + str(p["source_slot"]) if p.get("source_slot") is not None and
                    p.get("id", "").endswith(("TAG_TEAM_POWER", "FLANKING_POWER", "KNOCKDOWN_POWER")) else "")
                   for p in unit.get("powers", []))


def stats(unit):
    return str(unit.get("hp", "?")) + ("b" + str(unit["block"]) if unit.get("block") else "") + powers(unit)


def resources(x):
    return "e" + str(x.get("energy", "?")) + ("★" + str(x["stars"]) if x.get("stars") else "")


def intent(x):
    if x.get("damage") is None:
        return {"StatusCard":"塞牌", "Buff":"强化", "Debuff":"减益"}.get(x["type"], x["type"])
    return str(x["damage"]) + ("/" + str(x["hits"]) + "段" if (x.get("hits") or 0) > 1 else "")


def cost(c):
    stars = "X" if c.get("star_costs_x") else c.get("star_cost")
    return ("X" if c.get("costs_x") else str(c.get("cost", "?"))) + ("★" + str(stars) if stars else "")


def label(option):
    cmd = option["command"]
    args = " ".join(f"{k}={v}" for k, v in cmd["args"].items())
    return (option["id"] + " " + cmd["action"] + " " + args).rstrip()


def render(obs):
    f, ctl = obs["frame"], obs["control"]
    r = f.get("raw") or {}
    p, ctx = r.get("player", {}), r.get("context", {})
    lines = []
    if ctl.get("sequence"):
        lines.append(f'{ctl["sequence"]} {stats(p)}r{ctx["round"]}{resources(ctx)}d{r.get("draw_pile_count","?")}')
        for i, e in enumerate(r.get("enemies", [])):
            lines.append(f'{i}{"!" if not e.get("is_hittable", True) else ""} {name(e)} {stats(e)} ' +
                         ",".join(intent(x) for x in e.get("intents", [])))
        legal, tags, special = set(), [], []
        for o in f["options"]:
            cmd = o["command"]
            if cmd["action"] != "play_card":
                continue
            a = cmd["args"]
            idx = a["card_index"]
            legal.add(idx)
            token = str(idx)
            if "player_slot" in a:
                token += ":@" + str(a["player_slot"])
                special.append(token)
            elif "target_index" in a:
                token += ":" + str(a["target_index"])
                if a["target_index"] == -1:
                    special.append(token)
            if o.get("spends_tag_team"):
                tags.append(token)
        lines.append(" ".join(str(i) + name(c) + cost(c) + ("" if i in legal else "!")
                              for i, c in enumerate(r["hand"])))
        if special:
            lines.append("特殊目标 " + " ".join(special))
        if tags:
            lines.append("耗标 " + " ".join(tags))
        if p.get("potions"):
            lines.append("药 " + " ".join(str(x["index"]) + name(x) + ("" if x.get("can_use") else "!")
                                          for x in p["potions"]))
        for k in ("pets", "orbs"):
            if r.get(k):
                lines.append(k + " " + json.dumps(r[k], ensure_ascii=False, separators=(",", ":")))
        for a in r.get("team", []):
            if a.get("self"):
                continue
            s = "友" + str(a["slot"]) + " " + stats(a)
            if a.get("active") and not a.get("ready"):
                counts = Counter(name(c) for c in a.get("hand") or [] if c.get("can_play"))
                s += resources(a) + " " + "".join(n + (f"×{v}" if v > 1 else "") for n,v in counts.items())
            else:
                s += "已结束" if a.get("ready") else "未行动中"
            lines.append(s.rstrip())
    else:
        stamp = f'{ctl["session"]}:{ctl["revision"]}' if ctl["ready"] else "等待"
        lines.append(f'{stamp} {f["screen"]} {f["reason"]}')
        if r.get("decision") == "coop_lobby":
            if "ascension" in r:
                lines.append("A" + str(r["ascension"]))
            for a in r.get("team", []):
                lines.append(f'{a["slot"]}{"我" if a["self"] else "友"} {a.get("name","")} {a.get("character")} {"已准备" if a["ready"] else ""}')
        if p:
            lines.append(stats(p) + " 金" + str(p.get("gold", "?")))
        if r.get("card_removal_cost") is not None:
            lines.append("删牌 " + str(r["card_removal_cost"]))
        for k in ("cards", "options", "bundles", "choices", "map_votes", "event_votes", "relic_votes",
                  "targets", "rewards", "treasure_relics", "relics", "potions"):
            for i, a in enumerate(r.get(k) or []):
                if k in ("cards", "relics", "potions") and "is_stocked" in a:
                    if not a["is_stocked"]:
                        continue
                    desc = name(a) + " 金" + str(a["cost"])
                elif k == "cards":
                    desc = name(a) + cost(a)
                elif k == "options":
                    desc = a.get("title") or a.get("text_key") or str(a)
                elif k == "bundles":
                    desc = " ".join(name(c) for c in a["cards"])
                else:
                    desc = json.dumps(a, ensure_ascii=False, separators=(",", ":"))
                lines.append(f"{k}{a.get('index',i)} {desc}")
        lines.extend(label(o) for o in f["options"])
    return "\n".join(lines)
