"""Explicit conditional sequences over public observations, shared by both consoles."""
import re

import chains as ch
from chains import require
import step

ALIASES = {"e": "end", "e!": "end!", "g": "gold", "ok": "confirm"}
END = ("end", "end!")
REST = ("heal", "smith", "lift")
K = re.compile(r"k(\d+)")
H = re.compile(r"h(\d+)(?:@(\d+))?")
PICK_ADD = re.compile(r"(c\d{1,6})\+([A-Za-z0-9_.-]{1,64})")
STAY = re.compile(r"stay(\d+)(?:@(\d+))?")
POTION = re.compile(r"p(\d+)")
DYNAMIC = re.compile(r"(?:picked|find:(?P<name>[^@?\s]+))(?:@(?P<target>\d+))?")
ERRORS = (ValueError, IndexError, KeyError, TypeError)


def ready(obs):
    ctrl = obs["control"]
    return (ch.normal(obs) and not ctrl.get("busy") and not ctrl.get("counter_flashing")
            and not (obs.get("operation_timing") or {}).get("in_flight"))


def check_route(frame, route, combat):
    """Parse a bounded route. Never bind a menu number from an unseen screen."""
    rest = list(route)
    if combat:
        require(rest[0] in ch.REWARDS, "战后只接明确的奖励项")
    elif rest[0].isdecimal():
        menu = int(rest.pop(0))
        require(frame["screen"] == "CARD_SELECTION" and frame["raw"]["decision"] == "card_reward"
                and menu < len(frame["options"]) and frame["options"][menu]["command"]["action"]
                in ("select_card_reward", "skip_card_reward"), "仅可绑定当前卡奖编号")
        require(not rest or rest[0] in ch.REWARDS or rest[0] in ("next", "pass-card"),
                "卡奖后请领奖或用 next 继续")
    elif rest[0] == "leave":
        require(frame["screen"] == "SHOP" and rest[1:2] == ["next"], "离店请写 leave next")
        rest.pop(0)
    if rest[:1] == ["pass-card"]:
        require(route[0].isdecimal() and frame["raw"].get("can_skip") is True
                and route[0] == ch.one(frame, "skip_card_reward"), "仅限明确跳过当前卡奖")
        rest[0] = "next"
    if rest and rest[0] in ch.REWARDS:
        claimed = []
        while rest and rest[0] in ch.REWARDS:
            key = rest.pop(0)
            require(key not in claimed or (key == "gold" and frame["screen"] == "REWARD"
                    and set(claimed) == {"gold"}), "同类奖励需逐个确认")
            require(key != "card" or not rest, "打开卡奖后重新选择")
            claimed.append(key)
        if frame["screen"] == "REWARD":
            for key in set(claimed):
                ch.navigation(frame, key, claimed.count(key))
        require(not rest or rest[0] == "next", "领奖后用 next 继续")
    if not rest:
        return
    before_map = {"open": ["open", "take"], "take": ["take"], "heal": ["heal"], "lift": ["lift"]}
    if rest[0] in before_map:
        steps = before_map[rest[0]]
        if rest == steps[:len(rest)]:
            return
        require(rest[:len(steps)] == steps and rest[len(steps):len(steps)+1] == ["next"],
                "先完成当前房间操作")
        rest = rest[len(steps):]
    if rest in (["smith"], ["shop"]):
        return
    if rest[0] == "next":
        rest.pop(0)
        if not rest:
            return
    node = ch.MAP.fullmatch(rest.pop(0))
    require(node, "继续后只能选路，领奖用 gold/potion/relic/card")
    if rest:
        allowed = {"Treasure": (["open"], ["open", "take"], ["open", "take", "next"]),
                   "RestSite": (["heal"], ["heal", "next"], ["lift"], ["lift", "next"], ["smith"]),
                   "Shop": (["shop"],)}
        require(rest in allowed.get(node[3], ()), "选路后操作与节点类型不符")


def parse(token):
    """Only f accepts the extra cost and status-damage assertions."""
    name, sep, tail = token.partition("?")
    if not sep:
        return ALIASES.get(name, name), {}
    fields, extra = [], {}
    for part in tail.split(","):
        m = re.fullmatch(r"(loss|cost)=(\d+)", part)
        if m:
            require(m[1] not in extra, "重复条件")
            extra[m[1]] = int(m[2])
        else:
            require(part, "条件不能为空")
            fields.append(part)
    _, guard = ch.parse(name + ("?" + ",".join(fields) if fields else ""))
    return ALIASES.get(name, name), {**guard, **extra}


