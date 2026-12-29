"""Inspect and send explicitly chosen actions to the isolated game's bridge."""
import json
import hashlib
import os
import re
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
import uuid

HERE = Path(__file__).resolve().parent
pid = HERE.joinpath("pid.txt").read_text().strip()
connection = Path(os.environ["LOCALAPPDATA"]) / "Sts2ModelPlayer" / f"connection-{pid}.json"
config = json.loads(connection.read_bytes())
url = config["url"].rstrip("/")
session_path = HERE / "session.json"
port = json.loads(session_path.read_bytes()).get("bridge_port", 18276) if session_path.exists() else 18276
if (type(port) is not int or not 1024 <= port <= 65535
        or url != f"http://127.0.0.1:{port}" or str(config["pid"]) != pid):
    raise ValueError("Unexpected local endpoint or session PID")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(path, payload=None):
    headers = {"Authorization": "Bearer " + config["token"]}
    data = None if payload is None else json.dumps(payload).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        with opener.open(urllib.request.Request(url + path, data, headers), timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{path} HTTP {error.code}: {error.read().decode()}") from None


def _remember_ready(obs):
    """Preserve the first ready timestamp across CLI invocations and state rereads."""
    if not obs["control"].get("ready"):
        return
    now = time.time()
    ctrl = obs["control"]
    identity = [ctrl["session"], ctrl["revision"], obs["frame"]["screen"]]
    digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    cache = HERE / ".last-ready.json"
    try:
        previous = json.loads(cache.read_bytes())
        if previous["key"] == digest and 0 < previous["at"] <= now:
            obs["_observed_at"] = previous["at"]
            return
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        pass
    obs["_observed_at"] = now
    temp = cache.with_name(cache.name + "." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps({"key": digest, "at": now}), encoding="utf8")
    temp.replace(cache)


reward_text = False


def get_for_read(command):
    queries = command[5:].split("|") if command.startswith("look ") else [command]
    slots = []
    for query in queries[:8]:
        words = query.split()
        if words and words[0] == "power":
            slots.append("power")
        if words and words[0] in ("card", "detail"):
            for t in words[1:]:
                if match := re.fullmatch(r"([hcd]|s?[pr])([0-9]{1,6})", t):
                    slots.append(match[1] + str(int(match[2])))
    return get(ready=True, text_slots=slots)


def get(ready=False, *, text_slots=()):
    slots = list(dict.fromkeys((["reward"] if reward_text else []) + list(text_slots)))[:64]
    path = "/observation" + ("?card_text=" + ",".join(slots) if slots else "")
    flashes = 0
    for attempt in range(70 if ready else 1):
        obs = request(path)
        # An icon may still show its trigger threshold after the queue settles.
        # Wait only on normal reads. Never defer an immediate verification read.
        if (ready and attempt < 69 and flashes < 11 and obs["control"]["ready"]
                and obs["control"].get("counter_flashing") and obs["frame"]["screen"] != "GAME_OVER"):
            flashes += 1
            time.sleep(0.09)
            continue
        if not ready or obs["control"]["ready"] or obs["frame"]["screen"] == "GAME_OVER":
            _remember_ready(obs)
            return obs
        time.sleep(0.09)
    return obs


def brief(command):
    return command["action"], command.get("args", {})


def log(frame, command, status, observed_at, submitted):
    item = {"observed_at": observed_at, "time": submitted, "ack_at": time.time(),
            "screen": frame["screen"], "raw": frame.get("raw"), "options": frame["options"],
            "action": command, "status": status}
    with HERE.joinpath("manual-trajectory.jsonl").open("a", encoding="utf-8") as out:
        print(json.dumps(item, ensure_ascii=False), file=out)


def apply(obs, option):
    control = {key: obs["control"][key] for key in ("session", "revision")}
    request("/arm", {**control, "steps": 1})
    observed_at = obs.get("_observed_at")
    submitted = time.time()
    try:
        ack = request("/action", {**control, "option_id": option["id"], "request_id": uuid.uuid4().hex})
    except Exception as error:
        log(obs["frame"], option["command"], str(error), observed_at, submitted)
        raise
    log(obs["frame"], option["command"], ack["status"], observed_at, submitted)
    time.sleep(0.08)
    return ack["status"]


def short(value):
    if not isinstance(value, dict):
        return value
    keys = ("index", "id", "name", "cost", "card_cost", "energy_cost", "costs_x",
            "star_cost", "star_costs_x", "upgraded", "is_upgraded",
            "description", "target_type", "price", "x", "y", "room_type",
            "hp", "max_hp", "block", "intents", "vars", "amount", "visible_amount", "powers")
    result = {k: value[k] for k in keys if k in value}
    for k in ("id", "name"):
        if k in result and result[k]:
            result[k] = result[k].split(".")[-1]
    return result or value


def show(obs):
    frame = obs["frame"]
    raw = frame.get("raw") or {}
    print(frame["screen"], frame.get("reason"), "ready", obs["control"]["ready"], raw.get("context"))
    p = raw.get("player", {})
    if frame["screen"] == "COMBAT" and raw.get("hand") is not None:
        from g import card_cost, resources, powers, custom_targets
        print(f"Draw {raw.get('draw_pile_count')}  HP {p.get('hp')}/{p.get('max_hp')}  Block {p.get('block')}  Powers {powers(p)}  Potions {[(x['index'], short(x)['id']) for x in p.get('potions', [])]}")
        resources(raw)
        for i, enemy in enumerate(raw.get("enemies", [])):
            intents = [(x["type"], {"total_damage": x["damage"], "hits": x["hits"]}) for x in enemy["intents"]]
            print(i, short(enemy)["id"], enemy["hp"], "+", enemy["block"], intents, powers(enemy))
        print("Hand", " | ".join(f"{i} {short(card)['id']}{'+' if card['upgraded'] else ''} @{card_cost(card)}{custom_targets(frame, i, card)}" for i, card in enumerate(raw["hand"])))
        return
    print("player", {k: p[k] for k in ("hp", "max_hp", "block", "gold", "deck_size", "powers", "potions") if k in p})
    for key, val in raw.items():
        if key in {"decision", "context", "player", "draw_pile_public", "draw_pile_count", "discard_pile", "exhaust_pile"}:
            continue
        if key == "map":
            for row in val["rows"]:
                print(" ".join(f"{i['row']},{i['col']}:{i['type'][:3]}{'*' if i.get('marked') else ''}>{','.join(str(c['col']) for c in i.get('children',[]))}" for i in row))
        elif key in {"hand", "enemies", "cards"} and isinstance(val, list):
            for i, item in enumerate(val):
                print(key, i, json.dumps({**short(item), "stats": item.get("stats")} if key == "cards" else short(item), ensure_ascii=False))
        else:
            print(key, json.dumps(val, ensure_ascii=False))
    print("options", " | ".join(f"{i} {brief(o['command'])}" for i, o in enumerate(frame["options"])))


def main():
    import argparse
    import step
    cli = argparse.ArgumentParser(description="Inspect the current visible state. Use step.py to act.")
    cli.add_argument("view", nargs="?", choices=("state", "deck", "piles", "hand"), default="state")
    cli.add_argument("--hide-intents", action="store_true")
    args = cli.parse_args()
    obs = step.public_view(get(ready=True), args.hide_intents)
    raw = obs["frame"].get("raw") or {}
    if line := step.boss_line(obs):
        print(line)
    if args.view == "deck":
        player = raw.get("player", {})
        for key in ("deck", "relics", "potions"):
            print(key, json.dumps(player.get(key, []), ensure_ascii=False))
    elif args.view == "piles":
        for pile in ("draw_pile_public", "discard_pile", "exhaust_pile"):
            print(pile, [short(c).get("id") for c in raw.get(pile, [])])
    elif args.view == "hand":
        for i, card in enumerate(raw.get("hand") or []):
            print(i, json.dumps(card, ensure_ascii=False))
    else:
        show(obs)


if __name__ == "__main__":
    main()
