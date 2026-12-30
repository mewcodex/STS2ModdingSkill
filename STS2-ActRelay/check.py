"""Verify a handoff or result. Optional finalization signals only the isolated launcher."""
import argparse
import json
import hashlib
import re
import os
import sys
from collections import Counter
from pathlib import Path
from contextlib import nullcontext
from relay import check, owner, run_id, marker, stage


def alive(pid):
    check(pid > 0, "PID 无效")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        kernel.OpenProcess.restype = w.HANDLE
        kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        kernel.WaitForSingleObject.restype = w.DWORD
        kernel.CloseHandle.argtypes = [w.HANDLE]
        handle = kernel.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
        check(handle, "游戏 PID 已退出或不可查询")
        try:
            return kernel.WaitForSingleObject(handle, 0) == 258
        finally:
            kernel.CloseHandle(handle)
    os.kill(pid, 0)
    return True


def read(path):
    return json.loads(path.read_bytes())


def stats(root, meta):
    notes = root / ".play-notes.json"
    data = read(notes) if notes.is_file() else {}
    if data:
        check(data.get("run") == [meta[k] for k in ("profile","character","seed")], "记录不是本局")
    marks = Counter(m["kind"] for m in data.get("marks", []))
    moves = Counter()
    with (root/"manual-trajectory.jsonl").open("rb") as f:
        for line in f:
            row = json.loads(line)
            moves[row["raw"]["context"]["act"]] += 1
    return f"各幕操作 {dict(moves)} SL {marks['sl']} 技术 {marks['tech']}"


def inspect(root, expected=None, result=None, ascension=10, seed=None, character=None, *, locked=False, after=None):
    with (nullcontext() if locked else owner(root, existing=True)):
        data, meta = read(root/".relay.json"), read(root/"session.json")
        check(data["run"] == run_id(root), "局次不符")
        check((not seed or meta["seed"]==seed) and (not character or meta["character"]==character),
              "指定种子或角色不符")
        receipt = marker(root)
        check(after is None or after == receipt["count"], "交接报告步数与记录不符")
        number, boss, leg = data["act"], data.get("boss",False), data.get("leg",0)
        settings = data["settings"]
        split = len(settings)==4 and settings[3] is True
        check(number in (1,2,3) and (len(settings)==3 or split) and all(type(v) is bool for v in settings)
              and leg in (0,1) and (not leg or data.get("adaptive"))
              and (not boss or (split and number==3 and not leg)), "接力参数冲突")
        label = stage(number,boss,leg)
        check(not expected or expected==label, "交接阶段与预期不符")
        if result is None:
            check(data["phase"]=="handoff" and not data.get("kept")
                  and data["receipt"]==receipt and receipt["status"] in ("completed","pending")
                  and receipt["previous"]==(number if leg or boss else number-1), "交接未完成或回执有变化")
            with (root/"console-sample.jsonl").open("rb") as f:
                tail = None
                for line in f:
                    tail = line
            check(tail, "缺交接输出")
            end = json.loads(tail)
            flag = f"RELAY_READY {label} after={receipt['count']}"
            check(end["command"].startswith("handoff ") and end["command"][8:].strip()==data["plan"]
                  and end["display"].strip()==flag, "末条交接输出不符")
            check(alive(int((root/"pid.txt").read_text().strip())), "游戏 PID 已退出")
            args = [f"--act {number}"]
            for enabled, opt in zip([*settings[:3],split,data.get("adaptive"),leg,boss],
                                    ("--hide-intents","--reward-text","--extra-act","--split-boss",
                                     "--adaptive","--leg 1","--boss")):
                if enabled:
                    args.append(opt)
            return flag + " PID存活 回执一致 下一段 " + " ".join(args)
        check(data["phase"]=="playing" and receipt["previous"] in (
            (3,4) if number==3 and settings[2] else (number,)), "结算阶段不符")
        run = read(result)
        check(run["seed"]==meta["seed"] and run["ascension"]==ascension and run["game_mode"]=="standard"
              and not run["is_custom_game"] and not run["was_abandoned"] and type(run["win"]) is bool
              and len(run["players"])==1, "战绩不符、非单人标准局或已放弃")
        player = run["players"][0]
        check(player["character"].removeprefix("CHARACTER.")==meta["character"].removeprefix("CHARACTER."),
              "战绩角色不符")
        end = run["map_point_history"][-1][-1]["player_stats"][0]
        return (f"{run['build_id']} A{ascension} {meta['seed']} {meta['character']} "
                f"{'胜' if run['win'] else '负'} HP{end['current_hp']}/{end['max_hp']} "
                f"牌{len(player['deck'])} 遗物{len(player['relics'])} " + stats(root,meta))


