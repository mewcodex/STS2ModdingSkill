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
from brief import render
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


def act(api, stamp, choice, spend=False, logger=None):
    obs = api.observe()
    if stamp != key(obs) or not obs["control"]["ready"]:
        raise ValueError("stale_or_not_ready")
    f = obs["frame"]
    option = next((o for o in f["options"] if o["id"] == choice), None)
    if option is None:
        raise ValueError("unknown_choice")
    if option.get("spends_tag_team", bool(consumption(f.get("raw") or {}, option["command"]))) and not spend:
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


def brief(api, seconds=1.8):
    deadline = time.monotonic() + seconds
    while True:
        obs = api.observe(sequence=True)
        f, c = obs["frame"], obs["control"]
        if "sequence" not in c:
            raise ValueError("brief requires bridge 0.4.1 or newer")
        if c.get("sequence") or f["reason"].endswith("_submitted"):
            return render(obs)
        remaining = obs.get("operation_timing", {}).get("remaining_wait_ms", 0)
        if c["ready"] and not remaining and (f.get("raw") or {}).get("decision") != "combat_play":
            return render(obs)
        if time.monotonic() >= deadline:
            return render(obs)
        time.sleep(min(0.5, max(0.22, remaining / 1000)))


def play(api, offer, plays, spend=False, logger=None):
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
    # Ordinary read for local history only. The original offer binds the native objects.
    obs = api.observe()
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--full", action="store_true", help="Include teammate descriptions and local piles")
    sub = parser.add_subparsers(dest="op", required=True)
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
    api = Local(args.pid)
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
