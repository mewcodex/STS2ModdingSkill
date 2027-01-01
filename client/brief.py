"""Short single-player displays. All renderers take step.public_view, never a live client."""
from collections import Counter, defaultdict
import json
import re

import g
import step
import chains


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def item(card, dense=False):
    tag = card.get("enchantment") or ""
    if dense and tag.startswith("ENCHANTMENT."):
        tag = "附" + tag.removeprefix("ENCHANTMENT.")
    if tag and card.get("enchantment_amount") is not None:
        tag += str(card["enchantment_amount"])
    cost = g.card_cost(card)
    if dense:
        cost = cost.replace(" + ", "+")
    return f"{g.card_label(card)}@{cost}{tag}" + ("↗" if card.get("shoot") else "")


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


def header(frame, short=False, drinks=None, dense=False, previous=None, lean=False, reuse_drinks=False):
    raw = frame.get("raw") or {}
    ctx, p = raw.get("context") or {}, raw.get("player") or {}
    if frame["screen"] == "SPHERE":
        location = f"A{ctx['act']} F{ctx['floor']} " if 'act' in ctx and 'floor' in ctx else ""
        return (f"{location}SPHERE {raw.get('size','?')} 工具{raw.get('tool','?')} "
                f"剩{raw.get('left','?')} 次，未提供格子内容")
    potions = " ".join(f"{v.get('index','?')}{g.label(v).removesuffix('_POTION')}"
                       + (slots(drinks.get(v.get('index'), [])) if drinks is not None else "")
                       for v in p.get("potions") or [])
    if reuse_drinks and not short:
        potions = "同前" if drinks is None else "同前 " + " ".join(
            f"{i}{slots(tokens)}" for i, tokens in drinks.items())
    if short:
        # Reuse only the names. Menu indices and targets are bound to this frame.
        old = (previous or {}).get("player") or {}
        if lean and drinks is not None:
            # The same exact potion list is required by can_shorten.
            menu_ids = " ".join(f"{i}{slots(tokens)}" for i, tokens in drinks.items())
            return (f"HP{p['hp']}R{ctx['round']}E{ctx['energy']}B{p['block']}D{raw.get('draw_pile_count','?')}"
                    + (" 药"+menu_ids if menu_ids else ""))
        if (dense and drinks and p.get("potions") == old.get("potions")
                and p.get("hp") == old.get("hp") and all(v.get("id") for v in p["potions"])):
            same = "同前 " + " ".join(f"{i}{slots(tokens)}" for i, tokens in drinks.items())
            if len(same) + 10 <= len(potions):
                potions = same
        return (f"{p.get('hp','?')}R{ctx.get('round','?')}E{ctx.get('energy','?')}"
                f"B{p.get('block','?')}D{raw.get('draw_pile_count','?')} 药{potions or '-'}")
    screen = frame["screen"]
    if dense and screen != "COMBAT":
        title = {"CARD_SELECTION": "选牌", "REWARD": "奖励"}.get(screen, screen)
        return (f"F{ctx.get('floor','?')}{title} {p.get('hp','?')}/{p.get('max_hp','?')}"
                f" ${p.get('gold','?')} 药{potions or '-'}")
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


def slots(options, slot=None):
    """Only compress consecutive pairs. Never infer a missing target."""
    if slot is not None and len(options) == 1:
        menu_id, arrow, target_id = options[0].partition("→")
        if menu_id == str(slot):
            return "=" + arrow + target_id
    if len(options) >= 3:
        pairs = [re.fullmatch(r"(\d+)→(\d+)", token) for token in options]
        if all(pairs):
            a, b = map(int, pairs[0].groups())
            if all(token == f"{a+i}→{b+i}" for i, token in enumerate(options)):
                last = len(options) - 1
                return f"[{a}-{a+last}→{b}-{b+last}]"
    return "[" + (",".join(options) or "-") + "]"


def scry_menu(options):
    """Group contiguous menus by x without filling gaps or sorting the original list."""
    spans = []
    for i, opt in enumerate(options):
        c = opt["command"]
        a = c.get("args") or {}
        if (c.get("action") != "scry" or set(a) != {"x","y"}
                or not all(type(v) is int and v >= 0 for v in a.values())):
            return None
        x,y = a["x"],a["y"]
        if spans and x == spans[-1][1] and y == spans[-1][3]+1:
            spans[-1][3] = y
        else:
            spans.append([i,x,y,y])
    def interval(a,b):
        return str(a) if a == b else f"{a}-{b}"
    return "探查 菜单=x,y 按序对应\n" + " ".join(
        f"{interval(i,i+b-a)}={x},{interval(a,b)}" for i,x,a,b in spans)


SHOP = {"buy_card": ("cards", "购牌"), "buy_relic": ("relics", "购遗物"),
        "buy_potion": ("potions", "购药")}


def shop_menus(frame):
    """Join on inventory index, never on filtered display order or an owned potion slot."""
    raw = frame["raw"]
    buy = {}
    for action,(group,_) in SHOP.items():
        for entry in raw.get(group) or []:
            if not entry.get("is_stocked"):
                continue
            index = entry.get("index")
            if type(index) is not int or index < 0 or (action,index) in buy:
                return None
            buy[action,index] = None
    for i,opt in enumerate(frame["options"]):
        cmd = opt["command"]
        action, args = cmd["action"],cmd.get("args") or {}
        if action not in SHOP:
            continue
        field = ACTIONS[action][1]
        index = args.get(field)
        if (set(args) != {field} or type(index) is not int or (action,index) not in buy
                or buy[action,index] is not None or (action=="buy_potion" and raw.get("shop_potions_full"))):
            return None
        buy[action,index] = i
    return buy if any(i is not None for i in buy.values()) else None


