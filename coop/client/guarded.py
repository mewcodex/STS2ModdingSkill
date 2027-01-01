"""Explicit original-slot plans, advanced only after a native single-step receipt."""
import re

from team import boundary, ident, team_marks


def parse_plan(tokens):
    if not tokens:
        raise ValueError("f 2:0 1?b=8 e")
    steps, used = [], set()
    for i, token in enumerate(tokens):
        play, sep, test = token.partition("?")
        if play == "e" and i == len(tokens) - 1:
            slot, target = None, None
        else:
            m = re.fullmatch(r"([0-9]+)(?::(@?[0-9]+|-1))?", play)
            if not m:
                raise ValueError("expected card, card:enemy, card:@ally or final e")
            slot, target = int(m[1]), m[2]
            if slot in used:
                raise ValueError("duplicate_card")
            used.add(slot)
        guards = {}
        if sep:
            for expr in test.split(","):
                m = re.fullmatch(r"(b|e|n|v)=([0-9]+)", expr)
                if not m or m[1] in guards:
                    raise ValueError("expected ?b=8,e=1,n=3,v=2")
                if m[1] == "v" and (not target or not target.isdecimal()):
                    raise ValueError("v requires an enemy target")
                guards[m[1]] = int(m[2])
        steps.append((slot, target, guards))
    return steps


def face(card):
    return tuple(card.get(k) for k in ("id", "name", "upgraded", "type", "target_type", "cost",
        "star_cost", "costs_x", "star_costs_x", "enchantment", "enchantment_amount",
        "affliction", "affliction_amount", "keywords", "stats"))


def decision(obs):
    raw = obs["frame"].get("raw") or {}
    return (raw.get("decision") == "combat_play" and obs["control"]["ready"] and
            not obs.get("operation_timing", {}).get("remaining_wait_ms", 0) and
            obs["frame"].get("reason") == "decision_available")


def option_for(obs, args):
    command = "end_turn" if not args else "play_card"
    options = [o for o in obs["frame"]["options"] if o["command"]["action"] == command
               and o["command"]["args"] == args]
    return options[0] if len(options) == 1 else None


def args_for(slot, target):
    if slot is None:
        return {}
    args = {"card_index": slot}
    if target is not None:
        if target.startswith("@"):
            args["player_slot"] = int(target[1:])
        else:
            args["target_index"] = int(target)
    return args


def teammates(raw):
    return [a for a in raw.get("team", []) if not a["self"]]


def run_plan(start, tokens, submit, refresh, spend=False):
    """submit(snapshot, option_id, spend) returns an ack. No retries, including on timeout."""
    steps = parse_plan(tokens)
    if not start["control"].get("guarded_flow"):
        raise ValueError("f requires Sts2CoopPlayer 0.5.0")
    if not decision(start):
        raise ValueError("not_ready")
    first = start["frame"]["raw"]
    slots = dict(enumerate(range(len(first["hand"]))))
    for slot, target, _ in steps:
        if slot is not None and slot not in slots:
            raise ValueError("unknown_hand_slot")
        if target is not None and target.isdecimal() and int(target) >= len(first["enemies"]):
            raise ValueError("unknown_enemy")
        if target and target.startswith("@") and not any(
                a["slot"] == int(target[1:]) and a.get("alive") for a in first["team"]):
            raise ValueError("unknown_ally")
    obs = start
    for done, (slot, target, guards) in enumerate(steps):
        raw = obs["frame"]["raw"]
        args = args_for(slots.get(slot), target)
        values = dict(b=raw["player"].get("block"), e=raw["context"].get("energy"),
                      n=len(raw["hand"]))
        if "v" in guards:
            values["v"] = sum(p["amount"] for p in raw["enemies"][int(target)]["powers"]
                              if ident(p) == "VULNERABLE")
        for k, v in guards.items():
            if v != values[k]:
                return done, "guard_" + k, obs
        if slot is not None:
            card = raw["hand"][slots[slot]]
            if face(card) != face(first["hand"][slot]):
                return done, "card_changed", obs
            if done and (card.get("star_costs_x") or (card.get("costs_x") and "e" not in guards)):
                return done, "check_x_cost", obs
        elif done:
            # Never end blindly on a draw or an unexpected opportunity.
            if len(raw["hand"]) != len(slots) or any(
                    o["command"]["action"] == "play_card" for o in obs["frame"]["options"]):
                return done, "check_end", obs
        option = option_for(obs, args)
        if not option:
            return done, "not_legal", obs
        # Confirm a marked attack on the initial screen only. No blanket waiver.
        allowed = bool(spend and not done and option.get("spends_tag_team"))
        if option.get("spends_tag_team") and not allowed:
            return done, "tag_team_reserved", obs
        ack = submit(obs, option["id"], allowed)
        obs = refresh()
        if ack["status"] != "completed" or done + 1 == len(steps):
            return done + 1, ack["status"], obs
        if boundary(start) != boundary(obs) or not decision(obs):
            return done + 1, "recheck_screen", obs
        now = obs["frame"]["raw"]
        receipt = obs["control"].get("retained") or {}
        mapping = receipt.get("slots", [])
        if (not ack.get("request_id") or ack["request_id"] != receipt.get("request_id")
                or len(mapping) != len(raw["hand"]) or mapping[slots[slot]] != -1
                or len(set(mapping)) != len(mapping)
                or any(type(i) is not int or i < -1 or i >= len(now["hand"]) for i in mapping)):
            return done + 1, "unverified_hand_or_targets", obs
        if (teammates(raw) != teammates(now) or
                list(team_marks(raw)) != list(team_marks(now))):
            return done + 1, "team_changed", obs
        if (raw["player"].get("hp") != now["player"].get("hp") or
                [e.get("intents") for e in raw["enemies"]] != [e.get("intents") for e in now["enemies"]]):
            return done + 1, "threat_changed", obs
        slots = {k: mapping[v] for k, v in slots.items() if k != slot}
