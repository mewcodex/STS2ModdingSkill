"""Explicit single-player chains. No queued input, retries or arbitrary code."""

import copy
import json
import re

import step

# Only these public, read-only resources may be predicted. Never mask hand,
# actions, intents, or arbitrary frame fields. Equality remains exact.
RESOURCES = {"front": str, "spear": list, "clocks": list}


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "条件字段重复")
    return obj


NOTES = {"哇": "Wah", "啾": "Cho", "叽": "Ki"}


def panel_after(raw, text):
    old = raw.get("fool")
    match = re.fullmatch(r"([0-9]+)/(无|[哇啾叽]{1,3})", text)
    require(match and isinstance(old, dict)
            and set(old) == {"arrow_slots", "available_arrows", "melodies", "melody_count"}
            and type(old["arrow_slots"]) is int and int(match[1]) <= old["arrow_slots"],
            "在下一步写预期箭数与完整旋律，如 2~1/哇啾")
    notes = [] if match[2] == "无" else [NOTES[c] for c in match[2]]
    return dict(old, available_arrows=int(match[1]), melodies=notes, melody_count=len(notes))


def countdowns(raw, text):
    result = {}
    for key in text.split(","):
        require(re.fullmatch(r"(?:p|t[0-9]+)\.\*?[\w-]+", key), "dec 需要公开状态名")
        bound = {key: 0}
        expand_power_suffixes(raw, bound)
        key = next(iter(bound))
        found = power_matches(raw, key)
        require(len(found) == 1, "递减状态不唯一")
        value = found[0].get("visible_amount", found[0].get("amount"))
        require(type(value) is int and key not in result, "递减值不明或重复")
        result[key] = value
    return result


def tokens_for(command, raw=None):
    """Optional exact resource projection follows the guarded action as JSON."""
    rest = command.partition(" ")[2].strip()
    dec = {}
    if rest.startswith("dec="):
        require(raw is not None, "dec 仅限公开战斗")
        head, _, rest = rest.partition(" ")
        dec = countdowns(raw, head[4:])
        rest = rest.lstrip()
    tokens = []
    while rest:
        pieces = rest.split(None, 1)
        word = pieces[0]
        rest = pieces[1] if len(pieces) == 2 else ""
        text, sep, panel = word.partition("~")
        name, guard = parse(text)
        if sep:
            require(raw is not None and tokens, "面板条件只能写在之后的战斗动作上")
            guard["fool"] = panel_after(raw, panel)
        if tokens and dec:
            expand_power_suffixes(raw, guard)
            for key, value in dec.items():
                same = [k for k in guard if "." in k and k.split(".")[0] == key.split(".")[0]
                        and power_matches(raw, k) == power_matches(raw, key)]
                require(not same and value > len(tokens), "递减条件重复或将归零，需单独核对")
                guard[key] = value - len(tokens)
        if rest.startswith("{"):
            obj, end = json.JSONDecoder(object_pairs_hook=_unique).raw_decode(rest)
            require(end == len(rest) or rest[end].isspace(), "面板条件后需要空格")
            require(
                obj and all(k in RESOURCES and type(v) is RESOURCES[k] for k, v in obj.items()),
                "只接受 front 字符串、spear 或 clocks 列表",
            )
            guard.update(obj)
            rest = rest[end:].lstrip()
        tokens.append((name, guard))
    return tokens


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
            fee = re.fullmatch(r"h(0|[1-9][0-9]*)\.cost=([0-9]+)", part)
            if fee:
                key = "fee" + fee[1]
                require(key not in guard, "重复手牌费用条件")
                guard[key] = int(fee[2])
                continue
            orb = re.fullmatch(r"orb=([\w-]+):(-?\d+):(-?\d+)", part)
            if orb:
                require("orb" not in guard, "只能核对一个新增球")
                guard["orb"] = (orb[1], int(orb[2]), int(orb[3]))
                continue
            m = re.fullmatch(r"(e|b|hp|stars|out|rng|r(?:0|[1-9][0-9]*)|t\d+|s\d+|(?:p|t\d+)\.\*?[\w-]+)=(\d+|-[1-9]\d*|off)", part)
            require(
                m and m[1] not in guard and (m[2].isdecimal() or "." in m[1]),
                "条件用 e,b,hp,stars,out,r0,t0,s0,h3.cost,rng 或 p.Dexterity=-1、t0.Weak=off",
            )
            guard[m[1]] = None if m[2] == "off" else int(m[2])
    return name, guard


def expand_power_suffixes(raw, guard):
    """Bind an explicit abbreviation to a single public ID on the initial frame."""
    for key in list(guard):
        if ".*" not in key:
            continue
        owner, suffix = key.split(".*")
        index = None if owner == "p" else int(owner[1:])
        require(index is None or index < len(raw["enemies"]), "状态目标不在场")
        unit = raw["player"] if index is None else raw["enemies"][index]
        names = [p["id"].removeprefix("POWER.") for p in unit.get("powers") or []]
        found = [n for n in names if re.search(r"(?:^|[_-])" + re.escape(suffix) + "$",
                                              n.removesuffix("_POWER"), re.I)]
        require(len(found) == 1, f"{key} 首帧未唯一匹配，请写全名")
        full = owner + "." + found[0]
        require(re.fullmatch(r"[\w-]+", found[0]) and full not in guard
                and len(power_matches(raw, full)) == 1, "状态条件重复或不明确")
        guard[full] = guard.pop(key)


def power_matches(raw, key):
    owner, name = key.split(".")
    if owner == "p":
        unit = raw["player"]
    else:
        index = int(owner[1:])
        require(index < len(raw["enemies"]), "状态目标不在场")
        unit = raw["enemies"][index]

    def normalized(label):
        return label.removeprefix("POWER.").removesuffix("_POWER").replace("_", "").lower()

    return [p for p in unit.get("powers") or [] if normalized(p["id"]) == normalized(name.upper())]


def power_condition(raw, key, expected):
    found = power_matches(raw, key)
    if expected is None:
        require(not found, f"{key} 仍存在")
        return None
    require(
        len(found) == 1 and found[0].get("visible_amount", found[0].get("amount")) == expected,
        f"{key} 层数不符",
    )
    return found[0]