def panel_rows(frame, previous=None):
    """Fold validated buttons like hand slots. Recompute every position, even on pending."""
    index = step.panel_index(frame)
    if not index:
        return None
    panels = frame["raw"]["combat_panels"]
    old = {(p.get("id"), b.get("id")): b for p in (previous or {}).get("combat_panels") or []
           for b in p.get("buttons") or []}
    rows = []
    for panel in panels:
        names = [b["name"] for b in panel["buttons"]]
        line = [panel["id"] if len(panels) > 1 else "面板"]
        for gauge in panel["gauges"]:
            cap = gauge.get("maximum")
            name = gauge["name"]
            line.append(name + ("=" if name[-1].isdigit() else "") + str(gauge["value"])
                        + (f"/{cap}" if cap is not None else ""))
        tips, off = [], []
        for b in panel["buttons"]:
            key = panel["id"], b["id"]
            label = b["name"] if names.count(b["name"]) == 1 else b["id"] + "/" + b["name"]
            if not b["ready"]:
                off.append(label)
                continue
            line.append(label + slots([f"{i}{target(a)}" for i,a in index[key][1]]))
            if b != old.get(key) and b["description"]:
                tips.append(label + " " + g.plain_text(b["description"]))
        if off:
            line.append("不可用 " + "、".join(off))
        rows.extend([" ".join(line), *tips])
    return rows


def menu(frame, drinks=None, purchases=None, panel_lines=None):
    """Fold play/selection options into the corresponding slots, preserving menu IDs."""
    raw = frame.get("raw") or {}
    hand, cards = raw.get("hand") or [], raw.get("cards") or []
    plays, picks, other = defaultdict(list), set(), []
    if frame["screen"] == "SPHERE" and frame["options"]:
        if grid := scry_menu(frame["options"]):
            return plays, picks, grid
    for i, opt in enumerate(frame["options"]):
        cmd = opt["command"]
        action, args = cmd["action"], cmd.get("args") or {}
        if purchases is not None and action in SHOP:
            continue
        if panel_lines and action == "panel_action":
            continue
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
        if (drinks is not None and action == "use_potion"
                and args.keys() <= {"potion_index", "target_index"}
                and args.get("potion_index") in drinks):
            drinks[args["potion_index"]].append(f"{i}{target(args)}")
            continue
        if action in ACTIONS and set(args) == {ACTIONS[action][1]}:
            prefix, key = ACTIONS[action]
            desc = prefix + str(args[key])
        elif action in ("use_potion", "discard_potion") and "potion_index" in args:
            desc = ("喝" if action == "use_potion" else "弃药") + str(args["potion_index"]) + target(args)
            if action == "discard_potion":
                potions = (raw.get("player") or {}).get("potions") or []
                desc += next((g.label(p) for p in potions if p.get("index") == args["potion_index"]), "")
        elif action == "throw_at_merchant":
            kind = args.get("merchant")
            desc = f"向{'假商人' if kind == 'fake' else '商人'}投掷药槽{args['potion_index']}"
            belt = (raw.get("player") or {}).get("potions") or []
            gold = next(((p.get("vars") or {}).get("Gold", 100) for p in belt
                         if p.get("index") == args["potion_index"]), 100)
            desc += {"real": f"（自己基础收益{gold}金）", "fake": "（立即开战）"}.get(kind, "")
        elif action == "choose_target":
            desc = g.target_label(raw, args.get("target_index"))
        elif action == "cancel_target":
            desc = "取消选目标"
        elif action == "confirm_target":
            desc = "确认所选目标"
        elif action == "close_cards_view":
            desc = "关闭卡牌预览"
        elif action == "panel_action":
            desc = f"{args['panel']}/{args['button']}{target(args)}"
        elif action == "choose_effect":
            desc = args["text"]
        elif action == "rest_picker":
            desc = ("选择 " if args["choose"] else "") + args["label"]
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


SHORT_POWERS = {"STRENGTH": "力", "DEXTERITY": "敏", "VULNERABLE": "易伤",
                "WEAK": "虚弱", "FRAIL": "脆弱", "THORNS": "荆棘", "ARTIFACT": "人工制品",
                "VIGOR": "活力", "FOCUS": "集中", "POISON": "毒",
                "WITHERING_PRESENCE": "凋萎存在", "SANDPIT": "沙坑"}


def buffs(unit, previous=None, dense=False):
    powers = unit.get("powers") or []
    def label(v):
        name = g.label(v).removesuffix("_POWER")
        if dense and v.get("id") == f"POWER.{name}_POWER":
            name = SHORT_POWERS.get(name, name)
        return name + ("×" if name[-1:].isdigit() else "")
    tokens = [f"{label(v)}{g.power_value(v)}" for v in powers]
    text = " ".join(tokens)
    if (previous and len(text) >= 9 and unit.get("id") and unit["id"] == previous.get("id")
            and powers == previous.get("powers")):
        return "状态同前"
    if dense and len(tokens) >= 2:
        # Factor long repeated namespaces locally, keeping even duplicate effects in order.
        groups = []
        for v, token in zip(powers, tokens):
            match = re.match(r"^([A-Z0-9_]{2,}?_POWER_|[A-Z0-9_]{8,}?-)(?=[A-Z])", token)
            prefix = match[1] if match and v.get("id") == "POWER." + g.label(v) else ""
            if prefix and groups and groups[-1][0] == prefix:
                groups[-1][1].append(token[len(prefix):])
            else:
                groups.append((prefix, [token[len(prefix):]]))
        text = " ".join(prefix + ("[" + " ".join(values) + "]" if len(values)>1 else values[0])
                        for prefix, values in groups)
    return text