def finish(root, *, ascension=10, seed=None, character=None, stop=False, end_stage=None, after=None):
    """Read one isolated history, preserve it exactly, optionally signal the owning launcher."""
    with owner(root,existing=True):
        check((end_stage is None) == (after is None), "--end-stage 和 --after 必须成对使用")
        if read(root/".relay.json").get("director") is not None:
            check(end_stage is not None, "Director 结算需要 RELAY_END 对应的 --end-stage 和 --after")
        if end_stage is not None:
            from director import verify_end
            verify_end(root, end_stage, after)
        meta = read(root/"session.json")
        profile = meta["profile"]
        check(re.fullmatch("Agent115-[0-9a-f]{32}",profile), "不是独立测试档")
        saves = Path(os.environ["APPDATA"])/profile/"default/1/modded/profile1/saves"
        check(not (saves/"current_run.save").exists() and not (root/".sl-request.json").exists(),
              "仍在游戏或读档中，不能收尾")
        paths = list((saves/"history").glob("*.run"))
        check(len(paths)==1 and paths[0].is_file() and not paths[0].is_symlink(), "未找到唯一原生战绩")
        raw = paths[0].read_bytes()
        result = json.loads(raw)
        check(result["build_id"]=="v0.115.0","版本不符")
        line = inspect(root,result=paths[0],ascension=ascension,seed=seed,character=character,locked=True)
        check(raw==paths[0].read_bytes() and read(root/"session.json")==meta,"战绩或局次变化")
        dest = root/"result.run"
        if not dest.exists():
            with dest.open("xb") as fp:
                fp.write(raw)
        check(not dest.is_symlink() and dest.read_bytes()==raw, "本地已有不同战绩，未覆盖")
        report = line + " 已归档 " + hashlib.sha256(raw).hexdigest()[:12]
        if stop:
            pid = int((root/"pid.txt").read_text("ascii").strip())
            check(pid>0 and pid!=os.getpid(), "PID 异常")
            if (root/".sl-owner.json").exists():
                identity = read(root/".sl-owner.json")
                check(identity["pid"]==pid and identity["session"]==hashlib.sha256((root/"session.json").read_bytes()).hexdigest(),
                      "启动器身份不符")
            # The launcher owns its Process object. Never signal a PID from disk.
            (root/"stop-test").touch(exist_ok=False)
            report += " 已通知启动器退出，核对启动终端"
        return report


def director_status(root, seed=None, character=None):
    """Exceptional recovery only. Do not start a console or read the game endpoint."""
    from director import available, label, last_row, state_for, verify_end
    with owner(root, existing=True):
        state = state_for(root)
        here = label(state)
        meta = read(root/"session.json")
        check((not seed or meta["seed"] == seed) and (not character or meta["character"] == character),
              "指定种子或角色不符")
        if state["phase"] == "handoff":
            available(root)
            inspect(root, here, locked=True)
            return f"RELAY_READY {here} after={state['receipt']['count']}"
        check(state["phase"] == "playing", "未知阶段")
        row = last_row(root)
        if row.get("director_end"):
            verify_end(root, here, row["receipt"]["count"])
            return row["director_end"]
        available(root)
        check(alive(int((root/"pid.txt").read_text().strip())), "游戏 PID 已退出")
        return f"RELAY_PAUSED {here}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", required=True, type=Path)
    parser.add_argument("--expect")
    parser.add_argument("--end-stage", help="Director terminal stage, use with --finish --after")
    parser.add_argument("--after", type=int, help="Director terminal receipt count")
    parser.add_argument("--seed")
    parser.add_argument("--character")
    parser.add_argument("--ascension",type=int,default=10)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--director-status", action="store_true", help="check interrupted Director stage without taking control")
    mode.add_argument("--result", type=Path, nargs="?", const=Path("result.run"))
    mode.add_argument("--finish",action="store_true",help="save and summarize the unique isolated native result")
    parser.add_argument("--stop",action="store_true",help="only with --finish, signal this launcher after archiving")
    args = parser.parse_args()
    check(not args.stop or args.finish, "--stop 只能配合 --finish")
    check(args.finish or (args.end_stage is None and args.after is None), "结算回执仅与 --finish 合用")
    if args.director_status:
        check(args.expect is None, "查询 Director 状态不指定 --expect")
        print(director_status(args.client, args.seed, args.character))
        return
    if args.finish:
        check(args.expect is None, "收尾不使用交接阶段")
        print(finish(args.client,ascension=args.ascension,seed=args.seed,character=args.character,stop=args.stop,
                     end_stage=args.end_stage,after=args.after))
        return
    result = args.result
    if result == Path("result.run"):
        result = args.client/result
    print(inspect(args.client,args.expect,result,args.ascension,args.seed,args.character))


if __name__ == "__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError,IndexError) as exc:
        sys.exit("未通过 · "+str(exc)[:140])
