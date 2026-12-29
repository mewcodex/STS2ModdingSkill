"""Explicit single-player chains. No queued input, retries or arbitrary code."""

import copy
import re

import step


def normal(obs):
    return obs["control"]["ready"] and obs["frame"].get("reason") in (None, "", "decision_available")


def advanced(before, after):
    a, b = before["control"], after["control"]
    return normal(after) and a["session"] == b["session"] and b["revision"] > a["revision"]


def visible(raw):
    return bool(raw.get("enemies")) and all(
        e.get("intents") and all(a.get("type") not in (None, "", "未知", "Unknown") for a in e["intents"])
        for e in raw["enemies"]
    )


def one(frame, action, **args):
    options = [
        i
        for i, op in enumerate(frame["options"])
        if op["command"]["action"] == action and (op["command"].get("args") or {}) == args
    ]
    if len(options) != 1:
        raise ValueError(f"{action} 未找到唯一合法项")
    return str(options[0])


def require(value, why):
    if not value:
        raise ValueError(why)


def parse(token):
    name, sep, tail = token.partition("?")
    guard = {}
    if sep:
        for part in tail.split(","):
            m = re.fullmatch(r"(e|b|hp|t\d+|s\d+|(?:p|t\d+)\.[\w-]+)=(\d+)", part)
            require(m and m[1] not in guard, "条件用 e=费用,b=盾,hp=血,t0=敌0血,s0=敌0盾")
            guard[m[1]] = int(m[2])
    return name, guard


def power_condition(raw, key, expected):
    owner, name = key.split(".")
    if owner == "p":
        unit = raw["player"]
    else:
        index = int(owner[1:])
        require(index < len(raw["enemies"]), "状态目标不在场")
        unit = raw["enemies"][index]

    def normalized(label):
        return label.removeprefix("POWER.").removesuffix("_POWER").replace("_", "").lower()

    found = [p for p in unit.get("powers") or [] if normalized(p["id"]) == normalized(name.upper())]
    require(
        len(found) == 1 and found[0].get("visible_amount", found[0].get("amount")) == expected,
        f"{key} 层数不符",
    )
    return found[0]


def matches(raw, guard):
    if not guard:
        return
    values = dict(e=raw["context"]["energy"], b=raw["player"]["block"], hp=raw["player"]["hp"])
    for n, enemy in enumerate(raw["enemies"]):
        values[f"t{n}"] = enemy["hp"]
        values[f"s{n}"] = enemy["block"]
    for k, value in guard.items():
        if "." in k:
            power_condition(raw, k, value)
        else:
            require(values.get(k) == value, f"{k} 不符合预期")