def card_items(cards, dense):
    """Only abbreviate a repeated long enchantment within this one printed row."""
    names = {c.get("enchantment") for c in cards if c.get("enchantment")} if dense else set()
    shared = next(iter(names)) if len(names) == 1 else ""
    shared = shared if shared.startswith("ENCHANTMENT.") and len(shared) > 26 else ""
    seen = False
    for card in cards:
        if shared and card.get("enchantment") == shared:
            if seen:
                card = dict(card, enchantment="ENCHANTMENT.同")
            seen = True
        yield item(card, dense)


def can_shorten(old, raw):
    if raw.get("combat_panels") != old.get("combat_panels"):
        return False
    for r in (old, raw):
        if (not chains.visible(r) or any(r.get(k) for k in
                ("commands", "commands_unavailable"))):
            return False
        if any(p.get("unavailable") for p in r.get("combat_panels") or []):
            return False
    def units(r):
        return [(e.get("id"), e.get("name"), e.get("combat_index")) for e in r["enemies"]]
    if units(old) != units(raw) or not all(e.get("id") for e in raw["enemies"]):
        return False
    p, q = old["player"], raw["player"]
    return (all(p.get(k) == q.get(k) for k in ("id", "potions", "max_hp", "gold"))
            and all(v.get("id") for v in q.get("potions") or []))


def short_card(card, label, aliases):
    """Local display references only. They never enter command resolution."""
    name = g.card_label(card)
    if (aliases is None or not card.get("id") or not label.startswith(name+"@")
            or len(name.rstrip("+")) < (12 if name.isascii() else 6)):
        return label
    identity = compact({k:v for k,v in card.items() if k not in ("index","can_play")})
    if identity in aliases:
        return aliases[identity] + label[len(name):]
    tag = f"#{len(aliases)+1}"
    aliases[identity] = tag
    return tag + ":" + label


def combat(view, plays, dense=False, previous=None, lean=False, aliases=None, refresh=False, panel_lines=None):
    raw = view["frame"]["raw"]
    previous = previous or {}
    player, old = raw.get("player") or {}, previous.get("player") or {}
    if lean:
        if player.get("powers") != old.get("powers"):
            print("自身", buffs(player, dense=True) or "状态清空")
    elif powers := buffs(player, old, dense):
        print(powers)
    if lean and not refresh and raw.get("fool") == previous.get("fool"):
        g.resources(raw, brief=True, show_fool=False, panel_lines=panel_lines)
    else:
        if lean and previous.get("fool") and not raw.get("fool"):
            print("箭与旋律面板消失")
        g.resources(raw, brief=True, panel_lines=panel_lines)
    if raw.get("commands_unavailable"):
        print("命令堆暂不可读")
    commands = raw.get("commands") or []
    unchanged = (dense and len(commands) >= 2 and not raw.get("commands_unavailable")
                 and not previous.get("commands_unavailable") and commands == previous.get("commands"))
    if unchanged:
        print(f"命令堆同前（{len(commands)}条）")
    for i, card in enumerate([] if unchanged else commands):
        print(f"命令{i}", g.card_text(card) or g.label(card))
    enemies, before = raw.get("enemies") or [], previous.get("enemies") or []
    if [e.get("id") for e in enemies] != [e.get("id") for e in before]:
        before = []
    for i, e in enumerate(enemies):
        if lean:
            line = f"敌{i} {e.get('hp','?')}+{e.get('block','?')} {intent(e)}"
            if e.get("powers") != before[i].get("powers"):
                line += " " + (buffs(e, dense=True) or "状态清空")
            print(line)
            continue
        title = f"{i}{g.label(e)}"
        if (dense and before and len(enemies) == 1 and e.get("id") and len(title) > 7
                and g.label(e) == g.label(before[i]) and e.get("combat_index") == before[i].get("combat_index")
                and not e.get("name")):
            title = f"敌{i}"
        print(f"{title} {e.get('hp','?')}+{e.get('block','?')} {intent(e)}",
              buffs(e, before[i] if before else None, dense))
    def choices(i):
        return slots(plays[i], i) if dense else "[" + (",".join(plays[i]) or "-") + "]"
    hand = raw.get("hand") or []
    if any(c.get("costs_x") and plays[i] for i,c in enumerate(hand)):
        was_playable = any(c.get("costs_x") and c.get("can_play") for c in previous.get("hand") or [])
        zero = (raw.get("context") or {}).get("energy") == 0
        was_zero = (previous.get("context") or {}).get("energy") == 0
        if not dense or not was_playable or zero != was_zero or refresh:
            print("X末牌 ?e=正数，X=0单发")
    print(" ".join(f"{i}{short_card(hand[i],label,aliases)}{choices(i)}"
                   for i, label in enumerate(card_items(hand, dense))))
    for line in step.hand_effects(view, dense=dense):
        print(line)


