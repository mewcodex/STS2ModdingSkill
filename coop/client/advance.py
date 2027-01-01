"""Local-seat navigation only. Never infer a choice from an enabled button count."""


def identity(obs):
    raw = obs["frame"].get("raw") or {}
    seat = raw.get("self_slot")
    roster = raw.get("team") or []
    session = obs["control"].get("session")
    role = raw.get("network_role")
    if (session and role in ("Client", "Host") and type(seat) is int and seat >= 0
            and [p.get("slot") for p in roster if p.get("self") is True] == [seat]
            and len({p.get("slot") for p in roster}) == len(roster)
            and all(type(p.get("slot")) is int and p.get("character") for p in roster)):
        return session, role, seat, tuple((p["slot"], p["character"]) for p in roster)


def fresh(before, after):
    a, b = before["control"], after["control"]
    return (identity(before) is not None and identity(before) == identity(after)
            and type(a.get("revision")) is type(b.get("revision")) is int and a["revision"] < b["revision"])


def allows_follow(before, words, status, after):
    """No implicit navigation from a lobby, failed receipt, combat or potion throw."""
    if words[0] not in ("act", "pick", "mend") or not fresh(before, after):
        return False
    f = before["frame"]
    if f["screen"] not in {"REST", "CHEST", "EVENT", "REWARD", "SHOP", "CARD_SELECTION", "TARGET_SELECTION"}:
        return False
    if status not in ("completed", "pending"):
        return False
    if words[0] != "act":
        return status == "completed"
    value = "choice-" + words[1] if words[1].isdecimal() else words[1]
    cmd = next((o["command"] for o in f["options"] if o["id"] == value), {})
    if status == "pending":
        # A new, actionable map proves a room exit. No other pending action continues.
        return (after["frame"]["screen"] == "MAP" and (cmd.get("action") in ("ui_proceed", "ui_proceed_rewards")
                or cmd.get("action") == "choose_option" and (f.get("raw") or {}).get("event_finished") is True))
    return cmd.get("action") in {"ui_proceed", "ui_proceed_rewards", "ui_claim_reward", "choose_option",
                                  "vote_relic", "skip_relic", "choose_reward_alternative", "choose_target",
                                  "select_card_reward", "skip_card_reward", "select_cards"}


def forced(obs):
    """Return the exact native option and a receipt label, or None on any ambiguity."""
    f, c = obs["frame"], obs["control"]
    r, opts = f.get("raw") or {}, f.get("options") or []
    if (c.get("ready") is not True or c.get("busy") is not False or c.get("armed") is not False or c.get("sequence")
            or f.get("reason") != "decision_available" or identity(obs) is None
            or len(opts) != 1 or opts[0].get("id") != "choice-0" or opts[0].get("spends_tag_team")
            or (obs.get("operation_timing") or {}).get("in_flight")
            or any(r.get(k) for k in ("rewards", "blocked_potion", "targets", "treasure_relics",
                                       "relic_votes", "bundles", "alternatives", "cards", "panels"))):
        return None
    seat = r["self_slot"]
    cmd = opts[0]["command"]
    action, args = cmd.get("action"), cmd.get("args")
    screen, kind = f.get("screen"), r.get("decision")
    ctx = r.get("context") or {}
    if type(ctx.get("act")) is not int or type(ctx.get("floor")) is not int:
        return None
    if screen == "MAP" and kind == "map_select" and action == "select_map_node":
        choices = r.get("choices") or []
        votes = [v for v in r.get("map_votes") or [] if v.get("slot") == seat]
        if (len(choices) != 1 or votes != [dict(slot=seat, row=None, col=None)]
                or r.get("options") or r.get("event_votes")):
            return None
        node = choices[0]
        if (not isinstance(args, dict) or set(args) != {"row", "col"}
                or not all(type(node.get(k)) is type(args.get(k)) is int and args[k] == node[k] >= 0
                           for k in ("row", "col"))
                or (ctx["floor"] == 0 and (args["row"] != 0 or node.get("type") != "Ancient"))):
            return None
        label = f'地图{args["row"]},{args["col"]} {node.get("type","")}' + ("*" if node.get("marked") else "")
    elif (screen == "EVENT" and kind == "event_choice" and action == "choose_option"
          and r.get("event_finished") is True and args == {"option_index": 0}
          and type(args["option_index"]) is int and not r.get("choices")):
        votes = r.get("event_votes")
        # Shared events also use NEventRoom.Proceed() after IsFinished. Never vote.
        if votes is not None and votes != [dict(slot=p["slot"], option_index=None) for p in r["team"]]:
            return None
        choices = r.get("options") or []
        if len(choices) != 1:
            return None
        a = choices[0]
        if (type(a.get("index")) is not int or a.get("index") != 0 or a.get("text_key") != "PROCEED"
                or a.get("is_proceed") is not True or a.get("is_locked") is not False
                or a.get("description") != "" or a.get("will_kill_player") is not False
                or a.get("has_relic_preview") is not False or a.get("is_enabled", True) is not True
                or set(a) - {"index", "title", "description", "text_key", "is_proceed", "is_locked",
                             "will_kill_player", "has_relic_preview", "is_enabled"}):
            return None
        label = "事件结束"
    elif (kind == "navigation" and args == {} and not r.get("options") and not r.get("choices")
          and not r.get("event_votes") and (screen, action) in {
              ("REWARD", "ui_proceed_rewards"), ("REST", "ui_proceed"), ("CHEST", "ui_proceed")}):
        label = {"REWARD": "空奖励页", "REST": "离开火堆", "CHEST": "离开宝箱"}[screen]
    else:
        return None
    return opts[0], f'A{ctx["act"]}F{ctx["floor"]} {label}'


def mend(obs, seat):
    """Resolve a displayed seat, not the positional index of a target or option."""
    frame = obs["frame"]
    r = frame.get("raw") or {}
    if (identity(obs) is None or frame.get("screen") != "TARGET_SELECTION"
            or r.get("decision") != "choose_target" or r.get("target_kind") != "mend"
            or (r.get("context") or {}).get("room_type") != "RestSite"
            or not seat.isdecimal() or int(seat) == r["self_slot"]):
        raise ValueError("进入火堆愈合选人后再用 mend 队友席号")
    selected = int(seat)
    allies = [a for a in r["team"] if a.get("slot") == selected and a.get("self") is False]
    targets = [t for t in r.get("targets") or [] if t.get("player_slot") == selected]
    if (len(targets) == len(allies) == 1 and type(targets[0].get("target_index")) is int
            and all(type(targets[0].get(k)) is int and targets[0][k] == allies[0].get(k)
                    for k in ("hp", "max_hp"))):
        matches = [o for o in frame["options"] if o["command"]["action"] == "choose_target"
                   and o["command"]["args"] == dict(player_slot=selected, target_index=targets[0]["target_index"])]
        if len(matches) == 1:
            return matches[0]["id"]
    raise ValueError("队友与原版可选头像未能一一对应，请核对当前菜单")