def matches(raw, guard):
    if not guard:
        return
    values = dict(e=raw["context"]["energy"], b=raw["player"]["block"], hp=raw["player"]["hp"])
    if type(raw["context"].get("stars")) is int:
        values["stars"] = raw["context"]["stars"]
    for i, relic in enumerate(raw["player"].get("relics") or []):
        if type(relic.get("counter")) is int:
            values[f"r{i}"] = relic["counter"]
    for n, enemy in enumerate(raw["enemies"]):
        values[f"t{n}"] = enemy["hp"]
        values[f"s{n}"] = enemy["block"]
    for k, value in guard.items():
        if k in ("out", "orb", "rng"):
            # Checked against the exact transition in changed_as_planned.
            continue
        if k.startswith("fee"):
            i = int(k[3:])
            require(i < len(raw["hand"]) and raw["hand"][i].get("cost") == value,
                    f"当前 h{i} 费用不符")
        elif k in RESOURCES or k == "fool":
            require(k in raw and raw[k] == value, f"{k} 面板变化")
        elif "." in k:
            power_condition(raw, k, value)
        else:
            require(values.get(k) == value, f"{k} 不符合预期")


def restored_cost(card, deck, landed):
    """Accept a temporary discount expiring only on the newly played copy."""
    if not landed or type(card.get("cost")) is not int or type(landed.get("cost")) is not int:
        return False
    if card["cost"] >= landed["cost"] or card.get("costs_x"):
        return False
    keys = ("id", "upgraded", "enchantment", "enchantment_amount", "costs_x", "type")
    prices = {v.get("cost") for v in deck if all(v.get(k) == card.get(k) for k in keys)}
    return prices == {landed["cost"]}


def played_upgrade(card, landed, player):
    """Razor Tooth upgrades the played Attack/Skill after its effects resolve."""
    if (card.get("type") not in ("Attack", "Skill") or card.get("upgraded") is not False
            or landed.get("upgraded") is not True or not card.get("id") or not card.get("name")
            or landed.get("id") != card["id"] or landed.get("name") != card["name"] + "+"
            or not any(r.get("id") == "RELIC.RAZOR_TOOTH" for r in player.get("relics") or [])):
        return False
    old, new = card.get("stats"), landed.get("stats")
    return (isinstance(old, dict) and isinstance(new, dict) and old.keys() == new.keys()
            and all(type(old[k]) is int and type(new[k]) is int and 0 <= old[k] <= new[k] for k in old))


def pile_note(expected, actual):
    """Describe a public mismatch without loosening the equality check."""
    if not isinstance(expected, list) or not isinstance(actual, list) or len(expected) != len(actual):
        return ""
    changes = [(a, b) for a, b in zip(expected, actual) if a != b]
    if len(changes) != 1:
        return ""
    a, b = changes[0]
    if (not isinstance(a, dict) or not isinstance(b, dict) or not a.get("id")
            or a["id"] != b.get("id") or a.get("index") != b.get("index")):
        return ""
    name = str(a.get("name") or a["id"]).splitlines()[0][:20]
    if a.get("upgraded") is False and b.get("upgraded") is True:
        return f"（{name}已升级）"
    if (type(a.get("cost")) is int and type(b.get("cost")) is int
            and dict(a, cost=b["cost"]) == b):
        return f"（{name}预期{a['cost']}费，实际{b['cost']}费）"
    return ""


def unit_note(before, after):
    """Differences from the prediction, not from the pre-action snapshot."""
    changes = []
    for k, label in (("hp", "血"), ("block", "盾"), ("powers", "状态"),
                     ("relics", "遗物"), ("potions", "药水"), ("deck", "牌组")):
        a, b = before.get(k), after.get(k)
        if a == b:
            continue
        if k in ("hp", "block") and type(a) is int and type(b) is int:
            label += f"预计{a}实际{b}"
        elif k == "relics" and a and b and len(a) == len(b):
            changed = [(i,x,y) for i,(x,y) in enumerate(zip(a,b)) if x != y]
            if len(changed) == 1:
                i,x,y = changed[0]
                if (type(x.get("counter")) is int and type(y.get("counter")) is int
                        and dict(x, counter=y["counter"]) == y):
                    label = f"遗物r{i}预计{x['counter']}实际{y['counter']}"
        elif k == "powers":
            left, right = a or [], b or []
            old = [p for p in left if p not in right]
            new = [p for p in right if p not in left]
            if len(old) <= 1 and len(new) == 1:
                key = new[0].get("id")
                amount = new[0].get("visible_amount", new[0].get("amount"))
                name = key.removeprefix("POWER.").removesuffix("_POWER") if isinstance(key, str) else ""
                if (re.fullmatch(r"[\w-]{1,40}", name) and type(amount) is int
                        and sum(p.get("id") == key for p in right) == 1
                        and all(p.get("id") == key for p in old)):
                    label = f"{name}实际{amount}"
        changes.append(label)
    return "、".join(changes)


def hand_note(before, after):
    if not isinstance(before, list) or not isinstance(after, list) or len(before) != len(after):
        return ""
    changes = []
    for i, (a, b) in enumerate(zip(before, after)):
        if a == b:
            continue
        if not isinstance(a, dict) or not isinstance(b, dict) or a.get("id") != b.get("id"):
            return ""
        name = str(b.get("name") or b.get("id") or "?").splitlines()[0][:16]
        keys = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
        if keys == {"can_play"} and type(b.get("can_play")) is bool:
            why = "现可打" if b["can_play"] else "现不可打"
        elif keys and keys <= {"preview_stats", "preview_by_target"}:
            why = "目标预览变化" if "preview_by_target" in keys else "预览变化"
        elif keys == {"cost"} and type(b.get("cost")) is int:
            why = f"现{b['cost']}费"
        elif "description" in keys and keys <= {"description", "preview_stats", "preview_by_target"}:
            why = "牌文变化" if len(keys) == 1 else "牌文和预览变化"
        else:
            return ""
        changes.append(f"h{i}{name}{why}")
    if len(changes) > 2:
        return "（" + "、".join(changes[:2]) + f"等{len(changes)}张）"
    return "（" + "、".join(changes) + "）" if changes else ""


def _same(expected, actual, reasons):
    if expected == actual:
        return True
    if reasons is not None:
        for field, label in (
            ("hand", "手牌"),
            ("orbs", "球栏"),
            ("orb_capacity", "球槽"),
            ("enemies", "敌人"),
            ("player", "自身"),
            ("context", "回合或资源"),
            ("fool", "箭与旋律"),
            ("front", "front"),
            ("spear", "spear"),
            ("clocks", "clocks"),
            ("discard_pile", "弃牌堆"),
            ("exhaust_pile", "消耗堆"),
            ("draw_pile_count", "抽牌堆"),
            ("draw_pile_public", "抽牌堆"),
        ):
            if expected.get(field) != actual.get(field) and label not in reasons:
                if field == "hand":
                    label += hand_note(expected.get(field), actual.get(field))
                if field in ("discard_pile", "exhaust_pile"):
                    label += pile_note(expected.get(field), actual.get(field))
                if field == "player" and isinstance(expected.get(field), dict) and isinstance(actual.get(field), dict):
                    if note := unit_note(expected[field], actual[field]):
                        label += f"（{note}）"
                if field == "enemies":
                    before, after = expected.get(field) or [], actual.get(field) or []
                    diff = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
                    if len(before) == len(after) and len(diff) == 1:
                        i = diff[0]
                        a, b = before[i], after[i]
                        if (a.get("id"), a.get("name")) == (b.get("id"), b.get("name")):
                            if note := unit_note(a, b):
                                label += f"（t{i} {note}）"
                reasons.append(label)
    return False


