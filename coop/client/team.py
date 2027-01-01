"""Co-op observations only. Suggestions never submit actions."""
SETUPS = {"FLANKING", "KNOCKDOWN", "TAG_TEAM"}
TEAM_BOOSTS = {"FLANKING", "KNOCKDOWN", "TAG_TEAM"}
PERSONAL = {"ONE_TWO_PUNCH", "GIGANTIFICATION", "QUIETUS"}


def ident(obj):
    return obj.get("id", "").split(".")[-1].removesuffix("_POWER")


def active_allies(raw):
    return [p for p in raw.get("team", []) if not p["self"] and p.get("active") and not p["ready"] and p["alive"]]


def vulnerable(card):
    stats = card.get("stats", {})
    return any(k.lower() in ("vulnerable", "vulnerablepower") and v > 0 for k, v in stats.items())


def matching(card, enemy_index, target_index):
    return (card.get("type") == "Attack" and
            (card.get("target_type") == "AllEnemies" or
             (card.get("target_type") == "AnyEnemy" and target_index == enemy_index)))


def team_marks(raw):
    # Match each power instance separately. Different appliers may mark the same enemy.
    for i, enemy in enumerate(raw.get("enemies", [])):
        for power in enemy.get("powers", []):
            if ident(power) in TEAM_BOOSTS and power["amount"] > 0:
                yield i, ident(power), power.get("source_slot"), power["amount"]


def consumption(raw, cmd):
    if cmd.get("action") != "play_card":
        return []
    args = cmd["args"]
    card = raw["hand"][args["card_index"]]
    return [dict(enemy=i, source=source, extra=count)
            for i, power, source, count in team_marks(raw)
            if power == "TAG_TEAM" and source != raw["self_slot"]
            and matching(card, i, args.get("target_index"))]


def short_card(c):
    return {k: c[k] for k in ("index", "name", "id", "type", "target_type", "cost",
            "costs_x", "star_cost", "stats", "upgraded", "can_play", "unknown") if k in c}


def cooperation(raw):
    allies = active_allies(raw)
    setup, attacks, before_attacks = [], [], []
    for p in allies:
        for c in p.get("hand") or []:
            if not c.get("can_play"):
                continue
            ref = {"slot": p["slot"], "card": c["index"], "id": ident(c)}
            if ident(c) == "UNDERWORLD":
                before_attacks.append(ref)
            if vulnerable(c) or ident(c) in SETUPS:
                setup.append({**ref, "vulnerable": vulnerable(c)})
            if c.get("type") == "Attack":
                attacks.append({**ref, "cost": c.get("cost"), "stats": c.get("stats"),
                                "target_type": c.get("target_type")})
    marks = []
    for i, effect, source, amount in team_marks(raw):
        marks.append(dict(enemy=i, effect=effect, source=source, amount=amount,
                          applies_to_me=None if source is None else source != raw["self_slot"],
                          single_use=effect == "TAG_TEAM",
                          other_candidates=[a for a in attacks if a["slot"] != source and
                              a["target_type"] in ("AnyEnemy", "AllEnemies")]))
    personal = [ident(x) for x in raw.get("player", {}).get("powers", []) if ident(x) in PERSONAL]
    free = [p["slot"] for p in raw.get("team", []) if not p["self"] and
            any(ident(x) == "ENSEMBLE" for x in p.get("powers", []))]
    # Show opportunities per target; a hand does not reveal a teammate's plan.
    windows = []
    for i, enemy in enumerate(raw.get("enemies", [])):
        if not enemy.get("is_hittable"):
            continue
        powers = {ident(p): p["amount"] for p in enemy.get("powers", [])}
        waiting = [s for s in setup if (s["vulnerable"] and powers.get("VULNERABLE", 0) <= 0)
                   or s["id"] in SETUPS]
        support = [c["index"] for c in raw.get("hand", [])
                   if c.get("can_play") and (ident(c) in SETUPS or vulnerable(c))]
        if waiting or (support and attacks):
            windows.append(dict(enemy=i, artifact=powers.get("ARTIFACT", 0),
                                vulnerable=powers.get("VULNERABLE", 0),
                                consider_waiting_for=waiting,
                                my_setup_before_ally_attacks=support if attacks else []))
    # Underworld is applied to its owner, then listens for teammates' powered attacks.
    # Do not duplicate it per enemy or predict damage from a visible card.
    mine = [c["index"] for c in raw.get("hand") or [] if c.get("can_play") and ident(c) == "UNDERWORLD"]
    can_hit = any(c.get("type") == "Attack" and c.get("can_play") for c in raw.get("hand") or [])
    return dict(ally_setup=setup, ally_attacks=attacks, enemy_marks=marks, windows=windows,
                underworld_before_allies=mine if attacks else [],
                underworld_before_me=before_attacks if can_hit else [],
                personal_next=personal, shared_free_sources=free)


def boundary(obs):
    raw = obs["frame"].get("raw") or {}
    ctx = raw.get("context", {})
    c = obs["control"]
    return c["session"], c["combat"], raw.get("self_slot"), ctx.get("act"), ctx.get("floor"), ctx.get("round")


def stop_reason(initial, current, mode, target, slot):
    """None means keep observing. Never resolve a wait by sending a command."""
    if current["control"]["session"] != initial["control"]["session"]:
        return "session_changed"
    if current["frame"].get("reason") in ("manual_modal_required", "run_finished"):
        return current["frame"]["reason"]
    if mode == "ready":
        return "ready" if current["control"]["ready"] else None
    if mode == "change":
        return "changed" if current["control"]["revision"] != initial["control"]["revision"] else None
    if boundary(initial) != boundary(current):
        return "phase_changed"
    raw = current["frame"].get("raw") or {}
    old = initial["frame"].get("raw") or {}
    if current["frame"].get("reason") == "waiting_for_action_queue":
        return None
    if raw.get("decision") != "combat_play":
        return "recheck_screen"
    if mode == "ally":
        return None if any(p["slot"] == slot for p in active_allies(raw)) else "ally_no_longer_active"
    enemies = raw.get("enemies", [])
    if target >= len(enemies) or target >= len(old.get("enemies", [])):
        return "target_missing"
    enemy = enemies[target]
    if enemy.get("combat_id") is None or enemy["combat_id"] != old["enemies"][target].get("combat_id"):
        return "target_changed"
    if not enemy.get("is_hittable"):
        return "target_unavailable"
    marks = [(name, src) for i, name, src, _ in team_marks(raw) if i == target]
    if mode == "spent" and not any(k == "TAG_TEAM" for k, _ in marks):
        return "tag_gone"
    if mode == "setup" and any(src is not None and src != raw["self_slot"] for k, src in marks):
        return "setup_present"
    if mode in ("vulnerable", "setup") and any(ident(p) == "VULNERABLE" and p["amount"] > 0
                                               for p in enemy.get("powers", [])):
        return "vulnerable_present"
    if not active_allies(raw):
        return "no_active_allies"
    return None