def first_alias(obs, stamp, names):
    """Resolve visible card names and Proceed aliases once, before sending anything."""
    frame = obs["frame"]
    r = frame["raw"]
    if frame["screen"] == "COMBAT":
        # A named step binds to a hand slot, target and full name on the SAME
        # opening screen as numeric menu IDs. Validate the entire plan up front.
        for j, token in enumerate(names):
            if token.startswith("play:"):
                option = step.resolve(obs, stamp, token)
                names[j] = str(frame["options"].index(option))
        return
    if (m := ch.PICK.fullmatch(names[0])) and r.get("decision") == "card_reward":
        idx = int(m[1])
        require(frame["screen"] == "CARD_SELECTION" and idx < len(r["cards"])
                and r["cards"][idx].get("id") and r["cards"][idx].get("index", idx) == idx,
                "卡奖候选不符")
        names[0] = ch.one(frame, "select_card_reward", card_index=idx)
    if names[0].startswith("card:"):
        parts = names[0].split(":", 2)
        require(len(parts) == 3 and parts[1].isdecimal() and parts[2], "用 card:编号:完整名")
        idx = int(parts[1])
        require(frame["screen"] == "CARD_SELECTION" and idx < len(r["cards"]), "请核对当前候选")
        card = r["cards"][idx]
        require(card.get("id") and card.get("index", idx) == idx
                and parts[2] in (card.get("id"), card.get("name")), "候选牌名或位置不符")
        if r.get("decision") == "card_reward":
            names[0] = ch.one(frame, "select_card_reward", card_index=idx)
        else:
            step.resolve(obs, stamp, names[0])
            names[0] = f"c{idx}"
    if names[0].isdecimal() and frame["screen"] in ("REST", "CHEST", "EVENT", "SHOP", "REWARD"):
        require(ch.MAP.fullmatch(names[1]) and names[0] == ch.navigation(frame, "next"),
                "当前菜单号只能是继续按钮，事件选择单发，选路用 f next map:行:列:类型")
        names[0] = "next"


def hand_picker(raw):
    src = raw.get("selection_context") or {}
    require(raw.get("decision") == "card_select" and not raw.get("selected_count")
            and not raw.get("selected_indices") and src.get("provenance") == "gui_selector"
            and src.get("in_combat") is True and src.get("source_zone") == "hand"
            and src.get("purpose") in ("combat_choice", "discard")
            and all(k in src and src[k] == raw[k] for k in ("min_select", "max_select", "can_skip")),
            "需要未选择的战斗手牌弹窗")