def direct_debuffs(card, target, old, new, guard):
    """Account for exact printed Weak, Vulnerable or Poison on a single surviving enemy."""
    if (type(target) is not int or not 0 <= target < len(old.get("enemies", []))
            or len(old["enemies"]) != len(new.get("enemies", []))
            or card.get("target_type") != "AnyEnemy" or card.get("preview_unavailable")):
        return {}
    result = {}
    for name in ("weak", "vulnerable", "poison"):
        delta = (card.get("stats") or {}).get(name + "power")
        key = f"t{target}.{name}"
        if type(delta) is not int or delta <= 0 or any(
                k.lower().replace("_", "") in (key, key+"power") for k in guard):
            continue
        start, finish = power_matches(old, key), power_matches(new, key)
        if len(start) > 1 or len(finish) != 1:
            continue
        if any(p.get("id") != f"POWER.{name.upper()}_POWER" or type(p.get("amount")) is not int
               or p["amount"] < 0 or p.get("visible_amount", p["amount"]) != p["amount"]
               for p in start + finish):
            continue
        expected = (start[0]["amount"] if start else 0) + delta
        if finish[0]["amount"] == expected:
            result[key] = expected
    return result


HIT_FIELDS = frozenset(("damage", "calculateddamage", "ostydamage"))


def damage_preview_only(old, new, target):
    """Vulnerable may increase the targeted damage. No other forecast may change."""
    if old == new:
        return True
    if not isinstance(old, list) or not isinstance(new, list) or len(old) != len(new):
        return False
    for a, b in zip(old, new):
        if a == b:
            continue
        if a.get("enemy_index") != target:
            return False
        fields = HIT_FIELDS.intersection(a.get("stats") or {})
        if len(fields) != 1:
            return False
        field = next(iter(fields))
        x, y = a["stats"][field], (b.get("stats") or {}).get(field)
        if type(x) is not int or type(y) is not int or y < x or dict(a, stats={**a["stats"], field: y}) != b:
            return False
    return True


def whole_preview(value):
    # Decimal previews can arrive as 6.0. Never guess which way 6.25 will round.
    return (type(value) is int or
            type(value) is float and value.is_integer() and abs(value) < 2**53)


def preview_damage(card, stats):
    if "damage" in stats:
        return stats["damage"]
    if (card.get("type") == "Attack" and not card.get("preview_unavailable")
            and stats is not card.get("stats")):
        # Live per-hit fields only. Do not add modifiers or assume mixed hits.
        if "ostydamage" in stats and "calculateddamage" not in stats:
            return stats["ostydamage"]
        return stats.get("calculateddamage", 0)
    return 0


def refresh_numeric_preview(card, actual):
    """Only unplanned cards. Never accept new targets, unknown stats or hit counts."""
    def accept(old, new):
        if not isinstance(old, dict) or not isinstance(new, dict) or old.keys() != new.keys():
            return
        for key in ("damage", "block", "calculateddamage", "calculatedblock"):
            if key in old and all(whole_preview(v) and v >= 0 for v in (old[key], new[key])):
                old[key] = new[key]
    accept(card.get("preview_stats"), actual.get("preview_stats"))
    for a,b in zip(card.get("preview_by_target") or [], actual.get("preview_by_target") or []):
        if isinstance(a,dict) and isinstance(b,dict) and type(a.get("enemy_index")) is int:
            accept(a.get("stats"), b.get("stats"))


def remaining_slots(size, rest):
    slots = list(range(size))
    protected = set()
    for action, _ in rest:
        if action is not None:
            protected.add(slots.pop(action["card_index"]))
    return protected


def bonus_hit(enemies, observed, damage):
    """One explicit extra hit after the deterministic hits. Final full comparison still required."""
    if type(damage) is not int or damage <= 0 or len(enemies) != len(observed):
        return False
    changed = [(a,b) for a,b in zip(enemies,observed) if (a["hp"],a["block"]) != (b["hp"],b["block"])]
    if len(changed) != 1:
        return False
    e, new = changed[0]
    hp = e["hp"] - max(0, damage - e["block"])
    shield = max(0, e["block"] - damage)
    if hp <= 0 or hp != new["hp"] or shield != new["block"]:
        return False
    e.update(hp=hp, block=shield)
    return True