def duplicate_choice_text(view):
    """Distinguish same-name combat choices using the visible candidate order."""
    raw = view["frame"]["raw"]
    cards = raw.get("cards") or []
    if (raw.get("selection_context") or {}).get("purpose") != "combat_choice" or len(cards) < 2:
        return {}
    if len(cards) > 6 and (not cards[0].get("name")
                           or any(c.get("name") != cards[0]["name"] for c in cards)):
        return {}
    groups = defaultdict(dict)
    for i, card in enumerate(cards):
        if not card.get("name"):
            continue
        text = native_text(view, f"c{i}", card)
        if not text:
            text, _ = fill_numbers(g.card_text(card), card)
        groups[card["name"]][i] = text
    lines = {i: text or "无牌文" for group in groups.values()
             if len(group) > 1 and (not any(group.values()) or len(set(group.values())) > 1)
             for i, text in group.items()}
    if len(cards) > 6 and sum(len(s) + 6 for s in lines.values()) > 480:
        return {}
    return lines


def candidates(raw, picks, dense=False, descriptions=None, texts=None, repeat=False):
    ctx = raw.get("selection_context") or {}
    lo, hi = raw.get("min_select", "?"), raw.get("max_select", "?")
    count = f"要求{lo}~{hi}"
    if hi == 999999999 and type(lo) is int and 0 <= lo < hi:
        count = "任意张" if lo == 0 else f"至少{lo}张"
    purpose, source = ctx.get("purpose") or raw.get("decision"), ctx.get("source_zone", "")
    if source == "discard":
        source = "弃牌堆"
        purpose = "界面提示 " + str(purpose) if purpose != "combat_choice" else "战斗选牌"
    if dense and purpose in ("combat_choice","战斗选牌") and lo == hi == 1 and not raw.get("selected_count"):
        purpose = "战斗单选"
        source = {"hand":"手","unknown":"来源不明"}.get(source,source)
        count = ""
    print(purpose, source,
          f"已选{raw.get('selected_count',0)} {count}" if count else "",
          "可确认" if raw.get("can_confirm") else "", "可跳过" if raw.get("can_skip") else "")
    chosen = set(raw.get("selected_indices") or [])
    # Keep individual indices for disabled, marked or differing candidates.
    def zone(c):
        value = c.get("source_zone")
        if not value:
            return ""
        return {"Hand":"手", "Draw":"抽", "Discard":"弃", "Exhaust":"耗"}.get(value, value) + "·"
    cards = raw.get("cards") or []
    entries = []
    start = last = None
    for i, (c, name) in enumerate(zip(cards, card_items(cards, dense))):
        key = None
        if (dense and c.get("id") and c.get("index") == i and i in picks and i not in chosen
                and i not in (descriptions or {}) and source == "deck"):
            key = ({k:v for k,v in c.items() if k != "index"}, (texts or {}).get(f"c{i}"), name)
        if key and last == key:
            entries[-1] = f"c{start}~{i}{zone(c)}{name}!"
        else:
            entries.append(f"c{i}{'*' if i in chosen else ''}{zone(c)}{name}" + ("!" if i in picks else ""))
            start = i
        last = key
    if repeat and not descriptions and len(cards) >= 8 and all(
            c.get("id") and c.get("index")==i for i,c in enumerate(cards)):
        print(f"c0至{len(cards)-1}顺序与牌面同前，可点 c{step.slot_ranges(sorted(picks)) or '-'}"
              f" 已选 c{step.slot_ranges(sorted(chosen)) or '-'}")
    else:
        print(" ".join(entries))
    for i, text in sorted((descriptions or {}).items()):
        print(f"c{i}", text)
    for a in raw.get("alternatives") or []:
        print(a.get("label", "?"))


def reward_choices(frame, *, menu_only=False):
    """Preserve every original card slot and verify each extra menu entry."""
    raw = frame.get("raw") or {}
    cards = raw.get("cards") or []
    alternatives = raw.get("alternatives") or []
    if (frame["screen"] != "CARD_SELECTION" or raw.get("decision") != "card_reward"
            or not cards or not raw.get("can_skip") or raw.get("can_confirm")
            or any(raw.get(k) for k in ("selected_indices", "selected_count", "selection_context"))
            or any(raw.get(k) is not None for k in ("min_select", "max_select"))
            or not alternatives or alternatives[0].get("label") != "跳过"):
        return None
    cmds = [o["command"] for o in frame["options"]]
    n = len(cards)
    if (len(cmds) != n + len(alternatives) or cmds[n]["action"] != "skip_card_reward"
            or cmds[n].get("args") or any(c["action"] != "select_card_reward"
            or c.get("args") != {"card_index": i} for i, c in enumerate(cmds[:n]))):
        return None
    entries = [] if menu_only else [f"{i}=c{i}{item(c, True)}" for i, c in enumerate(cards)]
    entries.append(f"{n}=跳过")
    for j, alt in enumerate(alternatives[1:], 1):
        cmd, label = cmds[n+j], alt.get("label")
        if (alt.get("index") != j or not isinstance(label, str) or not label.strip()
                or cmd["action"] != "choose_reward_alternative"
                or cmd.get("args") != {"alternative_index": j, "label": label}):
            return None
        entries.append(f"{n+j}={label}")
    return " ".join(entries)


def bundle_rows(raw):
    if raw.get("bundle_preview"):
        return [("预览", raw["bundle_preview"])]
    return [(f"包{b['index']}", b.get("cards") or []) for b in raw.get("bundles") or []]


def event_body(raw):
    text = g.plain_text(raw.get("event_text") or "").strip()
    return "" if re.fullmatch(r"\S+\.description", text, re.I) else text


MAP_SIGNS = {"Ancient": "先古", "Monster": "怪", "Unknown": "?", "Elite": "精", "Treasure": "宝",
             "Shop": "店", "RestSite": "火", "Boss": "boss"}