def compile_plan(obs, stamp, command, hide, anchor=None):
    require(ready(obs) and stamp == step.key(obs), "首帧不可用或已变化")
    frame = obs["frame"]
    r = frame["raw"]
    tokens = [parse(t) for t in command.split()[1:]]
    require(2 <= len(tokens) <= 12, "f 需要 2~12 个明确动作")
    names = [t for t, _ in tokens]
    if added := PICK_ADD.fullmatch(names[0]):
        require(STAY.fullmatch(names[1]) and (r.get("selection_context") or {}).get("source_zone") == "hand",
                "新增关键词仅支持全手单选后接 stay")
        names[0] = added[1]
    first_alias(obs, stamp, names)
    combat = frame["screen"] == "COMBAT"
    initial = step.public_view(obs, hide)["frame"]["raw"] if combat else anchor
    moves, groups, used = {}, {}, set()
    i = 0
    if ch.PICK.fullmatch(names[0]):
        require(frame["screen"] == "CARD_SELECTION", "c 用当前选牌框，跨屏选手牌用 k")
        while i < len(names) and ch.PICK.fullmatch(names[i]):
            i += 1
        i += int(names[i:i+1] == ["confirm"])
        plan = ch.select_plan(r, names[:i])
        groups[0] = plan
        used.update(plan)
        src = r["selection_context"]
        if i < len(names) and names[i] == "next":
            require(src.get("purpose") == "upgrade" and src.get("source_zone") == "deck"
                    and src.get("in_combat") is False and r["context"].get("room_type") == "RestSite",
                    "仅支持火堆升级后继续，其他选牌单发 f c编号")
        elif i < len(names):
            require(not hide, "隐藏意图，单步操作")
            if src.get("source_zone") == "hand":
                hand_picker(r)
                stay = i < len(names) and STAY.fullmatch(names[i])
                if stay:
                    require(src.get("complete_hand") is True and len(plan)==1 and plan[0] is not None
                            and r["min_select"] == r["max_select"] == 1
                            and ch.visible(r) and obs["control"].get("combat"),
                            "stay 需要完整手牌单选和公开意图")
                    if added:
                        require(added[2] not in (r["cards"][plan[0]].get("keywords") or []),
                                "所选牌已有该关键词，按实际牌面核对")
                    initial = dict(r, hand=r["cards"])
                    used.clear()
                while i < len(names) and (m := STAY.fullmatch(names[i]) if stay else H.fullmatch(names[i])):
                    slot = int(m[1])
                    require(slot < len(r["cards"]) and slot not in used, "原手牌不存在、重复或已选走")
                    if stay:
                        card = r["cards"][slot]
                        require(card.get("index") == slot and type(card.get("cost")) is int
                                and card["cost"] >= 0 and not any(card.get(k) for k in
                                    ("star_cost", "star_costs_x", "shoot", "affliction"))
                                and card.get("target_type") in (("AnyEnemy",) if m[2] is not None
                                                               else ("Self", "AllEnemies", "None", "RandomEnemy")),
                                "stay 请核对槽位、目标和费用")
                        if card.get("costs_x"):
                            require(tokens[i][1].get("e", 0)>0 and i+1==len(names),
                                    "stay 的 X 费牌须末发并标正能量，如 stay2?e=3")
                    args = dict(card_index=slot)
                    if m[2] is not None:
                        require(initial and ch.visible(initial) and int(m[2]) < len(initial["enemies"]),
                                "单体目标需要选牌前的公开战斗画面")
                        args["target_index"] = int(m[2])
                    elif not stay:
                        require(r["cards"][slot].get("target_type") == "Self", "单体牌须明确写 h槽@敌")
                    moves[i] = args
                    used.add(slot)
                    i += 1
            else:
                require(src.get("in_combat") is True and src.get("provenance") == "gui_selector"
                        and src.get("purpose") == "combat_choice" and src.get("source_zone") in ("deck", "discard")
                        and not r.get("selected_count") and not r.get("selected_indices")
                        and r.get("can_skip") == src.get("can_skip") and type(r.get("can_skip")) is bool
                        and r.get("min_select") == src.get("min_select") == 1
                        and r.get("max_select") == src.get("max_select") == 1
                        and len(plan) == 1 and plan[0] is not None
                        and DYNAMIC.fullmatch(names[i]), "仅支持明确的战斗单选入手后续打")
            require(i == len(names) or names[i] == "end" or DYNAMIC.fullmatch(names[i]), "选牌后用 h、stay、picked、find 或 e，见 help pick")
    if combat:
        require(not hide and ch.visible(initial), "意图不明，单步操作")
        if m := POTION.fullmatch(names[0]):
            cmd = step.resolve(obs, stamp, m[1])["command"]
            args = cmd.get("args") or {}
            require(cmd["action"] == "use_potion" and set(args) in ({"potion_index"}, {"potion_index","target_index"}),
                    "p 后写当前使用药水的菜单号")
            pots = [p for p in r["player"].get("potions") or [] if p.get("index") == args["potion_index"]]
            require(len(pots) == 1 and pots[0].get("id") and pots[0].get("can_use") is True,
                    "药水身份或可用性不明")
            if "target_index" in args:
                require(0 <= args["target_index"] < len(r["enemies"]), "特殊药水目标请单发")
            moves[0] = args
            i += 1
        while i < len(names) and names[i].isdecimal():
            args = step.resolve(obs, stamp, names[i])["command"].get("args") or {}
            slot = args.get("card_index")
            require(type(slot) is int and 0 <= slot < len(r["hand"]) and slot not in used,
                    "仅限原手牌且不能重复，首步用药写 p菜单号")
            ch.combat_plan(obs, stamp, [(names[i], {})])
            card = r["hand"][slot]
            require(not card.get("shoot") and not card.get("star_costs_x"), "射击或星星 X 费请单发")
            require(type(card.get("cost")) is int and card["cost"] >= 0, "费用不明")
            if card.get("costs_x"):
                require(i+1 == len(names) or names[i+1] == "end" or names[i+1] in ch.REWARDS,
                        "X 费只能作最后一张牌，可接 e 或领奖，余牌下屏再决定")
                require(i == 0 or tokens[i][1].get("e", 0) > 0, "中途 X 费需写 ?e=预计正能量，如 f 1 3?e=2 e")
            used.add(slot)
            moves[i] = args
            i += 1
            start = i
            while i < len(names) and (m := K.fullmatch(names[i])):
                slot = int(m[1])
                require(slot < len(r["hand"]) and slot not in used, "k 必须是未使用的原手牌槽")
                used.add(slot)
                i += 1
            if start < i:
                groups[start] = [int(n[1:]) for n in names[start:i]]
                if names[i:i+1] == ["confirm"]:
                    groups[start].append(None)
                    i += 1
        require(moves, "请以首屏出牌菜单号或 p药水菜单号开始")
    if i and i < len(names) and (m := DYNAMIC.fullmatch(names[i])):
        require(initial and ch.visible(initial), "需要选牌前的公开战斗画面")
        if m["target"] is not None:
            require(int(m["target"]) < len(initial["enemies"]), "目标不在场")
        if not m["name"]:
            require(not combat and len(groups[0]) == 1 and r["selection_context"]["source_zone"] in ("discard","deck"),
                    "picked 仅接当前牌组或弃牌堆的战斗单选")
            picked = r["cards"][groups[0][0]]
            require(not any(c.get("id") == picked.get("id") for c in initial["hand"])
                    and not any(picked.get(k) for k in ("costs_x", "shoot", "star_costs_x", "star_cost", "affliction"))
                    and picked.get("target_type") in (("AnyEnemy",) if m["target"] is not None
                                                     else ("Self", "AllEnemies", "None")),
                    "首屏已有同 ID 牌，或选择牌和指定目标不符")
        else:
            require(not any(c.get("name") == m["name"] for c in initial["hand"]),
                    "find 只用于首屏没有的新增牌")
            require("cost" in tokens[i][1] or known_cost(initial, m["name"]) is not None,
                    "找新牌须写完整名和 ?cost=费用，或首屏已有唯一已知费用")
        moves[i] = {"dynamic": m}
        i += 1
    if i and i < len(names) and names[i] in END:
        require(i == len(names)-1 and moves.get(i-1, {}) is not None, "e 只放最后")
        require(names[i] == "end" or (combat and not groups and all("card_index" in a for a in moves.values())),
                "用药、弹窗或找牌后不用 e!")
        moves[i] = None
        i += 1
    if i < len(names):
        check_route(frame, names[i:], bool(moves))
    live = set(range(len(r.get("hand") or [])))
    for j, (_, guard) in enumerate(tokens):
        if guard:
            require(j in moves and not {"rng", "out", "orb"}.intersection(guard),
                    "f 仅核对当前值，转移条件用 chain")
            require("loss" not in guard or (names[j] == "end" and guard["loss"] > 0), "loss 只接普通 e，须为正数")
            require("cost" not in guard or DYNAMIC.fullmatch(names[j]), "cost 只接 picked 或 find")
            require(initial or not any("." in k or k.startswith(("s","t","r")) for k in guard), "缺少战斗首屏")
            ch.expand_power_suffixes(initial or {}, guard)
            ch.validate_guard(initial or r, initial or r, guard, j)
            for k in guard:
                if k.startswith("fee"):
                    slot = int(k[3:])
                    require(j and slot in live and not r["hand"][slot].get("costs_x"),
                            "费用只能核对尚未离手的首屏定费手牌")
        if j in moves and moves[j] and "card_index" in moves[j]:
            live.discard(moves[j]["card_index"])
        if j in groups:
            live.difference_update(groups[j])
    return names, [g for _, g in tokens], moves, groups