def changed_as_planned(before, after, args, guard=None, basic=False, reasons=None, *, protected=None):
    """Match a public deterministic transition, including all untouched state."""
    if not advanced(before, after) or after["frame"]["screen"] != "COMBAT":
        if reasons is not None:
            reasons.append("界面转至 " + str(after["frame"].get("screen","?")))
        return False
    r = copy.deepcopy(before["frame"]["raw"])
    actual = after["frame"]["raw"]
    guard = guard or {}
    if not basic:
        if "fool" in guard:
            if not isinstance(actual.get("fool"), dict) or actual["fool"] != guard["fool"]:
                if reasons is not None:
                    reasons.append("箭或旋律不符")
                return False
            r["fool"] = guard["fool"]
        for key in RESOURCES.keys() & guard.keys():
            if key not in r or type(r[key]) is not RESOURCES[key]:
                return False
            r[key] = guard[key]
    card = r["hand"].pop(args["card_index"])
    if not basic and "orb" in guard:
        old, new, capacity = r.get("orbs"), actual.get("orbs"), r.get("orb_capacity")
        if (not isinstance(old, list) or not isinstance(new, list) or type(capacity) is not int
                or len(old) >= capacity or len(new) != len(old)+1 or new[:-1] != old):
            return False
        orb = new[-1]
        name, passive, evoke = guard["orb"]
        if (not isinstance(orb, dict) or not orb.get("orb_id")
                or name not in (orb.get("name"), orb["orb_id"])
                or orb.get("slot_index") != len(old) or orb.get("is_front") is not (not old)
                or orb.get("passive_value") != passive or orb.get("evoke_value") != evoke):
            return False
        old.append(orb)
    stars = card.get("star_cost") or 0
    if not basic and stars:
        bank = r["context"].get("stars")
        if type(stars) is not int or type(bank) is not int or not 0 < stars <= bank:
            return False
        r["context"]["stars"] -= stars
    if not basic and "stars" in guard:
        if type(r["context"].get("stars")) is not int or type(actual["context"].get("stars")) is not int:
            return False
        r["context"]["stars"] = guard["stars"]
    target = args.get("target_index")
    auto = {} if basic else direct_debuffs(card, target, r, actual, guard)
    if auto:
        guard = {**guard, **auto}
    r["context"]["energy"] = guard.get("e", r["context"]["energy"] - card["cost"])
    if "hp" in guard:
        r["player"]["hp"] = guard["hp"]
    # Explicit public power guards can account for e.g. Bash changing the next preview.
    buffs = [key for key in guard if "." in key]
    added = {}
    for key in buffs:
        try:
            power = power_condition(actual, key, guard[key])
        except ValueError as exc:
            if reasons is not None:
                reasons.append(str(exc))
            return False
        owner = key.split(".")[0]
        if owner != "p" and int(owner[1:]) >= len(r["enemies"]):
            return False
        unit = r["player"] if owner == "p" else r["enemies"][int(owner[1:])]
        powers = unit.setdefault("powers", [])
        if power is None:
            old = power_matches(r, key)
            if len(old) != 1:
                return False
            powers.remove(old[0])
            continue
        idx = next((i for i, p in enumerate(powers) if p["id"] == power["id"]), len(powers))
        if idx == len(powers):
            added.setdefault(owner, set()).add(power["id"])
        powers[idx : idx + 1] = [power]
    # Guards are simultaneous. Match only the newly appended, explicitly
    # checked icons in display order. Never reorder pre-existing statuses.
    for owner, ids in added.items():
        if len(ids) < 2:
            continue
        expected = r["player"] if owner == "p" else r["enemies"][int(owner[1:])]
        observed = actual["player"] if owner == "p" else actual["enemies"][int(owner[1:])]
        suffix = observed["powers"][-len(ids):]
        powers = expected["powers"]
        if ({p["id"] for p in suffix} == ids
                and {p["id"] for p in powers[-len(ids):]} == ids):
            powers[-len(ids):] = suffix
    stats = card.get("stats") or {}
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
    for i, e in enumerate(r["enemies"]):
        # Non-targeted skills and collateral effects can change other enemies.
        # Infer direct AOE only from an explicit all-enemies attack preview.
        hit = preview_damage(card, stats) if i == target else 0
        if (
            not basic
            and target is None
            and card.get("target_type") == "AllEnemies"
            and card.get("type") == "Attack"
            and not card.get("preview_unavailable")
        ):
            preview = next(
                (v.get("stats") for v in card.get("preview_by_target") or [] if v.get("enemy_index") == i),
                None,
            )
            hit = preview_damage(card, preview or card.get("preview_stats") or {})
        if not whole_preview(hit) or hit < 0:
            return False
        hit = int(hit)
        hits = (card.get("stats") or {}).get("hitcount", 1)
        if not whole_preview(hits) or hits < 1:
            return False
        hit *= int(hits)
        hp, shield = e["hp"], e["block"]
        e["hp"] = guard.get(f"t{i}", hp - max(0, hit - shield))
        e["block"] = guard.get(f"s{i}", max(0, shield - hit))
        if e["hp"] <= 0 or e["hp"] > hp:
            if reasons is not None:
                reasons.append(f"t{i}预计致死或血量异常，重看目标")
            return False
    if not basic and "rng" in guard and not bonus_hit(r["enemies"], actual.get("enemies") or [], guard["rng"]):
        if reasons is not None:
            reasons.append("额外单次伤害不符或致死")
        return False
    block = stats.get("block", 0)
    if (not basic and "b" in guard and type(guard["b"]) is int and guard["b"] >= 0
            and type(block) is float and 0 <= block < 2**53):
        # A fractional preview does not specify rounding. Only an explicit
        # final block total can replace it, still checked against the real frame.
        r["player"]["block"] = guard["b"]
    elif not whole_preview(block):
        if reasons is not None and type(block) is float and 0 <= block < 2**53:
            reasons.append(f"盾预览{block:g}，可用 b 检查总盾")
        return False
    else:
        r["player"]["block"] = guard.get("b", r["player"]["block"] + int(block))
    for i, c in enumerate(r["hand"]):
        c["index"] = i
        if not basic and f"fee{i}" in guard:
            c["cost"] = guard[f"fee{i}"]
        if not basic and protected is not None and i not in protected and i < len(actual.get("hand") or []):
            refresh_numeric_preview(c, actual["hand"][i])
        # Losing affordability also disables unplayed expensive cards.
        if (
            c.get("can_play")
            and isinstance(c.get("cost"), int)
            and c["cost"] > r["context"]["energy"]
            and not c.get("costs_x")
        ):
            c["can_play"] = False
        if (not basic and stars and c.get("can_play") and type(c.get("star_cost")) is int
                and not c.get("star_costs_x") and c["star_cost"] > r["context"]["stars"]):
            c["can_play"] = False
    if not basic:
        # A counter tick is benign only if the rest of the frame also matches.
        for i, (old, new) in enumerate(zip(r["player"].get("relics") or [], actual["player"].get("relics") or [])):
            count = old.get("counter")
            if f"r{i}" in guard:
                if type(count) is not int or type(new.get("counter")) is not int:
                    return False
                old["counter"] = guard[f"r{i}"]
            elif type(count) is int and count >= 0 and new.get("counter") == count + 1:
                old["counter"] += 1
        if buffs:
            for c, new in zip(r["hand"], actual.get("hand") or []):
                if auto and len(buffs) == len(auto):
                    if (f"t{target}.vulnerable" in auto and "preview_by_target" in c
                            and damage_preview_only(c["preview_by_target"], new.get("preview_by_target"), target)):
                        c["preview_by_target"] = new["preview_by_target"]
                    continue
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
            return "out" not in guard and _same(r, actual, reasons)
    for key in ("preview_stats", "preview_by_target"):
        card.pop(key, None)
    pile = "discard_pile"
    if not basic and len(actual.get("exhaust_pile") or []) == len(r.get("exhaust_pile") or []) + 1:
        pile = "exhaust_pile"
    if not basic:
        dest = actual.get(pile) or []
        if len(dest) != len(r[pile]) + 1:
            if reasons is not None:
                reasons.append("能力牌需标明状态" if card.get("type") == "Power" else "离手去向或牌堆张数变化")
            return False
        if "out" in guard:
            card["cost"] = guard["out"]
        elif restored_cost(card, r["player"].get("deck") or [], dest[-1]):
            card["cost"] = dest[-1]["cost"]
        if played_upgrade(card, dest[-1], r["player"]):
            card.update(upgraded=True, name=dest[-1]["name"], stats=dest[-1]["stats"])
    card.update(index=len(r[pile]), can_play=False)
    r[pile].append(card)
    return _same(r, actual, reasons)


