"""Manual co-op CLI. Brief decisions and explicit native card queues."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from brief import explain, map_text, name, render
from guarded import run_plan
from checkpoint import Relay, owner
from team import consumption, cooperation, short_card, stop_reason

HERE = Path(__file__).resolve().parent


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Local:
    def __init__(self, pid):
        path = Path(os.environ["LOCALAPPDATA"]) / "Sts2CoopPlayer" / f"connection-{pid}.json"
        d = json.loads(path.read_bytes())
        if (d["protocol"] != "sts2-coop-player-v1" or d["pid"] != pid or
                not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]{4,5}/", d["url"])):
            raise ValueError("wrong co-op endpoint")
        self.url, self.token = d["url"], d["token"]
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def call(self, path, data=None):
        req = urllib.request.Request(self.url + path,
             data=None if data is None else json.dumps(data).encode(),
             headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=31 if path == "action" else 7) as res:
                return json.load(res)
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"HTTP {err.code}: " + err.read().decode("utf8", "replace")[:300]) from None

    def observe(self, sequence=False):
        obs = self.call("observation?sequence=1" if sequence else "observation")
        obs["observed_at"] = time.time()
        return obs


def key(obs):
    c = obs["control"]
    return f'{c["session"]}:{c["revision"]}'


def view(obs, full=False):
    f = obs["frame"]
    raw = dict(f.get("raw") or {})
    summary = cooperation(raw)
    if not full:
        for k in ("draw_pile_public", "discard_pile", "exhaust_pile"):
            raw.pop(k, None)
        if "player" in raw:
            raw["player"] = {k: v for k, v in raw["player"].items() if k not in ("deck", "relics")}
        if "team" in raw:
            raw["team"] = [dict(p, hand=[short_card(c) for c in p["hand"]]) if p.get("hand") else p
                           for p in raw["team"]]
    options = []
    for option in f["options"]:
        cmd = option["command"]
        item = {"id": option["id"], "action": cmd["action"], **cmd["args"]}
        marks = consumption(raw, cmd)
        if option.get("spends_tag_team", bool(marks)):
            item["spends_tag_team"] = marks or True
        options.append(item)
    return dict(snapshot=key(obs), ready=obs["control"]["ready"], screen=f["screen"], reason=f["reason"],
                quicksl_auto=obs["control"].get("quicksl_auto", False),
                state=raw, cooperation=summary, options=options)


def act(api, stamp, choice, spend=False, logger=None, *, observed=None):
    # arm and action both re-check the cached revision on the game thread.
    obs = observed if observed is not None else api.observe()
    if stamp != key(obs) or not obs["control"]["ready"]:
        raise ValueError("stale_or_not_ready")
    f = obs["frame"]
    option = next((o for o in f["options"] if o["id"] == choice), None)
    if option is None:
        raise ValueError("unknown_choice")
    raw = f.get("raw") or {}
    if (raw.get("decision") == "shop" and raw.get("merchant_sync") is not True
            and option["command"]["action"] in ("buy_card", "buy_relic", "buy_potion", "remove_card")):
        raise ValueError("商店缺少联机同步，请在原版界面购买或删牌。下次启动使用 0.5.1 或更新的联机桥。")
    if option.get("spends_tag_team", bool(consumption(raw, option["command"]))) and not spend:
        raise ValueError("tag_team_reserved: use --spend-tag only after checking other attackers")
    control = {k: obs["control"][k] for k in ("session", "revision")}
    api.call("arm", {**control, "steps": 1})
    record = dict(observed_at=obs["observed_at"], time=time.time(), snapshot=stamp,
                  screen=f["screen"], raw=f.get("raw"), action=option["command"],
                  request_id=uuid.uuid4().hex, status="unconfirmed")
    try:
        ack = api.call("action", {**control, "option_id": choice, "spend_tag": spend, "request_id": record["request_id"]})
        record["status"] = ack["status"]
        return ack
    finally:
        record["ack_at"] = time.time()
        if logger is not None:
            logger(record)


def observe_menu(api, seconds=1.8, *, stable=False):
    deadline = time.monotonic() + seconds
    while True:
        obs = api.observe(sequence=True)
        f, c = obs["frame"], obs["control"]
        if "sequence" not in c:
            raise ValueError("brief requires bridge 0.4.1 or newer")
        if ((c.get("sequence") and (not stable or c["ready"])) or
                f["reason"].endswith("_submitted") or f["reason"] in ("run_finished", "waiting_for_revive_or_team")):
            return obs
        remaining = obs.get("operation_timing", {}).get("remaining_wait_ms", 0)
        if c["ready"] and not remaining and (f.get("raw") or {}).get("decision") != "combat_play":
            return obs
        if time.monotonic() >= deadline:
            return obs
        time.sleep(min(0.5, max(0.22, remaining / 1000)))


def brief(api, seconds=1.8):
    return render(observe_menu(api, seconds))


def play(api, offer, plays, spend=False, logger=None, *, observed=None):
    if not re.fullmatch("[0-9a-f]{12}", offer) or not plays:
        raise ValueError("expected offer and plays")
    seen = set()
    for i, token in enumerate(plays):
        if token == "e" and i == len(plays) - 1:
            continue
        if not re.fullmatch(r"[0-9]+(?::(?:@?[0-9]+|-1))?", token):
            raise ValueError("use card, card:enemy, card:@ally, or final e")
        slot = int(token.split(":")[0])
        if slot in seen:
            raise ValueError("duplicate_card")
        seen.add(slot)
    body = dict(offer=offer, plays=plays, spend_tag=spend, request_id=uuid.uuid4().hex)
    if logger is None:
        return api.call("sequence", body)
    # An ordinary read does not replace an existing native offer.
    obs = observed if observed is not None else api.observe()
    record = dict(observed_at=obs["observed_at"], time=time.time(), snapshot=key(obs),
                  screen=obs["frame"]["screen"], raw=obs["frame"].get("raw"),
                  action=dict(action="sequence", args=dict(offer=offer, plays=plays, spend_tag=spend)),
                  request_id=body["request_id"], status="unconfirmed")
    try:
        ack = api.call("sequence", body)
        record.update(status=ack["status"], submitted=ack["submitted"])
        return ack
    finally:
        record["ack_at"] = time.time()
        logger(record)


def log(record):
    with (HERE / "coop-trajectory.jsonl").open("a", encoding="utf8") as f:
        print(json.dumps(record, ensure_ascii=False), file=f)


def wait(api, first, mode, seconds, target=0, slot=None):
    deadline = time.monotonic() + seconds
    current = first
    while True:
        why = stop_reason(first, current, mode, target, slot)
        if why:
            return why, current
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timeout", current
        time.sleep(min(remaining, 0.4))
        current = api.observe()


HELP = """首屏手牌号。play 2:0 3 1:@0 e 整串入队。f 2:0 3?b=8,e=1 e 逐步核验
?b盾 e费 n手牌数 v目标易伤，等号精确匹配。末尾 e 才结束。耗标首击确认加 --spend-tag
act 3 执行 choice-3。pick 2 选择 c2。card h0 c1 @0:2 p0 r1 查牌。deck pile map team show 查本屏
wait vulnerable 0 4 等敌0易伤至多4秒。也可 setup/spent/ally，wait change 或 wait ready
仅新幕入口可 handoff 计划。brief 刷新。disarm 撤销授权并关闭自动同意。quit 退出控制台"""


def lookup(obs, words):
    raw = obs["frame"].get("raw") or {}
    op, *args = words
    if op == "card" and args:
        return "\n".join(explain(raw, ref) for ref in args)
    if args:
        return None
    if op == "help":
        return HELP
    if op == "map":
        return map_text(raw)
    if op == "deck":
        return " ".join(f"{k}×{v}" for k, v in Counter(name(c) for c in
                        raw.get("player", {}).get("deck", [])).items()) or "无牌组"
    if op == "pile":
        return "\n".join(k + " " + " ".join(f"{n}×{count}" for n, count in
            Counter(name(c) for c in raw.get(k) or []).items())
            for k in ("draw_pile_public", "discard_pile", "exhaust_pile"))
    if op in ("team", "show"):
        data = cooperation(raw) if op == "team" else view(obs, full=True)
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return None


def wait_menu(api, start, args):
    if not args or args[0] not in ("ready", "change", "setup", "vulnerable", "spent", "ally"):
        raise ValueError("wait mode [index] [seconds]")
    mode = args[0]
    indexed = mode not in ("ready", "change")
    if len(args) > 2 + int(indexed) or (indexed and len(args) < 2):
        raise ValueError("wait mode [index] [seconds]")
    index = int(args[1]) if indexed else 0
    seconds = float(args[-1]) if len(args) == 2 + int(indexed) else 4
    if index < 0 or not 0 < seconds <= 30:
        raise ValueError("use index >= 0 and 0 < seconds <= 30")
    slot = index if mode == "ally" else None
    why, _ = wait(api, start, mode, seconds, index, slot)
    # A teammate may have moved again before the new one-use offer was issued.
    after = observe_menu(api, stable=True)
    latest = stop_reason(start, after, mode, index, slot)
    return latest or ("timeout" if why == "timeout" else "changed_again"), after


def execute(api, obs, words, logger):
    op, *args = words
    if words == ["brief"]:
        return "", observe_menu(api, stable=True)
    if words == ["disarm"]:
        api.call("disarm", {})
        return "disarmed", None
    if op == "wait":
        return wait_menu(api, obs, args)
    spend = args[-1:] == ["--spend-tag"]
    if spend:
        args.pop()
    if op == "play":
        offer = obs["control"].get("sequence", "")
        if not offer:
            raise ValueError("no_current_offer")
        ack = play(api, offer, args, spend, logger, observed=obs)
        status = f'{ack["status"]} {len(ack["submitted"])}/{len(args)}'
        time.sleep(0.25)
    elif op == "f":
        confirmed = 0

        def submit(current, choice, allow):
            nonlocal confirmed
            ack = act(api, key(current), choice, allow, logger, observed=current)
            confirmed += 1
            return ack

        try:
            count, reason, after = run_plan(obs, args, submit, lambda: observe_menu(api, stable=True), spend)
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            raise RuntimeError(f"f 已收回执 {confirmed}/{len(args)}，其余未核实。{error}") from error
        return f"{reason} {count}/{len(args)}", after
    elif op in ("act", "pick") and len(args) == 1:
        value = args[0]
        if op == "pick":
            if not value.isdecimal() or spend:
                raise ValueError("pick 2")
            choices = []
            for o in obs["frame"]["options"]:
                cmd = o["command"]
                if (cmd["action"] == "select_card_reward" and cmd["args"].get("card_index") == int(value)
                        or cmd["action"] == "select_cards" and cmd["args"].get("indices") == value):
                    choices.append(o["id"])
            if len(choices) != 1:
                raise ValueError("not_a_unique_card_choice")
            value = choices[0]
        choice = "choice-" + value if value.isdecimal() else value
        status = act(api, key(obs), choice, spend, logger, observed=obs)["status"]
    else:
        raise ValueError("help")
    return status, observe_menu(api, stable=True)


def console(api, relay, *, lean=False, reward_text=False, stage=None, after=None, logger=log):
    def emit(text):
        relay.used += len(text) + 1
        print(text, flush=True)

    def display(current):
        emit(render(current, lean=lean, reward_text=reward_text, loop=True))
        hint = relay.hint(current)
        if hint:
            emit(hint)
        emit("§")

    obs = observe_menu(api, stable=True)
    incoming = relay.receive(obs, stage, after)
    if incoming:
        lean, reward_text = incoming["lean"], incoming["reward_text"]
        emit("交接计划（仅供参考） " + incoming["plan"])
        emit(lookup(obs, ["deck"]))
        emit(lookup(obs, ["map"]))
    display(obs)
    for line in sys.stdin:
        words = line.split()
        if not words:
            continue
        if words == ["quit"]:
            break
        if words == ["."]:
            emit("·")
            continue
        try:
            info = lookup(obs, words)
            if info is not None:
                emit(info)
                emit("§")
                continue
            if words[0] == "handoff":
                emit(relay.send(obs, observe_menu(api, stable=True), " ".join(words[1:]), lean, reward_text))
                return
            status, obs = execute(api, obs, words, logger)
            if status:
                emit(status)
            if obs is None:
                break
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            emit(f"停止 {error}，核对现场，勿重发")
            obs = observe_menu(api, stable=True)
        display(obs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--full", action="store_true", help="Include teammate descriptions and local piles")
    parser.add_argument("--loop", action="store_true", help="Interactive cached menu, one local player")
    parser.add_argument("--lean", action="store_true", help="Compact loop menus")
    parser.add_argument("--reward-text", action="store_true", help="Include card reward descriptions in loop")
    parser.add_argument("--screen-budget", type=int, help="Soft character budget for an act-boundary hint")
    parser.add_argument("--next", dest="stage", type=int, choices=[2, 3])
    parser.add_argument("--after", help="One-use COOP_READY marker")
    sub = parser.add_subparsers(dest="op")
    sub.add_parser("show")
    sub.add_parser("brief", help="Compact state and a one-use combat offer")
    batch = sub.add_parser("play", help="Submit a sequence using the original hand slots")
    batch.add_argument("offer")
    batch.add_argument("plays", nargs="+", help="2:0 1 3:@0 e (only e ends the turn)")
    batch.add_argument("--spend-tag", action="store_true")
    sub.add_parser("disarm")
    sl = sub.add_parser("quicksl")
    sl.add_argument("mode", choices=["check", "on", "off"])
    send = sub.add_parser("act")
    send.add_argument("snapshot")
    send.add_argument("choice")
    send.add_argument("--spend-tag", action="store_true")
    watch = sub.add_parser("wait")
    watch.add_argument("mode", choices=["ready", "change", "setup", "vulnerable", "spent", "ally"])
    watch.add_argument("--seconds", type=float, default=4)
    watch.add_argument("--target", type=int, default=0)
    watch.add_argument("--slot", type=int)
    watch.add_argument("--from-snapshot")
    args = parser.parse_args()
    if args.loop == bool(args.op) or (not args.loop and (args.lean or args.reward_text)):
        parser.error("choose --loop [--lean] [--reward-text] or a single operation")
    if ((args.stage is None) != (args.after is None) or
            (args.stage is not None and not args.loop) or
            (args.screen_budget is not None and (not args.loop or args.screen_budget < 1))):
        parser.error("use --loop [--next ACT --after MARKER] [--screen-budget CHARACTERS]")
    api = Local(args.pid)
    if args.loop or args.op in ("brief", "act", "play"):
        with owner(HERE, args.pid):
            dispatch(args, api, parser)
    else:
        dispatch(args, api, parser)


def dispatch(args, api, parser):
    if args.loop:
        console(api, Relay(HERE, args.pid, args.screen_budget or 140000),
                lean=args.lean, reward_text=args.reward_text, stage=args.stage, after=args.after)
        return
    if args.op == "brief":
        print(brief(api))
        return
    if args.op == "play":
        ack = play(api, args.offer, args.plays, args.spend_tag, log)
        print(f'{ack["status"]} {len(ack["submitted"])}/{len(args.plays)}', flush=True)
        time.sleep(0.25)
        print(brief(api))
        return
    if args.op == "act":
        result = act(api, args.snapshot, args.choice, args.spend_tag, log)
    elif args.op == "quicksl":
        body = {"approve": args.mode == "on", "check": args.mode == "check"}
        if body["approve"]:
            obs = api.observe()
            body.update({k: obs["control"][k] for k in ("session", "revision")})
        result = api.call("quicksl", body)
    elif args.op == "disarm":
        result = api.call("disarm", {})
    else:
        obs = api.observe()
        if args.op == "show":
            if not obs["control"]["ready"] and obs["frame"]["options"]:
                _, obs = wait(api, obs, "ready", 1.2)
            result = view(obs, args.full)
        else:
            if not 0 < args.seconds <= 30 or args.target < 0 or (args.mode == "ally" and args.slot is None):
                parser.error("use 0 < seconds <= 30, target >= 0 and --slot for ally")
            if args.from_snapshot and args.from_snapshot != key(obs):
                why = "snapshot_changed"
            else:
                why, obs = wait(api, obs, args.mode, args.seconds, args.target, args.slot)
            result = dict(wait_result=why, **view(obs, args.full))
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError) as e:
        sys.exit(f"{e}. Observe again before deciding. Never automatically retry.")
