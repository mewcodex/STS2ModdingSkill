"""Explicit conditional sequences over public observations, shared by both consoles."""
import re

import chains as ch
from chains import require
import step

ALIASES = {"e": "end", "e!": "end!", "g": "gold", "ok": "confirm"}
END = ("end", "end!")
REST = ("heal", "smith", "lift")
K = re.compile(r"k(\d+)")
H = re.compile(r"h(\d+)")
ERRORS = (ValueError, IndexError, KeyError, TypeError)


def ready(obs):
    ctrl = obs["control"]
    return (ch.normal(obs) and not ctrl.get("busy") and not ctrl.get("counter_flashing")
            and not (obs.get("operation_timing") or {}).get("in_flight"))


def check_route(frame, route, combat):
    """A route cannot bind a choice index on a screen that has not appeared."""
    rest = list(route)
    if combat:
        require(rest[0] in ("gold", "card"), "战后只接唯一金币或打开卡奖")
    elif rest[0].isdecimal():
        menu = int(rest.pop(0))
        require(frame["screen"] == "CARD_SELECTION" and frame["raw"]["decision"] == "card_reward"
                and menu < len(frame["options"]) and frame["options"][menu]["command"]["action"]
                in ("select_card_reward", "skip_card_reward"), "仅可绑定当前卡奖编号")
    elif rest[0] == "leave":
        require(frame["screen"] == "SHOP", "请核对当前商店")
        rest.pop(0)
    if rest and rest[0] == "gold":
        rest.pop(0)
    if rest == ["card"]:
        return
    if combat:
        require(not rest or rest[0] == "next", "战后金币只接开卡奖或继续")
    if rest and rest[0] == "next":
        rest.pop(0)
        require(not rest or ch.MAP.fullmatch(rest[0]), "继续后只能选路")
    if not rest:
        return
    node = ch.MAP.fullmatch(rest[0])
    if node:
        rest.pop(0)
        if not rest:
            return
        require((node[3] == "Treasure" and rest[0] == "open")
                or (node[3] == "RestSite" and rest[0] in REST), "须写明 Treasure 或 RestSite")
    require(rest in (["open"], ["open", "take"], ["open", "take", "next"], ["take"],
                     ["take", "next"], ["heal"], ["heal", "next"], ["smith"], ["lift"], ["lift", "next"]), "路线或房间动作不符")


def hand_picker(raw):
    src = raw.get("selection_context") or {}
    require(raw.get("decision") == "card_select" and not raw.get("selected_count")
            and not raw.get("selected_indices") and src.get("provenance") == "gui_selector"
            and src.get("in_combat") is True and src.get("source_zone") == "hand"
            and src.get("purpose") in ("combat_choice", "discard")
            and all(k in src and src[k] == raw[k] for k in ("min_select", "max_select", "can_skip")),
            "需要未选择的战斗手牌弹窗")


def compile_plan(obs, stamp, command, hide):
    require(ready(obs) and stamp == step.key(obs), "首帧不可用或已变化")
    frame = obs["frame"]
    r = frame["raw"]
    tokens = [ch.parse(t) for t in command.split()[1:]]
    require(2 <= len(tokens) <= 12, "f 需要 2~12 个明确动作")
    names = [ALIASES.get(t, t) for t, _ in tokens]
    combat = frame["screen"] == "COMBAT"
    picks = ch.PICK.fullmatch(names[0])
    moves, groups = {}, {}
    used = set()
    i = 0
    if picks:
        require(frame["screen"] == "CARD_SELECTION", "c 用当前选牌框，跨屏选手牌用 k")
        while i < len(names) and ch.PICK.fullmatch(names[i]):
            i += 1
        i += int(names[i:i+1] == ["confirm"])
        plan = ch.select_plan(r, names[:i])
        groups[0] = plan
        used.update(plan)
        if i < len(names) and names[i] == "next":
            src = r["selection_context"]
            require(src.get("purpose") == "upgrade" and src.get("source_zone") == "deck"
                    and src.get("in_combat") is False and r["context"].get("room_type") == "RestSite",
                    "仅支持火堆升级后继续")
        elif i < len(names):
            require(H.fullmatch(names[i]) or names[i] == "end", "选牌后仅接自身牌、e 或火堆继续")
        if i < len(names) and (H.fullmatch(names[i]) or names[i] in END):
            hand_picker(r)
            require(not hide, "隐藏意图，单步操作")
            while i < len(names) and (m := H.fullmatch(names[i])):
                slot = int(m[1])
                require(slot < len(r["cards"]) and slot not in used
                        and r["cards"][slot].get("target_type") == "Self", "h 仅接未选中的自身牌")
                moves[i] = {"card_index": slot}
                used.add(slot)
                i += 1
            if i < len(names) and names[i] == "end":
                moves[i] = None
                i += 1
            require(i == len(names), "弹窗起手只接 h自身牌 或 e")
    if combat:
        require(not hide and ch.visible(step.public_view(obs)["frame"]["raw"]), "意图不明，单步操作")
        fight = []
        while i < len(names) and names[i].isdecimal():
            args = step.resolve(obs, stamp, names[i])["command"].get("args") or {}
            slot = args.get("card_index")
            require(type(slot) is int and 0 <= slot < len(r["hand"]) and slot not in used, "只用未打出、未选走的原手牌")
            require(all(int(k[3:]) not in used for k in tokens[i][1] if k.startswith("fee")),
                    "不能核对已离手牌的费用")
            require(not any(r["hand"][slot].get(k) for k in ("costs_x", "star_costs_x", "shoot")),
                    "X 费或射击请单发或用严格链末步")
            used.add(slot)
            moves[i] = args
            fight.append((names[i], tokens[i][1]))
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
        require(fight, "请以首屏出牌菜单号开始")
        if i < len(names) and names[i] in END:
            require(i == len(names)-1 and (not groups or names[i] == "end"), "e 只放最后，选牌后不用 e!")
            require(all(int(k[3:]) not in used for k in tokens[i][1] if k.startswith("fee")),
                    "不能核对已离手牌的费用")
            moves[i] = None
            fight.append((names[i], tokens[i][1]))
            i += 1
        # Reuse strict syntax, menu, target and public condition validation.
        ch.combat_plan(obs, stamp, [(n, dict(g)) for n, g in fight])
    if i < len(names):
        check_route(frame, names[i:], combat)
    for j, (_, guard) in enumerate(tokens):
        if guard:
            require(j in moves and combat and not {"rng", "out", "orb"}.intersection(guard),
                    "f 仅支持出牌和结束前的当前值条件，转移条件用 chain")
            ch.expand_power_suffixes(step.public_view(obs)["frame"]["raw"], guard)
    return names, [g for _, g in tokens], moves, groups