def validate_guard(raw, public, guard, j):
    require(j or all(v is not None for v in guard.values()), "off 只能检查上一步移除的状态")
    require(all(k in raw for k in RESOURCES.keys() & guard.keys()), "当前没有此面板")
    if "stars" in guard:
        require(type(raw["context"].get("stars")) is int, "当前没有星星计数")
    for key in guard:
        if re.fullmatch(r"r\d+", key):
            relics = public["player"].get("relics") or []
            i = int(key[1:])
            require(i < len(relics) and type(relics[i].get("counter")) is int,
                    f"{key} 没有可见计数")
        if re.fullmatch(r"t\d+", key):
            require(guard[key] > 0, "击杀后请重新观察")
        match = re.match(r"[ts](\d+)", key)
        require(not match or int(match[1]) < len(raw["enemies"]), "条件目标不在场")


def combat_plan(obs, stamp, tokens):
    raw = obs["frame"]["raw"]
    public = step.public_view(obs)["frame"]["raw"]
    require(visible(public), "意图不明，单步操作")
    result, used = [], []
    for j, (name, guard) in enumerate(tokens):
        expand_power_suffixes(public, guard)
        # Translate initial hand slots to positions *before* this move.
        for key in list(guard):
            if not key.startswith("fee"):
                continue
            slot = int(key[3:])
            require(j and slot < len(public["hand"]) and slot not in used, "费用条件只能检查尚在手中的首屏牌")
            c = public["hand"][slot]
            require(c.get("id") and c.get("index",slot) == slot and type(c.get("cost")) is int
                    and c["cost"] >= 0 and not c.get("costs_x"), "费用不明或 X 费")
        # Remap simultaneously, even when two slots overlap after removal.
        fees = {f"fee{i-sum(k < i for k in used)}": guard.pop(f"fee{i}")
                for i in range(len(public["hand"])) if f"fee{i}" in guard}
        guard.update(fees)
        if "rng" in guard:
            require(j and guard["rng"] > 0 and name not in ("end","end!")
                    and public["enemies"] and not any(re.fullmatch(r"[ts]\d+",k) for k in guard),
                    "rng 只检查前一步一次非致死额外伤害，不与敌血盾条件或结束合用")
        require(j or "out" not in guard, "out 只能检查上一步离手的牌")
        if "orb" in guard:
            require(j and isinstance(raw.get("orbs"), list) and type(raw.get("orb_capacity")) is int
                    and len(raw["orbs"]) < raw["orb_capacity"], "orb 只用于上一步向空槽新增一个球")
        validate_guard(raw, public, guard, j)
        if name in ("end", "end!"):
            require(j == len(tokens) - 1, "end 或 end! 只能放在最后")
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
                and not any(card.get(k) for k in ("costs_x", "star_costs_x", "shoot"))
                and (not card.get("star_cost") or (
                    type(card["star_cost"]) is int and type(raw["context"].get("stars")) is int
                    and 0 < card["star_cost"] <= raw["context"]["stars"])),
                "可变费用、星数不明或射击牌只放末步",
            )
        result.append((dict(args, card_index=idx - sum(u < idx for u in used)), guard))
        used.append(idx)
    return result


def forgo_known(first, view, plays):
    """The player explicitly declined the original options. Never decline a new one."""
    raw = view["frame"]["raw"]
    slots = list(range(len(first["frame"]["raw"]["hand"])))
    for move, _ in plays:
        slots.pop(move["card_index"])
    known = [o["command"] for o in first["frame"]["options"]]
    for opt in view["frame"]["options"]:
        cmd = opt["command"]
        if cmd["action"] == "play_card":
            k = cmd["args"]["card_index"]
            require(type(k) is int and 0 <= k < len(slots), "手牌槽变化")
            cmd = dict(cmd, args=dict(cmd["args"], card_index=slots[k]))
        else:
            require(cmd["action"] in ("end_turn", "use_potion", "discard_potion"), "出现其他行动")
        require(cmd in known, "新增手牌、目标或药水行动")
    prior = set(step.hand_effects(first, dense=True))
    for warning in step.hand_effects(view, dense=True):
        require(warning in prior or warning.startswith("E0仍能出 h"), "新手牌或回合末提示")
    require(not any(c.get("id") in step.END_DAMAGE or c.get("affliction") for c in raw["hand"]),
            "回合末效果需复核")


def combat_token(view, args, guard, *, forgo=None, known_loss=0, inactive_panels=None):
    f = view["frame"]
    r = f["raw"]
    require(f["screen"] == "COMBAT" and visible(r), "画面变化或意图不明")
    matches(r, guard)
    if args is not None:
        return one(f, "play_card", **args)
    if r.get("combat_panels") or inactive_panels:
        require(inactive_panels and r.get("combat_panels") == inactive_panels
                and (buttons := step.panel_index(f)) and not any(opts for _,opts in buttons.values()),
                "存在额外面板或行动，请复核后单发 end")
    require(not (r.get("commands") or r.get("commands_unavailable")), "存在额外面板或行动")
    if forgo is not None:
        first, plays = forgo
        forgo_known(first, view, plays)
    else:
        require(
            r["context"]["energy"] == 0
            and all(o["command"]["action"] in ("end_turn", "use_potion", "discard_potion") for o in f["options"]),
            "有费用或其他动作，请复核后单发 end。下次已决定放弃原有余牌和费用可在出牌链末用 e!",
        )
        # flow has checked the exact visible Burn/Infection sum. Other alerts
        # still block the action, including countdowns and afflictions.
        require(not any(step.hand_effects(view, checked_damage=bool(known_loss))),
                "存在特殊状态或手牌提示，请单独决定结束")
    damage = 0
    for e in r["enemies"]:
        for a in e["intents"]:
            if "attack" in a["type"].lower() or a.get("damage") is not None:
                require(isinstance(a.get("damage"), int) and a["damage"] >= 0, "攻击伤害不明")
                damage += a["damage"]
    require(r["player"]["hp"] > known_loss and r["player"]["hp"] + r["player"]["block"] > damage + known_loss,
            "可能致死，请重新核对")
    return "end"


def potion_menu(obs, stamp, menu):
    """pN always binds a use action at menu N, never inventory slot N."""
    f = obs["frame"]
    require(f["screen"] == "COMBAT" and normal(obs) and not obs["control"].get("busy")
            and not obs["control"].get("counter_flashing") and not (obs.get("operation_timing") or {}).get("in_flight"),
            "仅在稳定战斗画面用 p菜单号")
    option = step.resolve(obs, stamp, menu)
    cmd = option["command"]
    args = cmd.get("args") or {}
    require(cmd["action"] == "use_potion" and set(args) in ({"potion_index"}, {"potion_index","target_index"})
            and type(args["potion_index"]) is int and args["potion_index"] >= 0, "p 后写当前使用药水的菜单号")
    r = f["raw"]
    pots = [p for p in r["player"].get("potions") or [] if p.get("index") == args["potion_index"]]
    require(len(pots) == 1 and type(pots[0].get("index")) is int and pots[0].get("id")
            and pots[0].get("can_use") is True, "药水身份或可用性不明")
    if "target_index" in args:
        require(type(args["target_index"]) is int and 0 <= args["target_index"] < len(r.get("enemies") or []),
                "特殊药水目标请用单独菜单号")
    return option


