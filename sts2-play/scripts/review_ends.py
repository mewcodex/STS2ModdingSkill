"""Read-only list of single-player end-turn submissions and remaining legal options."""
import argparse
import json
from pathlib import Path


def describe(row, number, show_all=False):
    if (row.get("action") or {}).get("action") != "end_turn":
        return
    data = row["raw"]
    ctx, player = data["context"], data["player"]
    hand = data.get("hand") or []
    slots, other = {}, {}
    for option in row.get("options") or []:
        cmd = option["command"]
        action = cmd["action"]
        index = (cmd.get("args") or {}).get("card_index")
        if action == "play_card" and isinstance(index, int) and 0 <= index < len(hand):
            slots[index] = hand[index].get("name") or hand[index].get("id") or "?"
        elif action == "panel_action":
            args = cmd.get("args") or {}
            other[f"{args.get('panel')}/{args.get('button')}"] = None
        elif action != "end_turn":
            other[action] = None
    energy = ctx.get("energy")
    if not show_all and not slots and not other and energy == 0 and row.get("options"):
        return
    cards = " ".join(f"{i}{name}" for i, name in sorted(slots.items()))
    # Never read intents or derive damage from hidden information.
    enemies = " ".join(f"{e.get('hp')}/{e.get('block')}" for e in data.get("enemies") or [])
    actions = " ".join(filter(None, (cards, *other)))
    if not row.get("options"):
        actions = "缺选项记录"
    return (f"L{number} F{ctx.get('floor')} R{ctx.get('round')} {row.get('status', '?')} "
            f"{energy}费 我血/盾 {player.get('hp')}/{player.get('block')} "
            f"敌血/盾 {enemies} 可选 {actions or '仅结束'}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path, help="manual-trajectory.jsonl")
    cli.add_argument("--all", action="store_true", help="Include zero-energy turns with no alternatives")
    args = cli.parse_args()
    with args.path.open(encoding="utf-8-sig") as stream:
        for i, line in enumerate(stream, 1):
            if line.strip() and (text := describe(json.loads(line), i, args.all)):
                print(text)


if __name__ == "__main__":
    main()
