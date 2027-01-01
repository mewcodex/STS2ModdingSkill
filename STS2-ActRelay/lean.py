"""Shared single-player console plus a local relay cost hint. No game policy."""
import contextlib
import io
import json
import math
import quick
import chains

NOTES = chains.NOTES


class Console(quick.Console):
    def __init__(self, api, hide=False, reward_text=False):
        super().__init__(api, hide, reward_text, lean=True)


def capture(fn, *args, **kwargs):
    """Used by the separate offline trajectory verifier."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(*args, **kwargs)
    return out.getvalue()


def usage(path, start):
    """Approximate only the current leg's public terminal traffic, no live introspection."""
    if not path.is_file():
        return 0, 0
    total = calls = 0
    try:
        with path.open('rb') as f:
            f.seek(start)
            for line in f:
                row = json.loads(line)
                if row["command"] != ".":
                    calls += 1
                    total += 40 + len((row["command"]+row["display"]).encode("utf8")) / 2.4
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return 0, 0
    return total, calls


def traffic(path, start):
    return usage(path, start)[0]


# Approximate model calls per room, including rewards. Unknown stays unknown.
PRIOR = dict(Monster=14, Elite=19, Boss=34, RestSite=3, Treasure=3, Shop=6, Unknown=6)


def room_tag(frame):
    ctx = ((frame or {}).get("raw") or {}).get("context") or {}
    a, floor, kind = (ctx.get(k) for k in ("act", "floor", "room_type"))
    if type(a) is int and type(floor) is int and floor > 0 and isinstance(kind, str) and kind in PRIOR:
        return [a, floor, kind]


def pace(rows, act):
    """Pool observed room lengths, discount earlier acts and limit outliers."""
    rooms = {}
    for row in rows:
        tag = row.get("room")
        if not tag or row.get("command", "").split(" ", 1)[0] in (".", "start", "handoff", "keep", "later"):
            continue
        a, floor, kind = tag
        if kind in PRIOR and kind != "Unknown" and 1 <= a <= act:
            key = a, floor, kind
            rooms[key] = rooms.get(key, 0) + 1
    totals = {k: 2 * v for k, v in PRIOR.items()}
    weights = dict.fromkeys(PRIOR, 2)
    for (a, _, kind), n in rooms.items():
        w = .5 ** (act - a)
        totals[kind] += w * min(n, 2 * PRIOR[kind])
        weights[kind] += w
    return {k: totals[k] / weights[k] for k in PRIOR}


def room_rates(path, act):
    try:
        with path.open("rb") as f:
            return pace((json.loads(line) for line in f), act)
    except (OSError, ValueError, AttributeError, KeyError, TypeError, OverflowError):
        return PRIOR


def horizon(frame, rates, split):
    """Min/max work over reachable public routes up to the next possible handoff.
    Third value is the additional work if the same player also takes both bosses.
    """
    return route_spans(frame, rates, split)[0]


def route_spans(frame, rates, split, delay=0):
    """Compare handing off now with waiting for the scheduled mid-act review."""
    raw = frame["raw"]
    ctx = raw["context"]
    bosses = ctx["bosses"]
    boss = bosses[0]
    fights = rates["Boss"] * len(bosses)
    separate = split and ctx["act"] == 3 and len(bosses) >= 2

    def key(node):
        pos = node["row"], node["col"]
        if any(type(x) is not int for x in pos):
            raise ValueError("invalid map position")
        return pos

    start = key(boss)
    choices = raw["choices"]
    if len(choices) == 1 and choices[0]["type"] == "Boss" and key(choices[0]) == start:
        return (fights, fights, 0), None
    nodes = {}
    for row in raw["map"]["rows"]:
        for node in row:
            pos = key(node)
            if pos in nodes:
                raise ValueError("duplicate map position")
            nodes[pos] = node
    # Missing links invalidate that branch and every route that can enter it.
    costs = {start: (0, 0)}
    for pos in sorted(nodes, reverse=True):
        node = nodes[pos]
        if pos[0] >= start[0] or node["type"] not in PRIOR or node["type"] == "Boss":
            continue
        links = [key(n) for n in node["children"]]
        if links and all(k in costs and k[0] > pos[0] for k in links):
            n = rates[node["type"]]
            costs[pos] = (n + min(costs[k][0] for k in links), n + max(costs[k][1] for k in links))
    if any(nodes[key(n)]["type"] != n["type"] for n in choices):
        raise ValueError("map menu mismatch")
    frontier = [key(n) for n in choices]
    extra = 0 if separate else fights

    def remaining(points):
        return min(costs[p][0] for p in points) + extra, max(costs[p][1] for p in points) + extra

    now = (*remaining(frontier), fights - extra)
    if delay not in (1, 2) or any(p[0] != ctx.get("floor") for p in frontier):
        return now, None
    # Only expand legal continuations. The cheapest prefix and cheapest full
    # route need not coincide, so do not subtract independent min/max costs.
    paths = [(p, 0) for p in frontier]
    for _ in range(delay):
        advanced = []
        for p, spent in paths:
            for child in nodes[p]["children"]:
                q = key(child)
                if q[0] != p[0]+1 or q == start:
                    return now, None
                advanced.append((q, spent + rates[nodes[p]["type"]]))
        paths = advanced
    spent = [n for _, n in paths]
    return now, (delay, min(spent), max(spent), *remaining([p for p, _ in paths]))


def estimate(total, director, bounds=None, later=False, rounds=0, *, comparison=None):
    """Heuristic, never a quota reading. Reset the disposable context at each handoff."""
    if total < 1000:
        return "", False
    cost = .20 if director else .924
    calls = math.ceil(cost / (.40e-6 * 1.2 * total))
    hint = "Director 试算 " if director else ""
    hint += (f"本段{rounds}轮，" if rounds else "") + f"终端约{total/1000:.1f}k，约{calls}次调用回本"
    if bounds is None:
        return hint + "，路线不全，自行判断。", False
    lo, hi, extra = bounds
    label = "双 boss 前" if extra else "到幕末"
    def span(a, b):
        return str(round(a)) if round(a) == round(b) else f"{a:.0f}–{b:.0f}"
    hint += f"，{label}还约{span(lo,hi)}次"
    if extra:
        hint += f"（含双 boss 共{span(lo+extra,hi+extra)}）"
    strong = lo >= calls and (lo + hi) / 2 >= 2 * calls
    # A profitable reset can still waste the only mid-act slot too early.
    # Keep the gate and the keep-reason requirement. Only change the advice.
    if (comparison and later and director and strong and rounds >= calls
            and (lo + hi) / 2 > 1.5 * rounds):
        delay, first_lo, first_hi, last_lo, last_hi = comparison
        hint += (f"，现在交接后段偏长。若再走{delay}层，本段约{span(rounds+first_lo,rounds+first_hi)}轮，"
                 f"后段约{span(last_lo,last_hi)}轮")
        action = "获准暂缓可先 later，否则 handoff"
    elif strong:
        action = "建议 handoff"
    elif hi + extra < calls:
        action = "可留任时建议 keep"
    elif later:
        action = "可留任时建议 later"
    else:
        action = "结合机制判断"
    return hint + "，" + action + "。", strong


def advice(path, start, frame, director, split, later, *, delay=0):
    total, rounds = usage(path, start)
    try:
        rates = room_rates(path, frame["raw"]["context"]["act"])
        bounds, comparison = route_spans(frame, rates, split, delay)
    except (AttributeError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        bounds, comparison = None, None
    return estimate(total, director, bounds, later, rounds, comparison=comparison)


def handoff_hint(path, start, *, director=False):
    return estimate(traffic(path, start), director)[0]