def pool_pick(r):
    """Only the selector's own confirmed deck/discard provenance permits picked."""
    src = r.get("selection_context") or {}
    return (src.get("in_combat") is True and src.get("provenance") == "gui_selector"
            and src.get("purpose") == "combat_choice" and src.get("source_zone") in ("deck", "discard")
            and not r.get("selected_count") and not r.get("selected_indices")
            and r.get("can_skip") == src.get("can_skip") and type(r.get("can_skip")) is bool
            and all(type(s.get(k)) is int and s[k] == 1 for s in (r,src) for k in ("min_select","max_select")))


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


def navigation(frame, token, count=1):
    screen, r = frame["screen"], frame["raw"]
    if token == "leave":
        require(screen == "SHOP" and r.get("decision") == "shop"
                and not r.get("rewards") and not r.get("blocked_potion"), "仅用于商店离店")
        return one(frame, "leave_room")
    if token in REWARDS:
        require(screen == "REWARD", "不在奖励页")
        rewards = [x for x in r.get("rewards") or [] if x["reward_type"] == REWARDS[token]]
        require(count >= 1 and len(rewards) == count and all(x.get("claimable") for x in rewards),
                "奖励缺失、重复或不可领")
        return one(frame, "ui_claim_reward", reward_index=rewards[0]["index"])
    if token == "next":
        if screen == "REWARD":
            require(not r.get("rewards") and not r.get("blocked_potion"), "仍有奖励，不能连发放弃")
            return one(frame, "ui_proceed_rewards")
        if (screen == "SHOP" and r.get("decision") == "navigation"
                and not r.get("rewards") and not r.get("blocked_potion")
                and [o["command"]["action"] for o in frame["options"]] == ["ui_proceed", "ui_open_shop"]):
            return one(frame, "ui_proceed")
        require(screen in ("CHEST", "REST", "SHOP", "EVENT") and len(frame["options"]) == 1, "需要重新选择")
        if screen == "EVENT" and frame["options"][0]["command"]["action"] == "choose_option":
            # After a card reward this may be the event's own Proceed button.
            choices = r.get("options") or []
            require(r.get("decision") == "event_choice" and len(choices) == 1
                    and not r.get("rewards") and not r.get("blocked_potion"), "核对事件选项")
            item = choices[0]
            require(type(item.get("index")) is int and item["index"] >= 0
                    and item.get("is_enabled", True) is True
                    and {k: v for k, v in item.items() if k not in ("index", "title", "is_enabled")}
                    == dict(text_key="PROCEED", description="", is_proceed=True, is_locked=False,
                            will_kill_player=False, has_relic_preview=False),
                    "请单独确认事件选项")
            return one(frame, "choose_option", option_index=item["index"])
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


def no_choice(obs):
    """Automatic subset of next/map. Never auto-close a shop or confirm an unfinished event."""
    f, c = obs["frame"], obs["control"]
    r, opts = f.get("raw") or {}, f.get("options") or []
    ctx = r.get("context") or {}
    if (not normal(obs) or f.get("reason") != "decision_available" or not c.get("session")
            or c.get("busy") is not False or c.get("armed") is not False or c.get("counter_flashing")
            or (obs.get("operation_timing") or {}).get("in_flight")
            or type(ctx.get("act")) is not int or type(ctx.get("floor")) is not int
            or len(opts) != 1 or opts[0].get("id") != "choice-0" or not r.get("player")
            or any(r.get(k) for k in ("rewards", "blocked_potion", "targets", "treasure_relics",
                                      "bundles", "alternatives", "cards", "panels", "team"))):
        return None
    screen, cmd = f["screen"], opts[0]["command"]
    args = cmd.get("args")
    token = "next"
    if screen == "MAP" and r.get("decision") == "map_select" and cmd["action"] == "select_map_node":
        nodes = r.get("choices") or []
        if len(nodes) != 1 or r.get("options"):
            return None
        n = nodes[0]
        if (not isinstance(args, dict) or not all(type(n.get(k)) is type(args.get(k)) is int
                and args[k] == n[k] >= 0 for k in ("row", "col"))
                or ctx["floor"] == 0 and (n["row"] != 0 or n.get("type") != "Ancient")):
            return None
        token = f'map:{n["row"]}:{n["col"]}' + ("*" if n.get("marked") else "")
        label = f'{token} {n.get("type","")}'
    elif (screen == "EVENT" and r.get("event_finished") is True and cmd["action"] == "choose_option"
          and args == {"option_index": 0} and type(args["option_index"]) is int and not r.get("choices")):
        label = "事件结束"
    elif (r.get("decision") == "navigation" and args == {} and not r.get("options") and not r.get("choices")
          and (screen, cmd["action"]) in {("REWARD", "ui_proceed_rewards"),
                                          ("REST", "ui_proceed"), ("CHEST", "ui_proceed")}):
        label = {"REWARD": "空奖励页", "REST": "离开火堆", "CHEST": "离开宝箱"}[screen]
    else:
        return None
    try:
        if navigation(f, token) == "0":
            return token, f'A{ctx["act"]}F{ctx["floor"]} {label}'
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def pass_card(first, frame):
    """Only for the single ordinary card reward left after an explicit skip."""
    a, b = first["raw"], frame["raw"]
    require(frame["screen"] == "REWARD" and b.get("decision") == "navigation"
            and b.get("navigation_reward_type") == "Card" and not b.get("blocked_potion")
            and len(b.get("rewards") or []) == 1 and len(frame["options"]) == 2,
            "只能放弃仅剩的一份普通卡奖")
    navigation(frame, "card")
    previous = {k:v for k,v in a.items() if k not in ("cards", "can_skip", "alternatives", "decision")}
    current = {k:v for k,v in b.items() if k not in ("rewards", "navigation_reward_type", "decision")}
    require(previous == current and current.get("player") and current.get("context"), "跳过后状态变化")
    return one(frame, "ui_proceed_rewards")


