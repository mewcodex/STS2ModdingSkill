"""Passive Windows resource monitor for isolated single-player clients. No bridge calls."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import re
import time
from ctypes import wintypes as wt

MIB = 1024 * 1024


class Memory(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("load", wt.DWORD)] + [
        (k, ct.c_uint64) for k in ("total", "free", "commit", "available", "virtual", "address", "extended")]


class Counters(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("faults", wt.DWORD)] + [
        (k, ct.c_size_t) for k in ("peak", "working", "pp", "p", "np", "n", "page", "peakpage", "private")]


def capacity():
    stat = Memory()
    stat.length = ct.sizeof(stat)
    if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(stat)):
        raise OSError("GlobalMemoryStatusEx")
    return stat.free // MIB, stat.available // MIB


def process(pid, profile):
    kernel = ct.windll.kernel32
    kernel.OpenProcess.restype = wt.HANDLE
    handle = kernel.OpenProcess(0x1000, False, pid)  # query limited information
    if not handle:
        return None
    handle = wt.HANDLE(handle)
    try:
        buf, size = ct.create_unicode_buffer(32768), wt.DWORD(32768)
        if not kernel.QueryFullProcessImageNameW(handle, 0, buf, ct.byref(size)):
            return None
        exe = Path(buf.value)
        if exe.name.lower() != "slaythespire2.exe" or exe.parent.name != profile:
            return None
        info = Counters()
        info.size = ct.sizeof(info)
        if not kernel.K32GetProcessMemoryInfo(handle, ct.byref(info), info.size):
            return None
        return info.private // MIB, info.working // MIB
    finally:
        kernel.CloseHandle(handle)


def tail(path):
    """Bound I/O, ignore a partially written last record."""
    if not path.exists():
        return {}
    with path.open("rb") as f:
        f.seek(0, 2)
        offset = max(0, f.tell() - 131072)
        f.seek(offset)
        if offset:
            f.readline(131072)
        rows = f.read(131072).split(b"\n")[:-1]
    return json.loads(rows[-1]) if rows else {}


def sample(root, idle, probe=process):
    row = {"run": root.parent.name}
    try:
        meta = json.loads((root/"session.json").read_bytes())
        profile = meta["profile"]
        if not re.fullmatch("Agent115-[0-9a-f]{32}", profile):
            raise ValueError()
        path = root/".relay.json"
        state = json.loads(path.read_bytes()) if path.is_file() else {}
        if state:
            row.update(stage=str(state["act"]) + ("B" if state.get("boss") else ".1" if state.get("leg") else ""),
                       phase=state["phase"])
        log = root/"console-sample.jsonl"
        action = root/"manual-trajectory.jsonl"
        last = tail(log)
        room = last.get("room")
        if not room and action.exists():
            ctx = tail(action).get("raw", {}).get("context", {})
            room = [ctx.get("act"), ctx.get("floor")]
        if room:
            row.update(act=room[0], floor=room[1])
        if (root/"result.run").exists() or last.get("director_end"):
            return dict(row, status="finish_check")
        if (root/".sl-error.json").exists() or (root/"stop-test").exists():
            return dict(row, status="check")
        latest = max((p.stat().st_mtime for p in (path,log,action,root/"session.json") if p.exists()))
        age = max(0, int(time.time() - latest))
        row.update(idle_s=age)
        if (root/".sl-request.json").exists():
            return dict(row, status="reload" if age < idle else "check")
        pid = int((root/"pid.txt").read_text("ascii").strip())
        mem = probe(pid, profile) if 0 < pid < 2**32 else None
        if mem is None:
            return dict(row, status="check")
        row.update(pid=pid, private_mib=mem[0], working_mib=mem[1])
        return dict(row, status="idle_check" if age >= idle else "running")
    except (OSError, TypeError, KeyError, ValueError, AttributeError, IndexError):
        return dict(row, status="unverified")


def decision(rows, free, commit, reserve, extra, stable):
    if any(row["status"]=="finish_check" for row in rows):
        return "finish_check", 0
    if any(row["status"] not in ("running", "reload") for row in rows):
        return "check", 0
    if reserve and min(free, commit) < reserve:
        return "pressure", 0
    if not extra or any(row["status"]=="reload" for row in rows):
        return None, 0
    stable = stable + 1 if min(free, commit) >= extra + reserve else 0
    return ("capacity" if stable >= 2 else None), stable


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--client", action="append", type=Path, required=True)
    p.add_argument("--next-mib", type=int, default=0)
    p.add_argument("--reserve-mib", type=int, default=0)
    p.add_argument("--wait", type=int, default=0, help="deadline in seconds, default snapshot")
    p.add_argument("--interval", type=int, default=15)
    p.add_argument("--idle", type=int, default=300)
    a = p.parse_args()
    roots = [root.resolve() for root in a.client]
    if (len(set(roots)) != len(roots) or min(a.next_mib,a.reserve_mib,a.wait)<0
            or a.interval<2 or a.idle<1 or (a.next_mib and not a.reserve_mib)):
        p.error("use distinct clients, positive reserve with --next-mib, interval >=2 and idle >=1")
    deadline, stable = time.monotonic()+a.wait, 0
    while True:
        rows = [sample(root,a.idle) for root in roots]
        free, commit = capacity()
        event, stable = decision(rows,free,commit,a.reserve_mib,a.next_mib,stable)
        remaining = deadline-time.monotonic()
        if event or remaining<=0:
            print(json.dumps(dict(event=event or ("timeout" if a.wait else "snapshot"),
                                  free_mib=free, commit_available_mib=commit, runs=rows), ensure_ascii=False))
            return
        if remaining < a.interval:
            stable = 0  # do not count two samples a fraction of a second apart
        time.sleep(min(remaining, a.interval))


if __name__ == "__main__":
    main()