def identity(card):
    return {k: v for k, v in card.items()
            if k not in ("index", "can_play", "preview_stats", "preview_by_target", "cost")}


def verify_cards(expected, actual, *, exact=False):
    # Appended draws never acquire a selectable original slot. Across a picker
    # even an extra candidate would invalidate the hand-to-picker mapping.
    require(len(actual) == len(expected) if exact else len(actual) >= len(expected), "手牌数量变化")
    for i, (a, b) in enumerate(zip(expected, actual)):
        require(a.get("id") and b.get("index", i) == i and identity(a) == identity(b)
                and (not exact or a.get("cost") == b.get("cost")), "原手牌身份、顺序或候选变化")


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
    def __init__(self, obs, stamp, command, hide):
        self.names, self.guards, self.moves, self.groups = compile_plan(obs, stamp, command, hide)
        self.first = step.public_view(obs, hide)
        f = self.first["frame"]
        raw = f["raw"]
        self.original = raw.get("hand") if f["screen"] == "COMBAT" else raw.get("cards")
        self.cards = list(self.original or [])
        self.slots = list(range(len(self.cards)))
        self.before = raw if f["screen"] == "COMBAT" else None
        self.plays = []
        self.picker = None
        self.group_attack = False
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
            for k in sorted((x for x in plan if x is not None), reverse=True):
                self.slots.pop(k)
                self.cards.pop(k)
            self.picker = None
        return token

    def combat(self, view, i):
        f = view["frame"]
        require(f["screen"] == "COMBAT", "不在战斗出牌页")
        r = f["raw"]
        guard = self.guards[i]
        check_combat(self.before, r, guard)
        verify_cards(self.cards, r["hand"])
        extra = r["hand"][len(self.cards):]
        require(not any(c.get("affliction") or c.get("id") in step.END_DAMAGE for c in extra),
                "新手牌存在特殊效果")
        self.drawn |= bool(extra)
        self.slots.extend([None] * len(extra))
        self.cards = list(r["hand"])
        now = {(f"fee{self.slots.index(int(k[3:]))}" if k.startswith("fee") else k): v
               for k, v in guard.items()}
        args = self.moves[i]
        if args is None:
            require(not any(c.get("id") in step.END_DAMAGE or c.get("affliction") for c in self.cards),
                    "回合末效果需复核")
            forgo = None
            if self.names[i] == "end!":
                require(not self.drawn, "出现新手牌，请复核后结束")
                initial = self.first["frame"]["raw"]
                require(r["player"].get("potions") == initial["player"].get("potions")
                        and all(c.get("cost") == self.original[k].get("cost")
                                for k, c in zip(self.slots, self.cards)), "余牌费用或药水变化")
                forgo = (self.first, self.plays)
            return ch.combat_token(view, None, now, forgo=forgo)
        slot = args["card_index"]
        pos = self.slots.index(slot)
        card = self.cards[pos]
        require(type(card.get("cost")) is int and card["cost"] >= 0 and card.get("can_play") is True
                and not any(card.get(k) for k in ("costs_x", "star_costs_x", "shoot"))
                and (card["cost"] == self.original[slot]["cost"] or f"fee{pos}" in now),
                "原牌费用或可用性变化")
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
        return route_token(frame, self.names[i])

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


def run(api, obs, stamp, command, hide=False):
    seq = Sequence(obs, stamp, command, hide)
    total = len(seq.names)
    for i, name in enumerate(seq.names):
        view = step.public_view(obs, hide)
        try:
            if i:
                same_scene(previous, view["frame"]["raw"], seq.names[i-1])
            token = seq.resolve(view, i)
            option = step.resolve(obs, stamp, token)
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