def changed_as_planned(before, after, args, guard=None, basic=False):
    """Match a public deterministic transition, including all untouched state."""
    if not advanced(before, after) or after["frame"]["screen"] != "COMBAT":
        return False
    r = copy.deepcopy(before["frame"]["raw"])
    actual = after["frame"]["raw"]
    guard = guard or {}
    card = r["hand"].pop(args["card_index"])
    r["context"]["energy"] = guard.get("e", r["context"]["energy"] - card["cost"])
    if "hp" in guard:
        r["player"]["hp"] = guard["hp"]
    # Explicit public power guards can account for e.g. Bash changing the next preview.
    buffs = [key for key in guard if "." in key]
    for key in buffs:
        try:
            power = power_condition(actual, key, guard[key])
        except ValueError:
            return False
        owner = key.split(".")[0]
        if owner != "p" and int(owner[1:]) >= len(r["enemies"]):
            return False
        unit = r["player"] if owner == "p" else r["enemies"][int(owner[1:])]
        powers = unit.setdefault("powers", [])
        idx = next((i for i, p in enumerate(powers) if p["id"] == power["id"]), len(powers))
        powers[idx : idx + 1] = [power]
    stats = card.get("stats") or {}
    target = args.get("target_index")
    if not basic:
        stats = card.get("preview_stats") or stats
        if target is not None:
            stats = next(
                (
                    p["stats"]
                    for p in card.get("preview_by_target") or []
                    if p.get("enemy_index") == target and p.get("stats")
                ),
                stats,
            )
    if target is not None:
        e = r["enemies"][target]
        hit = stats.get("damage", 0)
        if not isinstance(hit, int) or hit < 0:
            return False
        hits = (card.get("stats") or {}).get("hitcount", 1)
        if not isinstance(hits, int) or hits < 1:
            return False
        hit *= hits
        e["hp"] = guard.get(f"t{target}", e["hp"] - max(0, hit - e["block"]))
        e["block"] = guard.get(f"s{target}", max(0, e["block"] - hit))
        if e["hp"] <= 0:
            return False
    block = stats.get("block", 0)
    if not isinstance(block, int):
        return False
    r["player"]["block"] = guard.get("b", r["player"]["block"] + block)
    for i, c in enumerate(r["hand"]):
        c["index"] = i
        # Losing affordability also disables unplayed expensive cards.
        if (
            c.get("can_play")
            and isinstance(c.get("cost"), int)
            and c["cost"] > r["context"]["energy"]
            and not c.get("costs_x")
        ):
            c["can_play"] = False
    if not basic:
        # A counter tick is benign only if the rest of the frame also matches.
        for old, new in zip(r["player"].get("relics") or [], actual["player"].get("relics") or []):
            count = old.get("counter")
            if isinstance(count, int) and count >= 0 and new.get("counter") == count + 1:
                old["counter"] += 1
        if buffs:
            for c, new in zip(r["hand"], actual.get("hand") or []):
                for key in ("preview_stats", "preview_by_target"):
                    if key in c and key in new:
                        c[key] = new[key]
            # Weak changes damage, never the identity, number or kind of intents.
            for i, (e, new) in enumerate(zip(r["enemies"], actual.get("enemies") or [])):
                if any(k.lower() in (f"t{i}.weak", f"t{i}.weak_power") for k in buffs):
                    for a, b in zip(e.get("intents") or [], new.get("intents") or []):
                        if isinstance(b.get("damage"), int) and 0 <= b["damage"] <= (a.get("damage") or 0):
                            a["damage"] = b["damage"]
        if card.get("type") == "Power" and buffs:
            return r == actual
    for key in ("preview_stats", "preview_by_target"):
        card.pop(key, None)
    pile = "discard_pile"
    if not basic and len(actual.get("exhaust_pile") or []) == len(r.get("exhaust_pile") or []) + 1:
        pile = "exhaust_pile"
    card.update(index=len(r[pile]), can_play=False)
    r[pile].append(card)
    return r == actual


def combat_plan(obs, stamp, tokens):
    raw = obs["frame"]["raw"]
    require(visible(step.public_view(obs)["frame"]["raw"]), "意图不明，单步操作")
    result, used = [], []
    for j, (name, guard) in enumerate(tokens):
        for key in guard:
            match = re.match(r"[ts](\d+)", key)
            require(not match or int(match[1]) < len(raw["enemies"]), "条件目标不在场")
        if name == "end":
            require(j == len(tokens) - 1, "end 只能放在最后")
            result.append((None, guard))
            continue
        require(name.isdecimal(), "战斗用首帧出牌菜单号")
        cmd = step.resolve(obs, stamp, name)["command"]
        args = cmd.get("args") or {}
        require(
            cmd["action"] == "play_card" and set(args) in ({"card_index"}, {"card_index", "target_index"}),
            "特殊动作单独提交",
        )
        idx = args["card_index"]
        require(0 <= idx < len(raw["hand"]) and idx not in used, "不能重复或猜测手牌")
        card = raw["hand"][idx]
        require(card.get("id") and card.get("can_play") is not False, "手牌身份或可用性不明")
        if "target_index" in args:
            require(0 <= args["target_index"] < len(raw["enemies"]), "特殊目标单独提交")
        if j < len(tokens) - 1:
            require(
                isinstance(card.get("cost"), int)
                and card["cost"] >= 0
                and not any(card.get(k) for k in ("costs_x", "star_costs_x", "star_cost", "shoot")),
                "可变费用、星星或射击牌只放末步",
            )
        result.append((dict(args, card_index=idx - sum(u < idx for u in used)), guard))
        used.append(idx)
    return result