def navigation_plan(obs, stamp, names):
    # Accept a visible, verified Proceed as an alias, never a generic event number.
    f = obs["frame"]
    if "pass-card" in names:
        require(len(names) in (2,3) and names[1] == "pass-card"
                and (len(names) == 2 or MAP.fullmatch(names[2]))
                and f["screen"] == "CARD_SELECTION" and f["raw"].get("decision") == "card_reward"
                and f["raw"].get("can_skip") is True and names[0] == one(f, "skip_card_reward"),
                "pass-card 只能接在当前卡奖的跳过编号后，可接地图")
        return names
    gold = names.count("gold")
    if gold > 1:
        require(f["screen"] == "REWARD" and names[:gold] == ["gold"] * gold
                and len(reward_id(f, "gold")) == gold, "多份金币须在开头逐份写齐 gold")
    if names[0] == "leave":
        require(names[1] == "next" and (len(names)==2 or MAP.fullmatch(names[2])),
                "离店用 chain leave next，可接 map:行:列")
        navigation(f, "leave")
    if names[0].isdecimal():
        cmd = step.resolve(obs, stamp, names[0])["command"]
        if f["screen"]=="SHOP" and cmd["action"]=="leave_room":
            raise ValueError("离店和继续是两步，用 chain leave next，可接 map:行:列")
        if f["screen"] in ("EVENT","SHOP","REST","CHEST") and MAP.fullmatch(names[1]):
            require(str(navigation(f,"next")) == names[0], "请单独确认该选项")
            names = ["next", *names[1:]]
        else:
            require(
                f["screen"] == "CARD_SELECTION"
                and f["raw"].get("decision") == "card_reward"
                and cmd["action"] in ("select_card_reward", "skip_card_reward"),
                "数字开头仅限当前卡奖，或唯一的继续按钮接地图",
            )
    for i, token in enumerate(names):
        if not i and (token.isdecimal() or token=="leave"):
            continue
        require(
            token in REWARDS or token in CHEST or token == "next" or MAP.fullmatch(token),
            f"未知导航动作 {token}",
        )
        if token in REWARDS and token != "gold":
            require(token not in names[:i], "同类奖励逐个决定")
        if token == "card":
            require(i == len(names) - 1, "打开卡奖后重新决定")
        if MAP.fullmatch(token):
            require(i == len(names) - 1 or names[i + 1] == "open", "选路后只可接开箱")
    return names


def pending_map(before, after, option, following):
    """Only proceed_rewards_only always returns pending, even after a clean transition."""
    if not MAP.fullmatch(following) or option["command"]["action"] != "ui_proceed_rewards":
        return False
    a, b = before["frame"], after["frame"]
    if a["screen"] != "REWARD" or b["screen"] != "MAP" or not advanced(before, after):
        return False
    x, y = a["raw"], b["raw"]
    if x.get("decision") != "navigation" or y.get("decision") != "map_select":
        return False
    if any(r.get("rewards") or r.get("blocked_potion") for r in (x, y)):
        return False
    if any(o["command"]["action"] != "select_map_node" for o in b["options"]):
        return False
    context = x.get("context") or {}
    if not x.get("player") or context.get("act") is None or context.get("floor") is None:
        return False
    # Preserve even boss transitions within a single act. Allow only the UI to change.
    def shared(raw):
        ui = ("decision", "choices", "map", "rewards", "blocked_potion")
        return {k: v for k, v in raw.items() if k not in ui}

    if shared(x) != shared(y):
        return False
    try:
        navigation(b, following)
    except (ValueError, KeyError, TypeError, IndexError):
        return False
    return True


def select_plan(raw, names):
    require(raw.get("decision") == "card_select" and raw.get("selection_context"), "非多选画面")
    slots = []
    for name in names:
        m = PICK.fullmatch(name)
        if not m:
            require(name == "confirm" and len(slots) == len(names) - 1,
                    "选牌链只用 c编号，可在末尾加 confirm。单选用 card:编号:牌名")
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


def planned_picker(first, chosen):
    """Expected public state of an optional picker after an explicit selection."""
    src = first.get("selection_context") or {}
    enchant = (src.get("purpose") == "enchant" and src.get("source_zone") == "deck"
               and src.get("in_combat") is False and first.get("selected_indices") == [])
    count = first.get("selected_count")
    if (type(count) is not int or count < 0 or (count and src.get("source_zone") != "hand")
            or not chosen or first.get("can_skip") is not (count == 0) or not first.get("can_confirm")
            or first.get("min_select") != 0
            or first.get("selected_indices")
            or not (enchant or (src.get("in_combat") is True and (
                src.get("purpose") == "combat_choice"
                or (src.get("purpose") == "discard" and src.get("source_zone") in ("hand", "deck")))))
            or src.get("provenance") != "gui_selector"
            or src.get("source_zone") not in ("hand", "deck", "rows", "discard")
            or src.get("can_skip") is not (count == 0) or src.get("min_select") != 0
            or src.get("max_select") != first.get("max_select")):
        return None
    result = dict(first, can_skip=False, selected_count=count + len(chosen),
                  selection_context=dict(src, can_skip=False))
    if src["source_zone"] in ("deck", "rows", "discard"):
        result["selected_indices"] = sorted(chosen)
    else:
        left = [c for i,c in enumerate(first["cards"]) if i not in chosen]
        result["cards"] = [dict(c, index=i) for i,c in enumerate(left)]
    return result


def planned_sequence(first, plan):
    # Filling an optional picker can submit the selection itself. Never add a click.
    return plan[-1] is None or (
        first.get("can_skip") and first.get("min_select") == 0
        and (first.get("max_select") == len(plan) or (
            (first.get("selection_context") or {}).get("source_zone") == "hand"
            and len(first.get("cards") or []) == len(plan)))
        and (first.get("selection_context") or {}).get("source_zone") in ("hand", "deck", "rows", "discard"))


def select_token(frame, first, chosen, slot, planned=False):
    r = frame["raw"]
    if (planned and chosen and first.get("can_skip")
            and (not r.get("can_skip") or r.get("selection_context") != first.get("selection_context"))):
        require(r == planned_picker(first, chosen), "待确认的选牌状态不符")
        first = dict(first, selection_context=r["selection_context"])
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
        left = [dict(c, index=i) for i, c in enumerate(c for j, c in enumerate(original) if j not in chosen)]
        require(left == cards, "候选重排或身份变化")
        index = None if slot is None else slot - sum(i < slot for i in chosen)
    if slot is None:
        require(r.get("can_confirm"), "不能确认")
        return one(frame, "confirm_selection")
    return f"card:{index}:{original[slot]['id']}"