def known_cost(raw, name):
    costs = {c.get("cost") for c in (raw.get("hand") or []) + (raw["player"].get("deck") or [])
             if c.get("name") == name and not c.get("costs_x")}
    if len(costs) == 1:
        cost = costs.pop()
        if type(cost) is int and cost >= 0:
            return cost


def identity(card):
    return {k: v for k, v in card.items()
            if k not in ("index", "can_play", "preview_stats", "preview_by_target", "cost")}


def verify_cards(expected, actual, *, exact=False, positions=None):
    # Across a picker even an extra candidate invalidates the hand mapping.
    require(len(actual) == len(expected) if exact else len(actual) >= len(expected), "手牌数量变化")
    for i, a in zip(positions if positions is not None else range(len(expected)), expected):
        b = actual[i]
        require(a.get("id") and b.get("index", i) == i and identity(a) == identity(b)
                and (not exact or a.get("cost") == b.get("cost")), "原手牌身份、顺序或候选变化")


def align_hand(expected, slots, actual, source, control):
    """Only a native proof may move an original slot past a newly inserted card."""
    positions = list(range(len(expected)))
    if source is not None and ("hand_step" in source or "hand_step" in control):
        proof = control.get("hand_step")
        require(isinstance(proof, dict) and source.get("combat") and source["combat"] == control.get("combat")
                and type(proof.get("from_revision")) is int and proof["from_revision"] == source["revision"],
                "未核实出牌前的战斗画面")
        positions = proof.get("kept_slots")
        require(isinstance(positions, list) and len(positions) == len(expected)
                and all(type(i) is int and 0 <= i < len(actual) for i in positions)
                and positions == sorted(set(positions)), "原牌或目标已变，无法核实留位")
        require(all(c.get("id") and type(c.get("index")) is int and c["index"] == i
                    for i, c in enumerate(actual)), "手牌槽位不明")
    verify_cards(expected, actual, positions=positions)
    kept = dict(zip(positions, slots))
    return ([kept.get(i) for i in range(len(actual))],
            [c for i, c in enumerate(actual) if i not in kept])