def combat_token(view, args, guard):
    f = view["frame"]
    r = f["raw"]
    require(f["screen"] == "COMBAT" and visible(r), "画面变化或意图不明")
    matches(r, guard)
    if args is not None:
        return one(f, "play_card", **args)
    require(
        r["context"]["energy"] == 0
        and not (r.get("combat_panels") or r.get("commands") or r.get("commands_unavailable"))
        and all(
            o["command"]["action"] in ("end_turn", "use_potion", "discard_potion") for o in f["options"]
        ),
        "有费用或其他动作，请复核后单发 end",
    )
    require(not any(step.hand_effects(view)), "存在特殊状态或手牌提示，请单独决定结束")
    damage = 0
    for e in r["enemies"]:
        for a in e["intents"]:
            if "attack" in a["type"].lower() or a.get("damage") is not None:
                require(isinstance(a.get("damage"), int) and a["damage"] >= 0, "攻击伤害不明")
                damage += a["damage"]
    require(r["player"]["hp"] + r["player"]["block"] > damage, "可能致死，请重新核对")
    return "end"


REWARDS = {"gold": "Gold", "card": "Card", "potion": "Potion", "relic": "Relic"}
CHEST = {"open": "ui_open_chest", "take": "ui_claim_chest_relic"}
MAP = re.compile(r"map:(\d+):(\d+)(?::([A-Za-z_]+))?(\*)?")
PICK = re.compile(r"c(\d+)")


def reward_id(frame, token):
    return [
        {k: v for k, v in x.items() if k != "index"}
        for x in frame["raw"].get("rewards") or []
        if x["reward_type"] == REWARDS[token]
    ]


def navigation(frame, token):
    screen, r = frame["screen"], frame["raw"]
    if token in REWARDS:
        require(screen == "REWARD", "不在奖励页")
        rewards = [x for x in r.get("rewards") or [] if x["reward_type"] == REWARDS[token]]
        require(len(rewards) == 1 and rewards[0].get("claimable"), "奖励缺失、重复或不可领")
        return one(frame, "ui_claim_reward", reward_index=rewards[0]["index"])
    if token == "next":
        if screen == "REWARD":
            require(not r.get("rewards") and not r.get("blocked_potion"), "仍有奖励，不能连发放弃")
            return one(frame, "ui_proceed_rewards")
        require(screen in ("CHEST", "REST", "SHOP", "EVENT") and len(frame["options"]) == 1, "需要重新选择")
        return one(frame, "ui_proceed")
    if token in CHEST:
        require(screen == "CHEST" and len(frame["options"]) == 1, "宝箱需要重新选择")
        return one(frame, CHEST[token])
    m = MAP.fullmatch(token)
    require(m and screen == "MAP", "未到预定地图")
    row, col = int(m[1]), int(m[2])
    choices = [p for p in r["choices"] if p["row"] == row and p["col"] == col]
    require(
        len(choices) == 1
        and (not m[3] or choices[0]["type"] == m[3])
        and bool(choices[0].get("marked")) == bool(m[4]),
        "路线、节点类型或标记变化",
    )
    return one(frame, "select_map_node", row=row, col=col)


def navigation_plan(obs, stamp, names):
    # Only the first step can use a number, and only for a currently visible reward.
    if names[0].isdecimal():
        cmd = step.resolve(obs, stamp, names[0])["command"]
        f = obs["frame"]
        require(
            f["screen"] == "CARD_SELECTION"
            and f["raw"].get("decision") == "card_reward"
            and cmd["action"] in ("select_card_reward", "skip_card_reward"),
            "数字开头仅限当前卡奖",
        )
    for i, token in enumerate(names):
        if not i and token.isdecimal():
            continue
        require(
            token in REWARDS or token in CHEST or token == "next" or MAP.fullmatch(token),
            f"未知导航动作 {token}",
        )
        if token in REWARDS:
            require(token not in names[:i], "同类奖励逐个决定")
        if token == "card":
            require(i == len(names) - 1, "打开卡奖后重新决定")
        if MAP.fullmatch(token):
            require(i == len(names) - 1 or names[i + 1] == "open", "选路后只可接开箱")
    return names


def select_plan(raw, names):
    require(raw.get("decision") == "card_select" and raw.get("selection_context"), "非多选画面")
    slots = []
    for name in names:
        m = PICK.fullmatch(name)
        if not m:
            require(name == "confirm" and len(slots) == len(names) - 1, "确认只能放在最后")
            slots.append(None)
            continue
        i = int(m[1])
        require(
            i < len(raw["cards"])
            and i not in slots
            and i not in (raw.get("selected_indices") or [])
            and raw["cards"][i].get("id"),
            "候选重复、已选或不存在",
        )
        slots.append(i)
    count = raw.get("selected_count", 0) + sum(i is not None for i in slots)
    require(count <= raw["max_select"], "超过可选张数")
    if slots[-1] is None:
        require(count >= raw.get("min_select", 0), "未达到确认张数")
    return slots


