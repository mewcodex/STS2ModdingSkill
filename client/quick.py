"""Manual single-player console, bound to the last displayed observation."""
import argparse
import re

import brief
import chains
import recap
import step

HELP = """看 brief / full / choices / status / diagnose / map / deck [all] / relics / piles / event 事件正文
查 card h0 c1 d2 p0 r0 a0 / 商店 sr0 sp1（遗物、药水货号） / detail h0 原ID及完整字段 / power [名称]  续 resume / note 计划 / mark sl|tech|pause|compact 原因
出 槽名@费[菜单→敌]，输入菜单号或 card:下标:原名，单发 end 或显式放在战斗链末尾
准 play:0:1:打击 按手牌槽0打敌1，没箭头用 play:2:-:防御，→自用 自。核对完整名或ID
简 2防御@1= 或 2打击@1=→0 表示菜单号同手牌槽 2。药槽名[菜单→敌]，4-6→0-2 逐一对应
核 状态同前、药同前、敌0沿用同回合状态、药名、单敌名。菜单号每屏重看。brief 展开
简 h0-2 指手牌槽0到2。c0~2 指连续相同的可选牌，仍选单个下标。附同沿用本行附魔名
连 chain 4 7?e=1,b=5 end · 首帧菜单号，? 后检查行动前 e/b/hp/stars/t0/s0（费用/盾/血/星星/敌0血/敌0盾）
验 chain 4 7?out=1,t0.Weak=off · 上张离手后费用、状态消失。resources 看公开面板，预期全文放在下一动作之后，如 chain 4 7 {"clocks":[]}
简写 p.*shell=4 按当前唯一状态ID末词绑定。新加状态用完整ID
球 chain 1 3?orb=冰霜:2:5 · 只允许上一步向空槽追加一个球，按名称或ID:被动:激发核对
奖 chain gold potion relic card · 两份金币 chain gold gold card · chain 1 next map:3:4 · chain open take next · chain c2 c0 confirm
选 c 编号取首屏，只有计划好选哪几张并确认时才写末尾 confirm。中断按新屏重看，不重发。
图 空奖励页 next 接预选地图时自动复核，建议写明类型 map:3:4:RestSite。换幕或换首领时停下。
店 chain leave next map:3:4:RestSite · 仅在决定离店后使用，路线未定则省略 map。买卖单发。
战 多敌群攻后再指定单体目标，需在群攻后的第一步写齐各敌预计剩血，否则停下复核。
查 look card h0 h2 | piles | relics · seq 4 7 仍仅限普通打防。quit 只退控制台。
文 界面=可见标签，牌面=游戏格式化。目标预览另列，detail 可核对模板和原始字段。
物 card p1 r0 查看药槽 1 与遗物 0 的游戏提示，药槽按原编号。
收 --loop 输出未齐时单独发 . 回车，只回 ·，等前一条的 §。不查游戏，不代表游戏就绪。
读 --reward-text 普通卡奖直接列牌文，最多五张。复杂选择仍看菜单并用 card c0 c1 查。"""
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
    return chains.changed_as_planned(before, after, args, basic=True)


def settled_stop(status):
    """Only shorten stops after a completed action with a fresh, ready combat screen."""
    return re.fullmatch(r"(已提交\d+/\d+) 战斗结算变化(?: · (.+))?", status or "")


def ready_picker(previous, room, raw, status):
    """Reuse the compact layout, never the prior choices, for a ready combat picker."""
    return (room[1] == "CARD_SELECTION" and previous is not None
            and previous[1] in ("COMBAT", "CARD_SELECTION")
            and room[0] == previous[0] and room[2:] == previous[2:]
            and (raw.get("selection_context") or {}).get("in_combat") is True
            and (status == "pending"
                 or re.fullmatch(r"已提交(\d+)/\1 pending decision_available", status or "") is not None))