def same_scene(old, new, last):
    a, b = old["context"], new["context"]
    require(a.get("act") is not None and a["act"] == b["act"] and a.get("floor") is not None, "幕变化")
    if node := ch.MAP.fullmatch(last):
        require(b["floor"] == a["floor"]+1 and node[3] == b["room_type"], "未到预定房间")
    else:
        require(all(a.get(k) == b.get(k) for k in ("floor", "room_type", "current_boss")), "楼层或房间变化")
    require((old.get("player") or {}).get("id") == (new.get("player") or {}).get("id"), "角色变化")


def check_combat(before, r, guard):
    # Do not infer the full outcome of a card. Protect target identity and
    # visible risk independently of any state the player chose to assert.
    require(ch.visible(r), "意图不明")
    if not before:
        return
    require(before["context"]["round"] == r["context"]["round"], "回合变化")
    require("hp" in guard or r["player"]["hp"] >= before["player"]["hp"], "受到伤害")
    enemies = r["enemies"]
    require(len(enemies) == len(before["enemies"])
            and len({e.get("instance_id") for e in enemies}) == len(enemies), "敌人数量或实例变化")
    for a, b in zip(before["enemies"], enemies):
        require(a.get("id") and a.get("instance_id") and 0 < b["hp"] <= a["hp"]
                and all(a.get(k) == b.get(k) for k in ("id", "instance_id", "index", "max_hp", "is_hittable")),
                "敌人身份或可选性变化")
        require(len(a["intents"]) == len(b["intents"]), "意图变化")
        for x, y in zip(a["intents"], b["intents"]):
            require(x["type"] == y["type"] and x.get("hits") == y.get("hits")
                    and (x.get("damage") == y.get("damage")
                         or (type(x.get("damage")) is int and type(y.get("damage")) is int
                             and 0 <= y["damage"] < x["damage"])), "意图变化或伤害提高")
    for k in guard:
        if re.fullmatch(r"r\d+", k):
            n = int(k[1:])
            require(before["player"]["relics"][n]["id"] == r["player"]["relics"][n]["id"], "遗物变化")


def route_token(frame, name):
    if name == "shop":
        require(frame["screen"] == "SHOP" and frame["raw"].get("decision") == "navigation", "未到商店入口")
        return ch.one(frame, "ui_open_shop")
    if name.isdecimal():
        return name
    if name in REST:
        raw = frame["raw"]
        require(frame["screen"] == "REST" and raw.get("decision") == "rest_site", "未到火堆")
        choices = [o for o in raw["options"] if o.get("option_id") == name.upper() and o.get("is_enabled") is True]
        require(len(choices) == 1, "火堆选项不可用")
        return ch.one(frame, "choose_option", option_index=choices[0]["index"])
    return ch.navigation(frame, name)


