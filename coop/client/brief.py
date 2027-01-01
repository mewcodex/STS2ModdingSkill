"""Compact local decision text. Full data remains available via show."""
from collections import Counter
import json
import re

from team import cooperation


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


def label(option, raw=None):
    cmd = option["command"]
    if cmd["action"] == "throw_at_merchant":
        potion = cmd["args"]["potion_index"]
        belt = ((raw or {}).get("player") or {}).get("potions") or []
        gold = next(((p.get("vars") or {}).get("Gold", 100) for p in belt if p.get("index") == potion), 100)
        hint = {"real": f"向商人投掷（自己基础收益{gold}金）", "fake": "向假商人投掷（立即开战）"}
        return f'{option["id"]} 药槽{potion}' + hint.get(cmd["args"].get("merchant"), "向商人投掷")
    args = " ".join(f"{k}={v}" for k, v in cmd["args"].items())
    return (option["id"] + " " + cmd["action"] + " " + args).rstrip()


def card_text(c):
    text = c.get("description") or ""
    for key, value in (c.get("stats") or {}).items():
        text = re.sub(r"\{" + re.escape(key) + r"(?::diff\(\))?\}", str(value), text, flags=re.I)
    return " ".join(text.split())


def explain(raw, ref):
    """Only inspect the menu on which the user is deciding. Never renew its offer."""
    m = re.fullmatch(r"(?:(h|c|p|r)|@([0-9]+):)([0-9]+)", ref)
    if not m:
        raise ValueError("card h0 c1 @0:2 p0 r1")
    kind, seat, idx = m[1], m[2], int(m[3])
    if seat is not None:
        items = next((a.get("hand") for a in raw.get("team", []) if a["slot"] == int(seat)), None)
    elif kind in ("h", "c"):
        items = raw.get("hand" if kind == "h" else "cards")
    else:
        items = (raw.get("player") or {}).get("potions" if kind == "p" else "relics")
    card = next((c for i, c in enumerate(items or []) if c.get("index", i) == idx), None)
    if card is None:
        raise ValueError("not_visible " + ref)
    details = {k: v for k, v in card.items() if k not in ("index", "name", "description") and v is not None}
    return f"{ref} {name(card)} {card_text(card)} " + json.dumps(details, separators=(",", ":"), ensure_ascii=False)


def map_text(raw):
    rows = (raw.get("map") or {}).get("rows") or []
    if not rows:
        return "当前没有地图连线"
    lines = ["行,列 地点 > 行,列  @当前 *标记"]
    for row in rows:
        cells = []
        for node in row:
            children = node.get("children")
            ends = " ".join(f"{v.get('row','?')},{v.get('col','?')}" for v in children) if isinstance(children, list) else "?"
            marks = ("@" if node.get("current") else "") + ("*" if node.get("marked") else "")
            cells.append(f"{node['row']},{node['col']}{marks} {node['type']}>{ends}")
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def windows(raw):
    cues = cooperation(raw)
    if cues["underworld_before_allies"]:
        slots = sorted({a["slot"] for a in cues["ally_attacks"]})
        yield "幽冥之界可先铺，仍有攻击牌的队友 " + ",".join(map(str, slots))
    elif cues["underworld_before_me"]:
        yield "队友可先铺幽冥之界 " + " ".join(f'@{a["slot"]}:{a["card"]}' for a in cues["underworld_before_me"])
    for window in cues["windows"]:
        parts = []
        for c in window["consider_waiting_for"]:
            parts.append(f"友{c['slot']}:{c['card']}" + ("易伤" if c["vulnerable"] else c["id"]))
        if window["my_setup_before_ally_attacks"]:
            parts.append("我可铺" + ",".join(map(str, window["my_setup_before_ally_attacks"])))
        if window["artifact"]:
            parts.append("人工" + str(window["artifact"]))
        yield f"敌{window['enemy']} 可配合 " + " ".join(parts)
    for mark in cues["enemy_marks"]:
        if mark["single_use"] and mark["other_candidates"]:
            slots = sorted({a["slot"] for a in mark["other_candidates"]})
            yield f"敌{mark['enemy']} 夹标 友" + ",".join(map(str, slots)) + "也可攻击"