def route_examples(frame, *, detail=False):
    """One connected public path per menu entry. Never rank entries or predict encounters."""
    options = [(i, o["command"].get("args")) for i, o in enumerate(frame["options"])
               if o["command"]["action"] == "select_map_node"]
    if not options or (not detail and len(options) == 1):
        return ""
    raw = frame["raw"]
    layout = raw.get("map") or {}

    def coord(v):
        if isinstance(v, dict) and type(v.get("row")) is int and type(v.get("col")) is int:
            return v["row"], v["col"]

    nodes = {}
    for row in layout.get("rows") or []:
        if not isinstance(row, list):
            return ""
        for v in row:
            key = coord(v)
            if key is None or key in nodes:
                return ""
            nodes[key] = v

    def score(path):
        kinds = [nodes[p]["type"] for p in path]
        fire = next((p[0] for p in path if nodes[p]["type"] == "RestSite"), float("inf"))
        return kinds.count("Elite"), -kinds.count("RestSite"), fire

    # Solve backwards to the first boss. A missing or non-forward edge invalidates
    # the parent too: dropping one branch could overstate the minimum elite count.
    paths = {}
    for point in sorted(nodes, reverse=True):
        node = nodes[point]
        if node.get("type") == "Boss":
            paths[point] = (point,)
        elif node.get("type") in MAP_SIGNS and isinstance(node.get("children"), list):
            children = [coord(c) for c in node["children"]]
            if children and all(c in paths and c[0] > point[0] for c in children):
                paths[point] = (point,) + min((paths[c] for c in children), key=score)

    current = coord(layout.get("current_coord"))
    floor = (raw.get("context") or {}).get("floor")
    choices = {coord(v): v.get("type") for v in raw.get("choices") or [] if coord(v)}
    examples = []
    for i, args in options:
        path = paths.get(coord(args))
        if not path or choices.get(path[0]) != nodes[path[0]]["type"]:
            return ""
        elites, neg_fires, _ = score(path)
        steps = []
        for offset, (row, col) in enumerate(path):
            kind = nodes[row, col]["type"]
            symbol = MAP_SIGNS[kind]
            if detail:
                steps.append(f"{row},{col}{symbol}")
            elif kind == "RestSite":
                standard = current and current[0] + 1 == floor and row == floor + offset
                steps.append(f"火F{row+1}" if standard else f"火行{row}")
                break
            else:
                steps.append(symbol)
        examples.append(f"{i}={elites}精{-neg_fires}火 " + ("→" if detail else "").join(steps))
    title = "到boss示例（精英最少时火堆最多）"
    if detail:
        return title + "\n" + "\n".join(examples)
    return title + " 估进场血药 " + " | ".join(examples)


def short_map(rows):
    """Factor out the row only if every edge goes to the immediately following row."""
    lines = ["行|列地点>下行列，@当前 *标记"]
    for nodes in rows:
        if not nodes:
            return None
        row = nodes[0].get("row")
        if type(row) is not int or row < 0:
            return None
        cells = []
        for v in nodes:
            col, kind, children = v.get("col"), v.get("type"), v.get("children")
            if (type(col) is not int or col < 0 or type(v.get("row")) is not int
                    or v["row"] != row or not isinstance(kind, str) or kind not in MAP_SIGNS or not isinstance(children, list)
                    or any(not isinstance(c, dict) or type(c.get("row")) is not int or c["row"] != row+1
                           or type(c.get("col")) is not int or c["col"] < 0 for c in children)):
                return None
            marks = ("*" if v.get("marked") else "") + ("@" if v.get("current") else "")
            cells.append(f"{col}{MAP_SIGNS[kind]}{marks}>" + ",".join(str(c["col"]) for c in children))
        lines.append(f"{row}|" + " ".join(cells))
    return "\n".join(lines) if rows else None


def map_node_ok(node):
    if (not isinstance(node, dict) or type(node.get("row")) is not int
            or type(node.get("col")) is not int or not isinstance(node.get("type"), str)):
        return False
    children = node.get("children")
    return children is None or (isinstance(children, list) and all(
        isinstance(c, dict) and type(c.get("col")) is int and ("row" not in c or type(c["row"]) is int)
        for c in children))


def map_details(frame, *, short=False):
    """Keep all nodes, branches, marks and route examples. No new game observation."""
    layout = (frame.get("raw") or {}).get("map") or {}
    rows = layout.get("rows", []) if isinstance(layout, dict) else None
    if not isinstance(rows, list) or any(not isinstance(r, list) or not all(map(map_node_ok, r)) for r in rows):
        print("地图连线不完整，核对现场后再选路")
        return
    if frame["screen"] == "MAP" and (routes := route_examples(frame, detail=True)):
        print(routes)
    if not rows:
        print("当前没有地图连线")
        return
    def cell(v):
        # Preserve nonstandard destinations instead of implying adjacent rows.
        dest = ",".join(str(c["col"]) if c.get("row") == v["row"]+1
                        else f"({c.get('row','?')},{c['col']})" for c in v.get("children") or [])
        return (f"{v['row']},{v['col']}{v['type']}" + ("*" if v.get("marked") else "")
                + ("@" if v.get("current") else "") + ">" + dest)
    full = "\n".join(" ".join(cell(v) for v in row) for row in rows)
    small = short_map(rows) if short else None
    print(small if small and len(small) < len(full) else full)