class Sequence:
    def __init__(self, obs, stamp, command, hide, anchor=None):
        origin, played = anchor if anchor else (None, None)
        self.names, self.guards, self.moves, self.groups = compile_plan(obs, stamp, command, hide, origin)
        self.first = step.public_view(obs, hide)
        f = self.first["frame"]
        raw = f["raw"]
        self.stay = bool(len(self.names)>1 and STAY.fullmatch(self.names[1]) and 0 in self.groups)
        if self.stay:
            origin, played = dict(raw, hand=raw["cards"]), None
        self.original = raw.get("hand") if f["screen"] == "COMBAT" else raw.get("cards")
        self.cards = list(self.original or [])
        if self.stay and (added := PICK_ADD.fullmatch(command.split()[1])):
            pos = self.groups[0][0]
            card = self.cards[pos]
            self.cards[pos] = dict(card, keywords=[*(card.get("keywords") or []), added[2]])
        self.slots = list(range(len(self.cards)))
        self.initial = raw if f["screen"] == "COMBAT" else origin
        self.before = self.initial
        self.rewards = f if f["screen"] == "REWARD" else None
        self.from_pool = (raw.get("selection_context") or {}).get("source_zone") in ("deck", "discard")
        if f["screen"] == "CARD_SELECTION" and self.moves and origin:
            same_scene(origin, raw, "")
            require(origin["context"]["round"] == raw["context"]["round"]
                    and raw["player"]["hp"] >= origin["player"]["hp"], "选牌前后回合或血量变化")
            self.remaining = [card for i, card in enumerate(origin["hand"]) if i != played]
        self.plays = []
        self.play_source = None
        self.panels = raw.get("combat_panels")
        self.panel_review = False
        self.picker = None
        self.group_attack = bool(origin and played is not None and len(origin["enemies"]) > 1
                                 and origin["hand"][played].get("target_type") == "AllEnemies")
        self.drawn = False

    def enter_picker(self, frame, i):
        r = frame["raw"]
        require(frame["screen"] == "CARD_SELECTION", "未出现选牌框")
        if i:
            hand_picker(r)
            require(r["context"]["round"] == self.before["context"]["round"]
                    and r["player"]["hp"] >= self.before["player"]["hp"], "回合或血量变化")
            verify_cards(self.cards, r["cards"], exact=True)
            plan = ch.select_plan(r, ["confirm" if k is None else f"c{self.slots.index(k)}"
                                      for k in self.groups[i]])
        else:
            plan = self.groups[i]
        self.picker = (r, plan, i)

    def pick(self, frame, i):
        first, plan, start = self.picker
        j = i-start
        token = ch.select_token(frame, first, plan[:j], plan[j], ch.planned_sequence(first, plan))
        if j+1 == len(plan):
            for k in sorted((x for x in plan if x is not None and not self.stay), reverse=True):
                self.slots.pop(k)
                self.cards.pop(k)
            if self.from_pool and self.moves and not start:
                self.cards = self.remaining
                self.slots = [None] * len(self.cards)
            self.picker = None
        return token

    def returned(self, r, m, guard):
        """Resolve by exact public face. No slot fallback or choice between copies."""
        if m["name"]:
            name = m["name"]
            cost = guard.get("cost", known_cost(self.initial, name))
            def matches(card):
                return card.get("name") == name
        else:
            first = self.first["frame"]["raw"]
            picked = first["cards"][self.groups[0][0]]
            cost = guard.get("cost", picked.get("cost"))
            def matches(card):
                return card.get("id") == picked["id"]
        require(not any(matches(c) for c in self.initial["hand"]), "首屏已有同名牌，不能确认新入手牌")
        found = [(n,c) for n,c in enumerate(r["hand"]) if matches(c)]
        require(len(found) == 1, "未找到唯一匹配的入手牌")
        pos, card = found[0]
        require(card.get("id") and card.get("index", pos) == pos and card.get("cost") == cost
                and type(cost) is int and cost >= 0 and not card.get("costs_x") and not card.get("star_cost")
                and not card.get("affliction"), "入手牌费用或牌面不符")
        if not m["name"]:
            require(identity(picked) == identity(card), "入手牌与所选牌的公开牌面不符")
        else:
            require(not card.get("enchantment") and not card.get("enchantments"),
                    "新牌有附魔，请单独核对")
        require(self.slots[pos] is None, "仅查找新增手牌")
        args = {}
        if m["target"] is not None:
            args["target_index"] = int(m["target"])
        return pos, args

    def combat(self, view, i):
        f = view["frame"]
        require(f["screen"] == "COMBAT", "不在战斗出牌页")
        r = f["raw"]
        guard = self.guards[i]
        if self.stay and i == 1:
            ctrl, prev = view["control"], self.first["control"]
            require(ctrl.get("combat") == prev["combat"] and type(ctrl.get("retained_from")) is int
                    and ctrl["retained_from"] == prev["revision"], "未核实原手牌与目标留位")
            require(r["context"].get("energy") == self.before["context"].get("energy")
                    and r["player"]["hp"] == self.before["player"]["hp"], "选牌后费用或血量变化")
            require(self.before["player"].get("block") == r["player"].get("block")
                    and self.before["context"].get("stars") == r["context"].get("stars"),
                    "选牌后格挡或星数变化")
            verify_cards(self.cards, r["hand"], exact=True)
        check_combat(self.before, r, guard)
        self.slots, extra = align_hand(self.cards, self.slots, r["hand"], self.play_source, view["control"])
        require(not any(c.get("affliction") or c.get("id") in step.END_DAMAGE for c in extra),
                "新手牌存在特殊效果")
        self.drawn |= bool(extra)
        self.cards = list(r["hand"])
        now = {(f"fee{self.slots.index(int(k[3:]))}" if k.startswith("fee") else k): v
               for k, v in guard.items() if k not in ("cost", "loss")}
        args = self.moves[i]
        if args and "potion_index" in args:
            ch.matches(r, now)
            return ch.one(f, "use_potion", **args)
        if args is None:
            loss = guard.get("loss", 0)
            require(not any(c.get("affliction") for c in self.cards), "回合末效果需复核")
            effects = [c for c in self.cards if c.get("id") in step.END_DAMAGE]
            if effects or loss:
                values = [(c.get("stats") or {}).get("damage") for c in effects]
                require(loss and all(c["id"] in ("CARD.BURN", "CARD.INFECTION") for c in effects)
                        and all(type(v) is int and v > 0 for v in values) and sum(values) == loss,
                        "仅可明确核对灼伤、感染面值合计 e?loss=N")
            forgo = None
            if self.names[i] == "end!":
                require(not self.drawn, "出现新手牌，请复核后结束")
                initial = self.first["frame"]["raw"]
                require(r["player"].get("potions") == initial["player"].get("potions")
                        and all(c.get("cost") == self.original[k].get("cost")
                                for k, c in zip(self.slots, self.cards)), "余牌费用或药水变化")
                forgo = (self.first, self.plays)
            require(not self.panel_review, "有可用按钮、面板变化或状态不明，请复核后单发 end")
            return ch.combat_token(view, None, now, forgo=forgo, known_loss=loss, inactive_panels=self.panels)
        if "dynamic" in args:
            pos, args = self.returned(r, args["dynamic"], guard)
        else:
            slot = args["card_index"]
            pos = self.slots.index(slot)
            require(self.cards[pos]["cost"] == self.original[slot]["cost"] or f"fee{pos}" in now,
                    "原牌费用变化")
        card = self.cards[pos]
        require(type(card.get("cost")) is int and card["cost"] >= 0 and card.get("can_play") is True
                and not any(card.get(k) for k in ("star_costs_x", "shoot")), "费用或可用性变化")
        if card.get("costs_x"):
            require((self.first["frame"]["screen"] == "COMBAT" or self.stay) and type(r["context"]["energy"]) is int
                    and r["context"]["energy"] > 0, "X 费须有明确正能量且从战斗首屏绑定")
        if card.get("star_cost"):
            stars = r["context"].get("stars")
            require(type(stars) is int and type(card["star_cost"]) is int
                    and 0 < card["star_cost"] <= stars, "星数不明或不足")
        if self.group_attack:
            self.group_attack = not all(f"t{j}" in guard for j in range(len(r["enemies"])))
            require(not self.group_attack or "target_index" not in args, "群攻后需核对单体目标")
        if "target_index" in args:
            require(r["enemies"][args["target_index"]].get("is_hittable", True), "目标不可选")
        if card.get("target_type") == "AllEnemies" and len(r["enemies"]) > 1:
            self.group_attack = True
        live = dict(args, card_index=pos)
        self.plays.append((live, now))
        self.before = r
        self.slots.pop(pos)
        self.cards.pop(pos)
        return ch.combat_token(view, live, now)

    def resolve(self, view, i):
        frame = view["frame"]
        if i in self.moves or i in self.groups:
            require(view["control"].get("combat") == self.first["control"].get("combat"), "战斗已变")
        if self.names[-1] in END and (self.panels or frame["raw"].get("combat_panels")):
            buttons = step.panel_index(frame)
            self.panel_review |= (self.panels != frame["raw"].get("combat_panels")
                                  or not buttons or any(opts for _, opts in buttons.values()))
        if i in self.groups:
            self.enter_picker(frame, i)
        if self.picker:
            return self.pick(frame, i)
        if i in self.moves:
            if self.before is None:
                first = self.first["frame"]["raw"]
                require(first["context"]["round"] == frame["raw"]["context"]["round"]
                        and first["player"]["hp"] <= frame["raw"]["player"]["hp"], "回合或血量变化")
            return self.combat(view, i)
        name = self.names[i]
        if name == "pass-card":
            return ch.pass_card(self.first["frame"], frame)
        if name in ch.REWARDS:
            if self.rewards is None:
                self.rewards = frame
            claimed = self.names[:i].count(name)
            prior = ch.reward_id(self.rewards, name)
            # Newly revealed card rewards can only be opened, never selected.
            if prior or name != "card":
                require(prior[claimed:] == ch.reward_id(frame, name), "奖励内容变化")
            return ch.navigation(frame, name, self.names[i:].count(name))
        return route_token(frame, name)

    def pending(self, view, after, option, j):
        if not ready(after) or not ch.advanced(view, after):
            return False
        if j in self.groups and option["command"]["action"] == "play_card":
            same_scene(view["frame"]["raw"], after["frame"]["raw"], self.names[j-1])
            self.enter_picker(after["frame"], j)
            first, plan, _ = self.picker
            token = ch.select_token(after["frame"], first, [], plan[0])
            step.resolve(after, step.key(after), token)
            return True
        if self.picker:
            first, plan, start = self.picker
            return ch.pending_pick(view, after, option, first, plan, j-start)
        return ch.pending_map(view, after, option, self.names[j])