def companions(kind, items, lean):
    if lean and kind == "pets" and all(set(x) == {"id", "hp", "max_hp", "block", "powers"}
            and all(set(p) <= {"id", "name", "amount"} for p in x["powers"]) for x in items):
        return "宠 " + " ".join(f'{name(x)} {x["hp"]}/{x["max_hp"]} b{x["block"]} {powers(x)}'.rstrip()
                                for x in items)
    if lean and kind == "orbs" and all(set(x) == {"slot_index", "orb_id", "name", "passive_value",
                                                   "evoke_value", "is_front"} for x in items):
        return "球 被动/激发 " + " ".join(
            f'{x["slot_index"]}{"前" if x["is_front"] else ""}{x["name"] or x["orb_id"]} '
            f'{x["passive_value"]}/{x["evoke_value"]}' for x in items)
    return kind + " " + json.dumps(items, ensure_ascii=False, separators=(",", ":"))


def render(obs, *, lean=False, reward_text=False, loop=False):
    f, ctl = obs["frame"], obs["control"]
    r = f.get("raw") or {}
    p, ctx = r.get("player", {}), r.get("context", {})
    lines = []
    if ctl.get("sequence"):
        if loop:
            lines.append(f'我{r.get("self_slot","?")} {stats(p)} r{ctx["round"]} {resources(ctx)} d{r.get("draw_pile_count","?")}')
        else:
            lines.append(f'{ctl["sequence"]} {stats(p)}r{ctx["round"]}{resources(ctx)}d{r.get("draw_pile_count","?")}')
        if loop and not ctl["ready"]:
            lines.append("局面变化中，先 brief 复核")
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
        lines.extend(windows(r))
        if loop:
            lines.extend(label(o) for o in f["options"] if o["command"]["action"] not in ("play_card", "end_turn"))
        if p.get("potions"):
            lines.append("药 " + " ".join(str(x["index"]) + name(x) + ("" if x.get("can_use") else "!")
                                          for x in p["potions"]))
            if any(x.get("id") == "POTION.FOUL_POTION" and x.get("can_use") for x in p["potions"]):
                lines.append("污浊药水会打到自己和队友，先核对全队血盾")
        for k in ("pets", "orbs"):
            if r.get(k):
                lines.append(companions(k, r[k], lean))
        for a in r.get("team", []):
            if a.get("self"):
                continue
            s = "友" + str(a["slot"]) + " " + stats(a)
            if a.get("active") and not a.get("ready"):
                counts = Counter((name(c) if lean else f'{c["index"]}:{name(c)}') for c in a.get("hand") or [] if c.get("can_play"))
                s += resources(a) + " " + " ".join(n + (f"×{v}" if v > 1 else "") for n,v in counts.items())
            else:
                s += "已结束" if a.get("ready") else "未行动中"
            lines.append(s.rstrip())
    else:
        stamp = f'{ctl["session"]}:{ctl["revision"]}' if ctl["ready"] else "等待"
        if loop and ctl["ready"]:
            stamp = "可操作"
        lines.append(f'{stamp} {f["screen"]} {f["reason"]}')
        if f["reason"] == "manual_modal_required":
            lines.append("请核对原版弹窗，切勿按旧编号重发")
        if ctx:
            lines.append(f'A{ctx.get("act","?")} F{ctx.get("floor","?")} 我{r.get("self_slot","?")} ' +
                         " → ".join(str(b.get("id") or "?") for b in ctx.get("bosses") or []))
            for a in r.get("team", []):
                if not a["self"]:
                    lines.append(f'友{a["slot"]} {a.get("character","")} {stats(a)}/{a.get("max_hp","?")}')
        if r.get("decision") == "card_select":
            purpose = (r.get("selection_context") or {}).get("purpose", "?")
            lines.append(f'{purpose} 选{r.get("min_select")}~{r.get("max_select")} 已选{r.get("selected_count")} '
                         f'{r.get("selected_indices", "")} 确认{bool(r.get("can_confirm"))}')
        if "blocked_potion" in r:
            lines.append("满药 " + str(r["blocked_potion"]) + " 持有 " +
                         " ".join(str(x["index"]) + name(x) for x in p.get("potions", [])))
        if r.get("event_name"):
            lines.append(r["event_name"])
        if r.get("decision") == "coop_lobby":
            if r.get("disconnect") == "host_left":
                lines.append("主机已离开。获准回原档时可用 rejoin，恢复后复核 QuickSL")
            if save := r.get("saved_run"):
                same = {True: "与原档一致", False: "与原档不符", None: "无原档对照"}[save.get("same_run")]
                lines.append(f'{same} 第{save["act"]}幕 F{save["floor"]} 我{r["self_slot"]} {save["character"]} '
                             f'{save["hp"]}/{save["max_hp"]}' +
                             (f' 金{save["gold"]}' if save.get("gold") is not None else "") +
                             f' 到场{save["connected"]}/{save["players"]} ' + ("已准备" if save["ready"] else "未准备"))
            if "ascension" in r:
                lines.append("A" + str(r["ascension"]))
            for a in r.get("team", []):
                lines.append(f'{a["slot"]}{"我" if a["self"] else "友"} {a.get("name","")} {a.get("character")} {"已准备" if a["ready"] else ""}')
        if p:
            lines.append(stats(p) + " 金" + str(p.get("gold", "?")))
        if r.get("decision") == "shop" and r.get("merchant_sync") is not True:
            lines.append("旧联机桥缺少商店同步，购买和删牌请点原版界面。")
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
                    if reward_text and r.get("decision") == "card_reward":
                        desc += " " + card_text(a)
                elif lean and k == "choices":
                    desc = f'{a["row"]},{a["col"]} {a["type"]}' + ("*" if a.get("marked") else "")
                elif lean and k == "rewards":
                    desc = f'{a["reward_type"]} {a.get("description","")}' + ("" if a.get("claimable") else "!")
                elif k == "targets" and a.get("player_slot") is not None:
                    desc = f'席{a["player_slot"]} {name(a)} {a.get("hp","?")}/{a.get("max_hp","?")}'
                    if r.get("target_kind") == "mend":
                        if a.get("heal_preview") is not None:
                            desc += f' 预计回{a["heal_preview"]}'
                        if loop:
                            desc += f' → mend {a["player_slot"]}'
                elif lean and k == "map_votes":
                    desc = f'席{a["slot"]} ' + ("未投" if a.get("row") is None else f'{a["row"]},{a["col"]}')
                elif k == "options":
                    desc = a.get("title") or a.get("text_key") or str(a)
                    if a.get("is_locked") or a.get("is_enabled") is False:
                        desc += "!"
                    if a.get("will_kill_player"):
                        desc += " 致死"
                    if a.get("description"):
                        desc += " " + card_text(a)
                elif k == "bundles":
                    desc = " ".join(name(c) for c in a["cards"])
                else:
                    desc = json.dumps(a, ensure_ascii=False, separators=(",", ":"))
                idx = a.get("index", i)
                prefix = "c" if loop and k == "cards" else k
                if k == "cards":
                    for key in ("enchantment", "affliction"):
                        if a.get(key):
                            desc += " " + a[key] + str(a.get(key + "_amount", ""))
                lines.append(f"{prefix}{idx} {desc}")
        compact_picks = []
        for o in f["options"]:
            value = label(o, r)
            if loop and lean:
                value = value.replace("choice-", "", 1)
                cmd = o["command"]
                if cmd["action"] in ("select_cards", "select_card_reward"):
                    args = cmd["args"]
                    compact_picks.append(o["id"].removeprefix("choice-") + "=c" + str(args.get("indices", args.get("card_index"))))
                    continue
            lines.append(value)
        if compact_picks:
            lines.append(" ".join(compact_picks))
    if ctl.get("quicksl_auto"):
        lines.append("QuickSL 自动同意开")
    return "\n".join(lines)
