"""Manual single-player console, bound to the last displayed observation."""
import argparse
import copy
import re

import brief
import recap
import step

HELP = """看 brief / full / choices / status / diagnose / map / deck [all] / relics / piles
查 card h0 c1 d2 p0 r0 a0 / power [名称]  续 resume / note 计划 / mark sl|tech|pause|compact 原因
出 槽名@费[菜单→敌]，输入菜单号或 card:下标:原名，end 必须单发
连 seq 菜单号 菜单号 ... 只用当前帧普通打防，不附加结束。quit 只退控制台。"""
BASIC = re.compile(r"CARD\.(STRIKE|DEFEND)_(IRONCLAD|SILENT|DEFECT|REGENT|NECROBINDER|FOOL)")


def plan(obs, stamp, tokens):
    if len(tokens) < 2 or not all(t.isdecimal() for t in tokens):
        raise ValueError("seq 只接受同一画面的两个或更多出牌菜单号")
    raw = obs["frame"].get("raw") or {}
    if obs["frame"]["screen"] != "COMBAT" or raw.get("combat_panels") or raw.get("commands"):
        raise ValueError("该画面须单步")
    result = []
    for token in tokens:
        cmd = step.resolve(obs, stamp, token)["command"]
        args = cmd.get("args") or {}
        if cmd["action"] != "play_card" or "card_index" not in args:
            raise ValueError("仅限出牌")
        i = args["card_index"]
        card = raw["hand"][i]
        match = BASIC.fullmatch(card["id"])
        if (not match or card.get("rarity") != "Basic" or card.get("cost") != 1
                or any(card.get(k) for k in ("enchantment", "affliction", "keywords", "runtime_specs",
                                             "star_cost", "costs_x", "star_costs_x", "shoot"))
                or i in [a["card_index"] for a in result]):
            raise ValueError("只允许不同手牌位置的普通一费打击、防御")
        attack = match[1] == "STRIKE"
        if (set(args) != ({"card_index", "target_index"} if attack else {"card_index"})
                or (attack and not 0 <= args["target_index"] < len(raw["enemies"]))
                or set(card.get("stats") or {}) != ({"damage"} if attack else {"block"})):
            raise ValueError("目标或结算不明确，改用单步")
        result.append(args)
    if len(tokens) > raw["context"]["energy"]:
        raise ValueError("费用不足")
    return result


def expected(before, after, args):
    """Continue only for exact, observable, nonlethal vanilla outcomes."""
    old, new = before["control"], after["control"]
    if (not new["ready"] or old["session"] != new["session"] or old["revision"] == new["revision"]
            or after["frame"]["screen"] != "COMBAT" or after["frame"].get("reason")):
        return False
    raw = copy.deepcopy(before["frame"]["raw"])
    actual = after["frame"]["raw"]
    card = raw["hand"].pop(args["card_index"])
    raw["context"]["energy"] -= 1
    if "target_index" in args:
        e = raw["enemies"][args["target_index"]]
        hit = card["stats"]["damage"]
        e["hp"] -= max(0, hit - e["block"])
        e["block"] = max(0, e["block"] - hit)
        if e["hp"] <= 0:
            return False
    else:
        raw["player"]["block"] += card["stats"]["block"]
    for i, c in enumerate(raw["hand"]):
        c["index"] = i
    for key in ("preview_stats", "preview_by_target"):
        card.pop(key, None)
    card.update(index=len(raw["discard_pile"]), can_play=False)
    raw["discard_pile"].append(card)
    return raw == actual


