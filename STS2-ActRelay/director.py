"""Director protocol. Dispatch belongs to the host agent, never to the game process."""
import json

from relay import check, marker, run_id, stage

MODES = ("normal", "lean")


def label(state):
    return stage(state["act"], state.get("boss", False), state.get("leg", 0))


def state_for(root, expected=None):
    """Caller holds the relay lock. Never return gameplay text to the scheduler."""
    data = json.loads((root / ".relay.json").read_bytes())
    check(data["run"] == run_id(root) and data.get("director") in MODES, "非本局 Director 记录")
    flags = data["settings"]
    act, leg, boss = data["act"], data["leg"], data["boss"]
    check(type(act) is int and act in (1, 2, 3) and type(leg) is int and leg in (0, 1)
          and isinstance(flags, list) and (len(flags) == 3 or (len(flags) == 4 and flags[3]))
          and all(type(v) is bool for v in [*flags, boss, data["adaptive"]])
          and (not boss or (len(flags) == 4 and act == 3 and not leg))
          and (not leg or data["adaptive"]), "分段设置不符")
    check(expected is None or label(data) == expected, "接力阶段不符")
    return data


def bind(args, root):
    """Resolve first entry or a same-stage crash recovery, never a handoff."""
    if args.resume is None:
        check(args.act == 1 and not (args.recover or args.leg or args.boss)
              and not (root / ".relay.json").exists(), "Director 只从新局启动，交接用 --next，中断用 --resume")
        if args.director == "lean":
            args.adaptive = args.split_boss = True
    else:
        check(not any((args.director, args.recover, args.leg, args.boss, args.adaptive,
                       args.split_boss, args.extra_act, args.hide_intents, args.reward_text)),
              "--resume 自动沿用同一段设置，不附加其他开关")
        data = state_for(root, args.resume)
        check(data["phase"] == "playing", "交接后必须用 --next 和 --after")
        check(not last_row(root).get("director_end"), "已有结算回执，请核验原生战绩")
        args.act, args.leg, args.boss = data["act"], data["leg"], data["boss"]
        args.director, args.adaptive = data["director"], data["adaptive"]
        args.hide_intents, args.reward_text, args.extra_act = data["settings"][:3]
        args.split_boss = len(data["settings"]) == 4
        args.recover = True
    available(root)


def available(root):
    check(not any((root / name).exists() for name in (
        "stop-test", "result.run", ".sl-request.json", ".sl-error.json")),
        "已请求退出、已归档或重打尚未完成，请核验")
    check((root / "flow.py").is_file(), "Director 需要包含 flow.py 的完整 client")


def end_flag(state, receipt):
    return f"RELAY_END {label(state)} after={receipt['count']}"


def last_row(root):
    last = None
    with (root / "console-sample.jsonl").open("rb") as f:
        for line in f:
            last = line
    check(last, "缺少控制台输出")
    return json.loads(last)


def verify_end(root, expected, after):
    """A terminal screen is a hint only. finish() still requires the native result."""
    data = state_for(root, expected)
    receipt = marker(root)
    flag = end_flag(data, receipt)
    check(data["phase"] == "playing" and receipt["status"] in ("completed", "pending")
          and flag == f"RELAY_END {expected} after={after}",
          "结算报告与本局阶段或步数不符")
    row = last_row(root)
    check(row.get("director_end") == flag and row.get("display", "").splitlines()[-1:] == [flag]
          and row.get("receipt") == receipt, "缺少本局末次结算回执或轨迹变化")