def overview(view, show_boss=True, short=False, *, dense=False, previous=None, reward_text=False, lean=False,
             aliases=None, reuse_drinks=False, repeat=False, refresh=False, defer_map=False):
    frame = view["frame"]
    raw = frame.get("raw") or {}
    screen = frame["screen"]
    if show_boss and (line := lineup(view)):
        print(line)
    drinks = None
    if dense and screen == "COMBAT":
        indices = [p.get("index") for p in (raw.get("player") or {}).get("potions") or []]
        if all(type(i) is int for i in indices) and len(set(indices)) == len(indices):
            drinks = {i: [] for i in indices}
    purchases = shop_menus(frame) if dense and screen == "SHOP" and "cards" in raw else None
    panel_lines = panel_rows(frame, previous) if dense and raw.get("combat_panels") else None
    plays, picks, others = menu(frame, drinks, purchases, panel_lines)
    print(header(frame, short, drinks, dense, previous, lean, reuse_drinks))
    if frame["screen"] == "COMBAT" and any(p.get("id") == "POTION.FOUL_POTION" and p.get("can_use")
                                          for p in (raw.get("player") or {}).get("potions") or []):
        print("污浊药水会打到自己")
    if screen == "REST_PICKER":
        for line in raw.get("prompt") or []:
            print(g.plain_text(line))
        for button in raw.get("buttons") or []:
            if button["selected"] or button["disabled"]:
                print("已选" if button["selected"] else "不可用", button["label"])
    if screen == "COMBAT":
        combat(view, plays, dense, previous, lean, aliases, refresh, panel_lines)
    else:
        if line := g.fool_line(raw):
            print(line)
        show_reward = reward_text and len(raw.get("cards") or []) <= 5
        if (dense or show_reward) and (reward := reward_choices(frame, menu_only=show_reward)):
            cards = raw["cards"]
            if show_reward:
                for i in range(len(cards)):
                    print(f"{i}=", end="")
                    inspect(view, f"card c{i}")
            print(reward)
            others = ""
        elif screen == "CARD_BUNDLE":
            groups = bundle_rows(raw)
            show_text = reward_text and sum(len(cards) for _, cards in groups) <= 6
            offset = 0
            for title, cards in groups:
                if show_text:
                    for i in range(offset, offset + len(cards)):
                        print(title, end=" ")
                        inspect(view, f"card c{i}")
                else:
                    print(title, " ".join(f"c{i}{item(c, dense)}" for i, c in enumerate(cards, offset)))
                offset += len(cards)
            if not groups:
                print("当前预览无牌面，可取消预览后对照各包")
        elif screen == "CARD_SELECTION":
            src = raw.get("selection_context") or {}
            if src.get("in_combat") and raw.get("enemies") and not repeat:
                ctx, p = raw["context"], raw["player"]
                print(f"R{ctx.get('round')} E{ctx.get('energy')} B{p.get('block')}", buffs(p,dense=True))
                for j, enemy in enumerate(raw["enemies"]):
                    print(f"{j}{g.label(enemy)} {enemy['hp']}+{enemy['block']} {intent(enemy)}", buffs(enemy,dense=True))
                if raw.get("picker_prompt"):
                    print("提示", " ".join(g.plain_text(raw["picker_prompt"]).split())[:100])
                if (src.get("complete_hand") and src.get("purpose") in ("combat_choice","discard")
                        and raw.get("min_select")==raw.get("max_select")==1 and chains.visible(raw)):
                    print("全手单选，确认留位可接 stay槽")
            candidates(raw, picks, dense, duplicate_choice_text(view) if reward_text else None,
                       view.get("card_text"), repeat)
        elif screen == "CARDS_VIEW" and raw.get("cards"):
            print("仅查看", " ".join(f"c{i}{item(c)}" for i, c in enumerate(raw["cards"])))
        elif screen == "SHOP" and "cards" in raw:
            for action,(key,title) in SHOP.items():
                stock = []
                for c in raw.get(key) or []:
                    if not c.get("is_stocked"):
                        continue
                    index = c["index"]
                    label = item(c) if key == "cards" else g.label(c)
                    tag = f"{index}{label}${c['cost']}{'*' if c.get('on_sale') else ''}"
                    if purchases is not None:
                        number = purchases[action,index]
                        tag += f"[{number if number is not None else '-'}]"
                    stock.append(tag)
                print(title if purchases is not None else key, " ".join(stock))
            print("删牌", raw.get("card_removal_cost", "?"))
            if raw.get("shop_potions_full"):
                print("药槽已满，弃药不会自动购买，腾空后再选购药。"
                      if any(o["command"]["action"] == "discard_potion" for o in frame["options"])
                      else "药槽已满，当前不能弃药。")
        elif screen == "MAP":
            if not defer_map and (routes := route_examples(frame)):
                print(routes)
            marks = [(p["row"], p["col"]) for row in (raw.get("map") or {}).get("rows", [])
                     for p in row if p.get("marked")]
            if marks:
                print("标记", marks)
        elif raw.get("options"):
            print(raw.get("event_name") or screen)
            if (body := event_body(raw)) and any(not v.get("description") and not v.get("is_proceed")
                                                 for v in raw["options"]):
                print(body if len(body) <= 240 else body[:240] + "… 用 event 读全文")
            for v in raw["options"]:
                locked = v.get("is_locked") or v.get("is_enabled") is False
                print(v.get("index"), v.get("title"), g.card_text(v),
                      "锁定" if locked else "", "致死" if v.get("will_kill_player") else "")
        elif raw.get("rewards"):
            for v in raw["rewards"]:
                print(v["index"], v["reward_type"], v.get("description") or "名称未知",
                      "不可领" if not v.get("claimable") else "")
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