def select_token(frame, first, chosen, slot):
    r = frame["raw"]
    require(
        frame["screen"] == "CARD_SELECTION"
        and r.get("decision") == "card_select"
        and r.get("selection_context") == first["selection_context"]
        and r.get("context") == first.get("context")
        and r.get("selected_count", 0) == first.get("selected_count", 0) + len(chosen),
        "选牌来源或数量变化",
    )
    original = first["cards"]
    cards = r["cards"]
    if len(cards) == len(original):
        require(
            cards == original
            and set(r.get("selected_indices") or [])
            == set(first.get("selected_indices") or []) | set(chosen),
            "牌表或选中实例变化",
        )
        index = slot
    else:
        left = [
            dict(c, index=i) for i, c in enumerate(c for j, c in enumerate(original) if j not in chosen)
        ]
        require(left == cards, "候选重排或身份变化")
        index = None if slot is None else slot - sum(i < slot for i in chosen)
    if slot is None:
        require(r.get("can_confirm"), "不能确认")
        return one(frame, "confirm_selection")
    return f"card:{index}:{original[slot]['id']}"


def run(api, obs, stamp, command, hide=False):
    """Validate the entire syntax first, then resolve one action per fresh observation."""
    tokens = [parse(t) for t in command.split()[1:]]
    require(2 <= len(tokens) <= 12, "chain 需要 2~12 个明确动作")
    require(normal(obs) and stamp == step.key(obs), "首帧不可用或已变化")
    first = obs["frame"]
    names = [name for name, _ in tokens]
    combat = first["screen"] == "COMBAT"
    selection = first["screen"] == "CARD_SELECTION" and PICK.fullmatch(names[0])
    if combat:
        require(not hide, "隐藏意图时单步操作")
        plan = combat_plan(obs, stamp, tokens)
    else:
        require(not any(g for _, g in tokens), "仅战斗支持数值条件")
        plan = select_plan(first["raw"], names) if selection else navigation_plan(obs, stamp, names)
    submitted = 0
    for i, item in enumerate(plan):
        try:
            view = step.public_view(obs, hide)
            if combat:
                args, guard = item
                token = combat_token(view, args, guard)
            elif selection:
                token = select_token(view["frame"], first["raw"], plan[:i], item)
            else:
                if item in REWARDS and first["screen"] == "REWARD":
                    require(reward_id(first, item) == reward_id(view["frame"], item), "奖励内容变化")
                token = item if item.isdecimal() else navigation(view["frame"], item)
            option = step.resolve(obs, stamp, token)
        except (ValueError, IndexError, KeyError, TypeError) as exc:
            if not submitted:
                raise
            return obs, f"已提交{submitted}/{len(plan)} 停在 {names[i]} · {exc}"
        try:
            status = api.apply(obs, option)
            submitted += 1
            obs = api.get(ready=True)
        except (OSError, RuntimeError) as exc:
            raise RuntimeError(f"第{i+1}/{len(plan)}步回执或观察异常，核对记录 · {exc}") from exc
        receipt = f"已提交{submitted}/{len(plan)}"
        if status != "completed" or not normal(obs):
            return obs, f"{receipt} {status} {obs['frame'].get('reason') or ''}"
        if not advanced(view, obs):
            return obs, receipt + " 会话或版本不符"
        if submitted == len(plan):
            return obs, "completed"
        after = step.public_view(obs, hide)
        if combat:
            if not changed_as_planned(view, after, args, tokens[i + 1][1]):
                return obs, receipt + " 战斗结算变化"
        else:
            old = view["frame"]["raw"].get("context") or {}
            new = after["frame"]["raw"].get("context") or {}
            if old.get("act") != new.get("act") or (
                not MAP.fullmatch(names[i]) and old.get("floor") != new.get("floor")
            ):
                return obs, receipt + " 幕或楼层变化"
        stamp = step.key(obs)