def submit(api, obs, stamp, command, hide=False):
    if not command.startswith("seq "):
        option = step.resolve(obs, stamp, command)
        status = api.apply(obs, option)
        return api.get(ready=True), status
    if hide:
        raise ValueError("隐藏意图时仅单步")
    actions = plan(obs, stamp, command.split()[1:])
    removed = []
    status = None
    for args in actions:
        view = step.public_view(obs)
        if any(not e.get("intents") or any(a.get("type") in (None, "未知", "Unknown")
                                             for a in e["intents"])
               for e in view["frame"]["raw"]["enemies"]):
            break
        original = args["card_index"]
        shifted = original - sum(i < original for i in removed)
        current = dict(args, card_index=shifted)
        matches = [i for i, o in enumerate(obs["frame"]["options"])
                   if o["command"]["action"] == "play_card" and o["command"].get("args") == current]
        if len(matches) != 1:
            break
        option = step.resolve(obs, stamp, str(matches[0]))
        status = api.apply(obs, option)
        removed.append(original)
        obs = api.get(ready=True)
        if (status != "completed" or len(removed) == len(actions)
                or not expected(view, step.public_view(obs), current)):
            break
        stamp = step.key(obs)
    if len(removed) == len(actions) and status == "completed":
        return obs, status
    return obs, f"已提交{len(removed)}/{len(actions)}" + (f" {status}" if removed else "")


class Console:
    def __init__(self, api, hide=False):
        self.api = api
        self.hide = hide
        self.stamp = None
        self.room = None

    def handle(self, command, explicit=None):
        if command == "help":
            print(HELP)
            return
        obs = self.api.get(ready=True)
        view = step.public_view(obs, self.hide)
        stamp = step.key(obs)
        action = (command.isdecimal() or command == "end" or
                  command.startswith(("seq ", "card:")))
        if action:
            seen = explicit if explicit is not None else self.stamp
            self.stamp = None
            if seen is None or seen != stamp or not obs["control"]["ready"]:
                print("观察已变或缺少 stamp，未提交")
            else:
                obs, status = submit(self.api, obs, seen, command, self.hide)
                if status != "completed":
                    print(status, "核对当前画面，勿重发")
                view = step.public_view(obs, self.hide)
                stamp = step.key(obs)
        elif explicit is not None:
            raise ValueError("带 stamp 时只接受明确操作")
        elif command.startswith(("note ", "mark ")):
            recap.annotate(command, view)
            if self.stamp == stamp:
                return
        elif command == "resume":
            recap.resume(view)
        elif command != "brief":
            brief.inspect(view, command)
            if self.stamp is None or self.stamp == stamp:
                return
            print("状态变化")
        boss = brief.lineup(view)
        frame = view["frame"]
        raw = frame.get("raw") or {}
        ctx, p = raw.get("context") or {}, raw.get("player") or {}
        room = (view["control"]["session"], frame["screen"], ctx.get("act"), ctx.get("floor"),
                p.get("max_hp"), p.get("gold"), boss)
        short = (room == self.room and frame["screen"] == "COMBAT" and action
                 and command != "end" and view["control"]["ready"])
        brief.overview(view, not short or "?" in boss, short)
        self.room = room
        self.stamp = stamp if obs["control"]["ready"] else None


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=HELP,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--hide-intents", action="store_true")
    cli.add_argument("--loop", action="store_true")
    cli.add_argument("--stamp")
    cli.add_argument("command", nargs="*")
    args = cli.parse_args()
    if args.loop and (args.command or args.stamp):
        cli.error("--loop 先展示当前画面，逐行输入命令")
    if args.command == ["help"]:
        print(HELP)
        return
    import play
    console = Console(play, args.hide_intents)
    command = " ".join(args.command) or "brief"
    while True:
        try:
            console.handle(command, args.stamp)
        except (OSError, RuntimeError, ValueError, IndexError, KeyError, TypeError) as exc:
            console.stamp = None
            print(type(exc).__name__, str(exc)[:160], "先 brief 核对，勿自动重发")
            if not args.loop:
                raise SystemExit(1)
        if not args.loop:
            if console.stamp:
                print("stamp", console.stamp)
            return
        print("§", flush=True)
        try:
            command = input().strip() or "brief"
        except EOFError:
            return
        if command == "quit":
            return


if __name__ == "__main__":
    main()