def draw_labels(raw):
    """Name ID-only, unordered public draw entries, without inferring upgrades or new cards."""
    draw = raw.get("draw_pile_public") or []
    if not draw or any(set(c) != {"id"} or not isinstance(c["id"], str) for c in draw):
        return None
    names, ids = defaultdict(set), defaultdict(set)
    for pile in ((raw.get("player") or {}).get("deck"), raw.get("hand"),
                 raw.get("discard_pile"), raw.get("exhaust_pile")):
        for c in pile or []:
            key, name = c.get("id"), c.get("name")
            if key and name:
                name = re.sub(r"\+\d*$", "", name) if c.get("upgraded") or c.get("is_upgraded") else name
                names[key].add(name)
                ids[name].add(key)
    labels = {}
    for c in draw:
        key = c["id"]
        name = next(iter(names[key])) if len(names[key]) == 1 else ""
        labels[key] = name if name and len(ids[name]) == 1 else g.label(c)
    # Short IDs are often cheaper than localized titles. Only replace lists
    # with enough long IDs to pay for the qualification in the header.
    if (len(set(labels.values())) != len(labels)
            or sum(len(k.removeprefix("CARD.")) - 3 * len(n) for k,n in labels.items()
                   if n != k.removeprefix("CARD.")) < 18):
        return None
    counts = Counter(c["id"] for c in draw)
    return " ".join(labels[k] + (f"×{n}" if n > 1 else "") for k,n in sorted(counts.items()))


def spec_summary(spec):
    """Keep conditions, non-default rules and even implicit numbers on untranslated cards."""
    out = dict(spec)
    for field, default in (("schema_version", 1), ("source_zone", "none"),
                           ("destination_zone", "none"), ("card_filter", "any"),
                           ("condition", None), ("trigger", None)):
        if out.get(field) == default:
            out.pop(field, None)
    values = out.get("values")
    if isinstance(values, list):
        short = []
        for value in values:
            if (isinstance(value, dict) and set(value) ==
                    {"id", "base_value", "source", "offset", "explicit", "upgradable"}
                    and value["source"] == "fixed" and value["offset"] == 0
                    and type(value["base_value"]) in (int, float)
                    and type(value["explicit"]) is bool and type(value["upgradable"]) is bool
                    and re.fullmatch(r"\w+", str(value["id"]))):
                short.append(f'{value["id"]}={value["base_value"]}'
                             + ("↑" if value["upgradable"] else "")
                             + ("" if value["explicit"] else "(隐式)"))
            else:
                short.append(value)
        out["values"] = short
    return compact(out)


def fill_numbers(text, data):
    """Plain scalar fields only. Never evaluate a template or substitute previews."""
    values = data.get("stats")
    if not isinstance(values, dict) or not values or "{" not in text:
        return text, data
    fields = defaultdict(list)
    for key in values:
        if isinstance(key, str):
            fields[key.lower()].append(key)
    used = set()

    def fill(match):
        keys = fields.get(match[1].lower(), [])
        if len(keys) != 1 or type(values[keys[0]]) is not int or values[keys[0]] < 0:
            return match[0]
        used.add(keys[0])
        return str(values[keys[0]])

    pattern = r"(?<![\d{])\{([a-zA-Z][a-zA-Z0-9_]*)\}(?![\d}])"
    if "}{" in text or re.search(r"\{[^{}]*\{", text) or text.count("{") != text.count("}"):
        return text, data
    rendered = re.sub(pattern, fill, text)
    if not used:
        return text, data
    return rendered, dict(data, stats={k:v for k,v in values.items() if k not in used})


def concise_details(data, *, text="", token=""):
    """Only takes fields already filtered for the focused card query."""
    info = dict(data)
    specs = info.get("runtime_specs")
    summarized = (isinstance(specs, list) and specs and len(compact(specs)) > 240
                  and all(isinstance(s, dict) and s.get("opcode") and
                          s.get("schema_version") == 1 for s in specs))
    placeholder = not text.strip() or re.fullmatch(r"\S+\.description", text.strip(), re.I)
    if not (specs and placeholder):
        info.pop("id", None)
    parts = [str(info.pop(k)) for k in ("type", "target_type", "rarity") if k in info]
    def numbers(stats):
        # Unify 12.0 and 12 for display only. Never round fractional previews.
        if not isinstance(stats, dict):
            return stats
        return {k:int(v) if type(v) is float and v.is_integer() else v for k,v in stats.items()}
    preview = numbers(info.get("preview_stats"))
    for k, label in (("stats", "基础"), ("preview_stats", "预览")):
        if values := info.pop(k, None):
            parts.append(label + compact(numbers(values)))
    targets = info.pop("preview_by_target", None)
    if targets:
        by_value = defaultdict(list)
        for entry in targets:
            if (not isinstance(entry, dict) or set(entry) != {"enemy_index", "stats"}
                    or type(entry["enemy_index"]) is not int or not isinstance(entry["stats"], dict)):
                info["preview_by_target"] = targets
                break
            if entry["stats"]:
                by_value[compact(numbers(entry["stats"]))].append(str(entry["enemy_index"]))
        else:
            if preview and (same := by_value.pop(compact(preview), None)):
                parts[-1] = "预览=目标" + ",".join(same) + compact(preview)
            parts.extend("目标" + ",".join(ids) + value for value, ids in by_value.items())
    if info.get("keywords") == []:
        del info["keywords"]
    if summarized:
        del info["runtime_specs"]
        if placeholder:
            parts.extend(spec_summary(s) for s in specs)
        parts.append(f"规格×{len(specs)} 详查 detail {token}")
    if info:
        parts.append(compact(info))
    return " ".join(parts)