def pending_pick(before, after, option, first, plan, submitted):
    """Require the same picker, the exact planned changes and a unique next command."""
    if (not advanced(before, after) or after["frame"]["screen"] != "CARD_SELECTION"
            or option["command"]["action"] != "select_cards"):
        return False
    a, b = before["frame"]["raw"], after["frame"]["raw"]
    if planned_sequence(first, plan):
        # Only allow the exact skip transition and the planned changes from the first frame.
        if b != planned_picker(first, plan[:submitted]):
            return False
        try:
            token = select_token(after["frame"], first, plan[:submitted], plan[submitted], True)
            step.resolve(after, step.key(after), token)
        except (ValueError, KeyError, TypeError, IndexError):
            return False
        return True
    source = a.get("selection_context") or {}
    count = first.get("selected_count", 0)
    limit = a.get("max_select")
    if (type(count) is not int or count < 0 or type(limit) is not int
            or limit != count + len(plan) or a.get("min_select") != limit or a.get("can_skip")
            or a.get("selected_count", 0) != count + submitted - 1
            or source.get("source_zone") != "hand"
            or source.get("purpose") not in ("combat_choice", "discard")):
        return False
    # Longer sequences and discards need matching limits from the native combat selector.
    if (limit != 2 or source["purpose"] == "discard") and (
            source.get("provenance") != "gui_selector" or source.get("in_combat") is not True
            or source.get("can_skip") is not False
            or source.get("min_select") != limit or source.get("max_select") != limit):
        return False
    index = (option["command"].get("args") or {}).get("indices")
    if not isinstance(index, str) or not index.isdecimal() or int(index) >= len(a["cards"]):
        return False
    if a.get("selected_indices") or b.get("selected_indices") or a.get("can_confirm") or b.get("can_confirm"):
        return False
    left = [c for j, c in enumerate(a["cards"]) if j != int(index)]
    expected = dict(a, selected_count=a.get("selected_count", 0)+1,
                    cards=[dict(c, index=i) for i,c in enumerate(left)])
    if expected != b or not 0 < expected["selected_count"] < a["max_select"]:
        return False
    try:
        token = select_token(after["frame"], first, plan[:submitted], plan[submitted])
        step.resolve(after, step.key(after), token)
    except (ValueError, KeyError, TypeError, IndexError):
        return False
    return True


def unchanged_group_health(raw, after, args):
    """After strict state matching, allow group debuffs with stable target identities."""
    card = raw["hand"][args["card_index"]]
    if card.get("type") != "Skill" or card.get("preview_unavailable"):
        return False
    previews = [card.get("stats"), card.get("preview_stats")]
    previews.extend(v.get("stats") for v in card.get("preview_by_target") or [])
    if any(HIT_FIELDS.intersection(stats or {}) for stats in previews):
        return False
    before, now = raw["enemies"], after["enemies"]
    ids = [e.get("instance_id") for e in before]
    return (len(before) == len(now) == len(set(ids)) and None not in ids
            and all(a["hp"] > 0 and all(a.get(k) == b.get(k)
                    for k in ("instance_id", "id", "index", "hp", "block"))
                    for a, b in zip(before, now)))


def run(api, obs, stamp, command, hide=False):
    """Validate the entire syntax first, then resolve one action per fresh observation."""
    require(normal(obs) and stamp == step.key(obs), "首帧不可用或已变化")
    first = obs["frame"]
    combat = first["screen"] == "COMBAT"
    require(combat or not command.startswith("batch "), "batch 仅用于战斗，其他操作用 chain")
    initial = step.public_view(obs, hide) if combat else None
    if combat:
        require(not hide and visible(initial["frame"]["raw"]), "隐藏意图或意图不明，单步操作")
    tokens = tokens_for(command, initial["frame"]["raw"] if combat else None)
    require(2 <= len(tokens) <= 12, "chain 需要 2~12 个明确动作")
    names = [name for name, _ in tokens]
    selection = first["screen"] == "CARD_SELECTION" and PICK.fullmatch(names[0])
    if combat:
        plan = combat_plan(obs, stamp, tokens)
    else:
        require(not any(g for _, g in tokens), "仅战斗支持结算条件")
        plan = select_plan(first["raw"], names) if selection else navigation_plan(obs, stamp, names)
    submitted = 0
    for i, item in enumerate(plan):
        try:
            view = step.public_view(obs, hide)
            if combat:
                args, guard = item
                forgo = (initial, plan[:i]) if names[i] == "end!" else None
                token = combat_token(view, args, guard, forgo=forgo)
            elif selection:
                token = select_token(view["frame"], first["raw"], plan[:i], item,
                                     planned_sequence(first["raw"], plan))
            elif item == "pass-card":
                token = pass_card(first, view["frame"])
            else:
                if item in REWARDS and first["screen"] == "REWARD":
                    claimed = names[:i].count(item)
                    require(reward_id(first, item)[claimed:] == reward_id(view["frame"], item), "奖励内容变化")
                count = names[i:].count(item) if item == "gold" else 1
                token = item if item.isdecimal() else navigation(view["frame"], item, count)
            option = step.resolve(obs, stamp, token)
            # Only a boundary check made *before* handing the option to the bridge
            # can claim that a specific step was not submitted.
            boundary = getattr(api, "before_chain_step", None)
            if boundary is not None:
                boundary(obs, option)
        except (ValueError, IndexError, KeyError, TypeError) as exc:
            if not submitted:
                raise
            return obs, f"已提交{submitted}/{len(plan)} 停在 {names[i]} · {exc}"
        try:
            status = api.apply(obs, option)
            submitted += 1
            obs = api.get(ready=True)
            if (
                status == "pending"
                and submitted < len(plan)
                and ((item == "next" and pending_map(view, obs, option, names[submitted]))
                     or (selection and pending_pick(view, obs, option, first["raw"], plan, submitted)))
            ):
                # Ready already requires a stable frame. Confirm once without waiting
                # through another transition. Never retry the click or rewrite its log.
                stable_stamp = step.key(obs)
                obs = api.get(ready=False)
                if normal(obs) and step.key(obs) == stable_stamp:
                    status = "completed"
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
            reasons = []
            # A deliberate early end must still see the original alternatives.
            guard_slots = None if names[-1] in ("end", "end!") else remaining_slots(
                len(view["frame"]["raw"]["hand"]) - 1, plan[submitted:])
            if not changed_as_planned(view, after, args, tokens[i + 1][1], reasons=reasons,
                                      protected=guard_slots):
                suffix = " · " + "、".join(reasons[:3]) if reasons else ""
                return obs, receipt + " 战斗结算变化" + suffix
            raw = view["frame"]["raw"]
            if (
                len(raw["enemies"]) > 1
                and raw["hand"][args["card_index"]].get("target_type") == "AllEnemies"
                and any(a and "target_index" in a for a, _ in plan[submitted:])
                and not all(f"t{j}" in tokens[submitted][1] for j in range(len(raw["enemies"])))
                and not unchanged_group_health(raw, after["frame"]["raw"], args)
            ):
                return obs, receipt + " 群攻后请复核后续单体目标"
        else:
            old = view["frame"]["raw"].get("context") or {}
            new = after["frame"]["raw"].get("context") or {}
            if old.get("act") != new.get("act") or (
                not MAP.fullmatch(names[i]) and old.get("floor") != new.get("floor")
            ):
                return obs, receipt + " 幕或楼层变化"
        stamp = step.key(obs)