def submit(api, obs, stamp, command, hide=False):
    if command.startswith("chain "):
        return chains.run(api, obs, stamp, command, hide)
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
        if not chains.normal(obs) or not chains.visible(view["frame"]["raw"]):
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


def changed_fields(previous, current):
    """Compare only the filtered menu and public fields, never print raw values."""
    if previous is None:
        return "缺少上次画面"
    if previous["screen"] != current["screen"]:
        return "页面切换"
    changed = ["菜单"] if previous.get("options") != current.get("options") else []
    before, after = previous.get("raw") or {}, current.get("raw") or {}
    for key, name in (("context", "楼层或回合资源"), ("player", "自身"), ("enemies", "敌人"),
                      ("hand", "手牌或预览"), ("cards", "候选牌"), ("options", "选项"),
                      ("draw_pile_public", "抽牌堆"), ("discard_pile", "弃牌堆")):
        if before.get(key) != after.get(key):
            changed.append(name)
    return "、".join(changed[:4]) or ("其他公开字段" if before != after else "公开字段相同，凭据已变")


class Console:
    def __init__(self, api, hide=False, reward_text=False):
        self.api = api
        self.hide = hide
        self.reward_text = reward_text
        self.stamp = None
        self.room = None
        self.previous = None
        self.last_frame = None

    def handle(self, command, explicit=None):
        if command == "help":
            print(HELP)
            return
        read = getattr(self.api, "get_for_read", None)
        if not self.hide and callable(read) and (
                command == "power" or command.startswith(("look ", "card ", "detail ", "power "))):
            obs = read(command)
        else:
            obs = self.api.get(ready=True)
        view = step.public_view(obs, self.hide)
        stamp = step.key(obs)
        prior = self.previous
        self.previous = None
        status = None
        action = (command.isdecimal() or command == "end" or
                  command.startswith(("seq ", "chain ", "card:", "play:")))
        if action:
            seen = explicit if explicit is not None else self.stamp
            self.stamp = None
            if seen is None or seen != stamp or not obs["control"]["ready"]:
                reason = ("缺少 stamp" if seen is None else "未就绪" if not obs["control"]["ready"]
                          else "指定 stamp 已失效" if explicit is not None
                          else changed_fields(self.last_frame, view["frame"]))
                print("未提交 ·", reason)
            else:
                try:
                    obs, status = submit(self.api, obs, seen, command, self.hide)
                except (OSError, RuntimeError, ValueError, IndexError, KeyError, TypeError) as exc:
                    if not command.startswith(("chain ", "seq ")) or explicit is not None:
                        raise
                    print(type(exc).__name__, str(exc)[:160])
                    # Never retry, even if the last action timed out after submission.
                    obs = self.api.get(ready=True)
                    status = "已重新观察"
                if stop := settled_stop(status):
                    print(stop[1], stop[2] or "结算变化", "勿重发")
                elif status != "completed":
                    print(status, "核对当前画面，勿重发")
                view = step.public_view(obs, self.hide)
                stamp = step.key(obs)
        elif explicit is not None:
            raise ValueError("带 stamp 时只接受明确操作")
        elif command.startswith(("note ", "mark ")):
            recap.annotate(command, view)
            if self.stamp == stamp:
                self.previous = prior
                return
        elif command == "resume":
            recap.resume(view)
        elif command != "brief":
            queries = ([q.strip() for q in command[5:].split("|")]
                       if command.startswith("look ") else [command])
            if not all(queries) or len(queries) > 8:
                raise ValueError("look 用 | 分隔 1~8 个查询")
            for query in queries:
                try:
                    brief.inspect(view, query)
                except ValueError as exc:
                    # A bad slot in a read-only query must never sign an unseen frame.
                    if self.stamp != stamp or not view["control"]["ready"]:
                        raise
                    print("查询失败", str(exc)[:120])
            if self.stamp is None or self.stamp == stamp:
                self.previous = prior
                return
            print("状态变化")
        boss = brief.lineup(view)
        frame = view["frame"]
        raw = frame.get("raw") or {}
        ctx, p = raw.get("context") or {}, raw.get("player") or {}
        room = (view["control"]["session"], frame["screen"], ctx.get("act"), ctx.get("floor"),
                p.get("max_hp"), p.get("gold"), view["control"].get("combat"), boss)
        ready = view["control"]["ready"] and frame.get("reason") in (None, "decision_available")
        dense = (ready and action and explicit is None
                 and (status == "completed" or bool(settled_stop(status))
                      or ready_picker(self.room, room, raw, status)))
        same_act = (self.room and room[0] == self.room[0] and room[2] == self.room[2]
                    and boss == self.room[-1])
        show_boss = (not dense or not same_act or "?" in boss or frame["screen"] == "MAP"
                     or (ctx.get("act") == 3 and (frame["screen"] in ("SHOP", "REST", "EVENT")
                                                  or raw.get("decision") == "card_reward"))
                     or (frame["screen"] == "COMBAT" and room != self.room))
        same_turn = (dense and room == self.room and frame["screen"] == "COMBAT" and prior is not None
                     and ctx.get("round") is not None and ctx["round"] == (prior.get("context") or {}).get("round")
                     and not command.split()[-1].startswith("end"))
        brief.overview(view, show_boss, same_turn, dense=dense, previous=prior if same_turn else None,
                       reward_text=self.reward_text)
        if ready and frame["screen"] == "COMBAT":
            self.previous = raw
        self.room = room
        self.stamp = stamp if obs["control"]["ready"] else None
        self.last_frame = frame if self.stamp else None


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=HELP,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--hide-intents", action="store_true")
    cli.add_argument("--loop", action="store_true")
    cli.add_argument("--reward-text", action="store_true", help="普通卡奖到达时同时显示牌文")
    cli.add_argument("--stamp")
    cli.add_argument("command", nargs="*")
    args = cli.parse_args()
    if args.loop and (args.command or args.stamp):
        cli.error("--loop 先展示当前画面，逐行输入命令")
    if args.command == ["help"]:
        print(HELP)
        return
    import play
    play.reward_text = args.reward_text and not args.hide_intents
    if args.loop:
        print("= 表示菜单号同手牌槽，4-6→0-2 逐一对应，药槽名[菜单→敌]，商店价格[购买号]，brief 展开")
        print("药同前、敌0只省略同回合药名或单敌名。菜单重看。c0~2表示连续相同候选，附同沿用本行附魔名。")
        print("两步已选定用 chain 1 3（同屏菜单号）或 chain gold card。抽牌放最后。中断按新菜单重选，勿重发。")
        print("输出未齐可单独发 . 收尾，等上条结束符。· 仅表示控制台已读到点号。")
    console = Console(play, args.hide_intents, args.reward_text)
    command = " ".join(args.command) or "brief"
    while True:
        try:
            console.handle(command, args.stamp)
        except (OSError, RuntimeError, ValueError, IndexError, KeyError, TypeError) as exc:
            console.stamp = None
            hint = "先 brief 核对，勿自动重发"
            if args.loop and isinstance(exc, RuntimeError) and "HTTP 403" in str(exc):
                hint = "若本局游戏已重启，quit 退出旧控制台，在本局目录重开控制台再 resume，勿重发"
            print(type(exc).__name__, str(exc)[:160], hint)
            if not args.loop:
                raise SystemExit(1)
        if not args.loop:
            if console.stamp:
                print("stamp", console.stamp)
            return
        print("§", flush=True)
        try:
            command = input().strip() or "brief"
            # A delayed read can be collected without another observation. Keep
            # exactly one § per real command, even if several dots were queued.
            while command == ".":
                print("·", flush=True)
                command = input().strip() or "brief"
        except EOFError:
            return
        if command == "quit":
            return


if __name__ == "__main__":
    main()