def native_text(view, token, card):
    entries = view.get("card_text")
    if not isinstance(entries, dict):
        return ""
    if token.startswith("power."):
        row = entries.get(token)
    elif token[0] in "hcdpr" or token.startswith(("sp", "sr")):
        zone = token[:2] if token[0] == "s" else token[:1]
        row = entries.get(zone + str(int(token[len(zone):])))
    else:
        return ""
    sources = ("tooltip",) if token[0] in "prs" else ("label", "pile")
    if (not isinstance(row, dict) or not card.get("id") or row.get("id") != card["id"]
            or not isinstance(row.get("text"), str) or row.get("source") not in sources):
        return ""
    text = g.plain_text(row["text"])
    if not text or re.fullmatch(r"\S+\.description", text, re.I):
        return ""
    if row["source"] == "tooltip":
        title = row.get("title")
        return (g.plain_text(title) + " " if isinstance(title,str) else "") + text
    return ("界面 " if row["source"] == "label" else "牌面 ") + text


def inspect(view, query):
    """Whitelisted public fields only. No generic raw dump or arbitrary code."""
    frame = view["frame"]
    r = frame.get("raw") or {}
    p = r.get("player") or {}
    op, *args = query.split()
    zones = {"h": r.get("hand"), "c": r.get("cards"), "d": p.get("deck"),
             "p": p.get("potions"), "r": p.get("relics"), "a": r.get("commands")}
    if frame["screen"] == "CARD_BUNDLE":
        zones["c"] = [c for _, cards in bundle_rows(r) for c in cards]
    if frame["screen"] == "SHOP" and r.get("decision") == "shop":
        zones.update(sr=r.get("relics"), sp=r.get("potions"))
    if op in ("card", "detail") and args:
        for token in args:
            zone = token[:2] if token[0] == "s" else token[:1]
            if zone not in zones or not token[len(zone):].isdecimal():
                raise ValueError("card h0 c1 d2 p0 r0 a0；商店 sr0 sp1")
            items = zones[zone] or []
            i = int(token[len(zone):])
            if zone in ("c", "sr", "sp") and frame["screen"] == "SHOP":
                matches = [v for v in items if v.get("index") == i and v.get("is_stocked")]
                c = matches[0] if len(matches)==1 else None
            else:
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
            data = {k: c[k] for k in keys if c.get(k) is not None}
            native = native_text(view, token, c)
            text = native or g.card_text(c)
            if zone in ("sp", "sr"):
                data["cost"] = c.get("cost")
            full = (op == "detail" or not (c.get("name") or (zone in ("sp", "sr") and native))
                    or not (text or data.get("runtime_specs")))
            label = item(c, dense=not full) if token[0] not in "prs" else g.label(c)
            if native and full and token[0] in "hcd":
                data["template"] = c.get("description")
            elif native and not full and "{" not in native and "}" not in native:
                # Mods can keep base values from other modes. These remain available in detail.
                data.pop("stats", None)
                data.pop("vars", None)
                if data.get("keywords"):
                    data["keywords"] = [k for k in data["keywords"] if not str(k).lstrip("-").isdecimal()]
            elif not native and not full:
                text, data = fill_numbers(text, data)
            if not full and isinstance(c.get("enchantment"), str) and c["enchantment"].startswith("ENCHANTMENT."):
                data.pop("enchantment", None)  # Already included with its amount in the label.
            if not full and zone in ("h","c","d","a") and data.get("shoot") is True:
                data.pop("shoot")  # Already shown as ↗.
            print(token, label, text, compact(data) if full else
                  concise_details(data, text=text, token=token))
    elif op == "event":
        print(event_body(r) or "当前无事件正文")
    elif op == "resources":
        resources = {key: r[key] for key in chains.RESOURCES if key in r}
        if resources or not r.get("combat_panels"):
            print(compact(resources))
        if r.get("combat_panels"):
            g.resources(r, explain_disabled=True)
    elif op == "power":
        for who, unit in enumerate([p, *(r.get("enemies") or [])], -1):
            for index, v in enumerate(unit.get("powers") or []):
                tip = native_text(view, f"power.{who}.{index}", v)
                if not args or any(s in g.label(v) or s in v.get("id","") or s in tip for s in args):
                    print("自" if who == -1 else who, g.label(v), g.power_value(v), tip or g.card_text(v))
    elif op in ("deck", "relics") and op not in p:
        print("当前界面未提供" + ("牌组" if op == "deck" else "遗物"))
    elif op == "deck":
        deck = p.get("deck") or []
        print(len(deck), " ".join(f"d{i}{item(c)}" for i, c in enumerate(deck)) if args else grouped(deck))
    elif op == "relics":
        print(" ".join(f"r{i}{g.label(v)}" + (f"={v['counter']}" if v.get("counter") is not None else "")
                       for i, v in enumerate(p.get("relics") or [])))
    elif op == "piles":
        for k in ("draw_pile_public", "discard_pile", "exhaust_pile"):
            if k == "draw_pile_public" and (names := draw_labels(r)):
                print("抽牌堆（无序，升级未知）", names)
                continue
            print(k, grouped(sorted(r.get(k) or [], key=lambda c: c.get("id",""))))
    elif op == "map":
        print(lineup(view) or "首领未知")
        map_details(frame)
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
        raise ValueError("未知查询，查药水/遗物用 card p0 r0，其他见 help all")