def run(api, obs, stamp, command, hide=False, anchor=None):
    seq = Sequence(obs, stamp, command, hide, anchor)
    total = len(seq.names)
    for i, name in enumerate(seq.names):
        view = step.public_view(obs, hide)
        try:
            if i:
                same_scene(previous, view["frame"]["raw"], seq.names[i-1])
            token = seq.resolve(view, i)
            option = step.resolve(obs, stamp, token)
            seq.play_source = view["control"] if option["command"]["action"] == "play_card" else None
            boundary = getattr(api, "before_chain_step", None)
            if boundary is not None:
                boundary(obs, option)
        except ERRORS as exc:
            if not i:
                raise
            return obs, f"已提交{i}/{total} 停在 {name} · {exc}"
        previous = view["frame"]["raw"]
        j = i+1
        receipt = f"已提交{j}/{total}"
        try:
            status = api.apply(obs, option)
            obs = api.get(ready=True)
            # Only a proven selector or empty-reward transition can continue
            # across pending. Re-read once, never resubmit the preceding click.
            if status == "pending" and j < total:
                try:
                    proven = seq.pending(view, obs, option, j)
                except ERRORS as exc:
                    return obs, f"{receipt} pending · {exc}"
                if proven:
                    stable = step.key(obs)
                    obs = api.get(ready=False)
                    if ready(obs) and stable == step.key(obs):
                        status = "completed"
        except (OSError, RuntimeError) as exc:
            raise RuntimeError(f"第{j}/{total}步回执或观察异常，核对记录 · {exc}") from exc
        if status != "completed" or not ready(obs):
            return obs, f"{receipt} {status} {obs['frame'].get('reason') or ''}"
        if not ch.advanced(view, obs):
            return obs, receipt + " 会话或版本不符"
        stamp = step.key(obs)
    return obs, "completed"
