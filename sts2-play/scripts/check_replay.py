"""Read a local manual-trajectory.jsonl. Never submit actions or print raw observations."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys


def valid_timestamp(value):
    return type(value) in (float, int) and 0 < value < 1e12 and math.isfinite(value)


def inspect(rows, long_gap):
    previous_ack = previous_turn = None
    previous_room = None
    for step, row in enumerate(rows, 1):
        flags = []
        state = row.get("raw") or {}
        context = state.get("context") or {}
        room = context.get("act"), context.get("floor")
        turn = context.get("round") if row.get("screen") == "COMBAT" else None
        if (None not in room and room == previous_room and type(turn) is int
                and type(previous_turn) is int and turn < previous_turn):
            flags.append("turn_reset")
        previous_room, previous_turn = room, turn
        status = row.get("status")
        if status != "completed":
            flags.append("pending" if status == "pending" else "check_status")

        observed, submitted, ack = (row.get(k) for k in ("observed_at", "time", "ack_at"))
        wait = response = gap = None
        if None in (observed, submitted, ack):
            flags.append("missing_clock")
        elif not all(map(valid_timestamp, (observed, submitted, ack))) or not observed <= submitted <= ack:
            flags.append("invalid_clock")
        else:
            wait, response = submitted - observed, ack - submitted
            if previous_ack is not None:
                gap = observed - previous_ack
                if gap < 0:
                    flags.append("overlap")
                elif gap >= long_gap:
                    flags.append("long_gap")
            if wait >= long_gap:
                flags.append("long_wait")
        previous_ack = ack if wait is not None else None
        yield step, wait, response, gap, flags


def read_rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line, data in enumerate(stream, 1):
            try:
                row = json.loads(data)
            except json.JSONDecodeError:
                raise ValueError(f"第 {line} 行 JSON 不完整，检查原始轨迹") from None
            if not (isinstance(row, dict) and isinstance(row.get("action"), dict)
                    and isinstance(row["action"].get("action"), str)
                    and isinstance(row.get("raw") or {}, dict)
                    and isinstance((row.get("raw") or {}).get("context") or {}, dict)):
                raise ValueError(f"第 {line} 行不是单步操作记录")
            yield row


def main():
    parser = argparse.ArgumentParser(description="离线核对手选轨迹的时间和重打候选边界，行号从 1 开始。")
    parser.add_argument("path", type=Path)
    parser.add_argument("--long-gap", type=float, default=30, help="提示长间隔的秒数，默认 30")
    parser.add_argument("--table", action="store_true", help="逐行输出时间差，单位秒")
    args = parser.parse_args()
    if not math.isfinite(args.long_gap) or args.long_gap <= 0:
        parser.error("--long-gap 需要正数")
    findings = defaultdict(list)
    count = valid = 0
    if args.table:
        print("line\twait_s\tresponse_s\tgap_s\tflags")
    for count, wait, response, gap, flags in inspect(read_rows(args.path), args.long_gap):
        valid += wait is not None
        for flag in flags:
            findings[flag].append(count)
        if args.table:
            times = ["-" if x is None else f"{x:.3f}" for x in (wait, response, gap)]
            print(count, *times, ",".join(flags) or "-", sep="\t")
    if not count:
        raise ValueError("轨迹为空")
    dest = sys.stderr if args.table else sys.stdout
    print(f"共 {count} 行，行内时间有效 {valid} 行。标记仅提示复核，不判定动作成功或 SL。", file=dest)
    for flag, steps in findings.items():
        print(f"{flag} ({len(steps)})", *steps[:12], "…" if len(steps) > 12 else "", file=dest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
