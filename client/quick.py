"""Manual single-player console, bound to the last displayed observation."""
import argparse
import hashlib
import json
import re

import brief
import chains
import recap
import step

FLOW_PREFIXES = ("f ", "flow ")
CHAIN_PREFIXES = ("chain ", "batch ", "seq ") + FLOW_PREFIXES

HELP = """看 brief / full / choices / status / diagnose / map [full] / deck [all] / relics / piles / event 事件正文
进 --loop 默认跟进已结算确认和唯一地图点。auto off/on 切换，go 单次推进。不会自动开店、投药、选人或放弃奖励
查 card h0 c1 d2 p0 r0 a0 / 商店 sr0 sp1（遗物、药水货号） / detail h0 原ID及完整字段 / power [名称]  续 resume / note 计划 / mark sl|tech|pause|compact 原因
出 槽名@费[菜单→敌]，输入菜单号或 card:下标:原名，单发 end 或显式放在战斗链末尾
准 play:0:1:打击 按手牌槽0打敌1，没箭头用 play:2:-:防御，→自用 自。核对完整名或ID
选 f 3 单步，f c2 单选，裸 c2 仍只读。确认整手留位用 f c2 stay2@0，新增关键词见 help pick
验 f 1 play:2:-:防御 连发前先核对首屏手牌槽2和牌名。选牌后请用新屏，别沿用旧号
简 2防御@1= 或 2打击@1=→0 表示菜单号同手牌槽 2。药槽名[菜单→敌]，4-6→0-2 逐一对应
核 状态同前、药同前、敌0沿用同回合状态、药名、单敌名。菜单号每屏重看。brief 展开
简 轻量 #编号:牌名 仅在本段短屏代指相同牌面，不能用 # 下指令。brief 展开\n简 h0-2 指手牌槽0到2。c0~2 指连续相同的可选牌，仍选单个下标。附同沿用本行附魔名
续 f c2 picked@0 战斗牌组或弃牌单选入手后打敌0，f 1 find:打击+@0?cost=1 只打唯一新增牌。known 查本局基础牌文
验 f p6 单喝药水菜单6，f p6 1 喝完打1。X费末牌可接 e 或领奖，中途 X 费要写 ?e=数。e?loss=3 核对感染、灼伤面值
奖 f g potion relic card 按需领。上屏只余药且要拿用 f c2 potion next。火堆升级后选路 f c2 next map:2:3:RestSite smith
续 f 1 3 e 首屏菜单，容许末尾抽牌和计数变化。f 1 k2 3 弹窗选原手牌槽2。f 1 g card 仅胜利后领金币开卡奖
验 f 1 3?e=1,b=5 e 核对当前值。e! 放弃已知余牌，抽牌或选牌后不可用。严格预测用 chain
停 chain 2 end! 明确放弃已知余牌和费用。新动作、异常或可见致死时停。普通 end 仍严格。batch 为战斗别名
计 chain dec=t0.*Presence 1 3 每步预期减一，归零前停。chain 1 3~1/哇啾 核对第二步前箭与完整旋律
验 chain 1 3?h2.cost=0 核对首屏手牌槽2现在0费。?rng=4 许可另有一次4伤落在任一存活敌人，不能致死
连 chain 4 7?e=1,b=5 end · 首帧菜单号，? 后检查行动前 e/b/hp/stars/t0/s0（费用/盾/血/星星/敌0血/敌0盾）
验 chain 4 7?out=1,t0.Weak=off · 上张离手后费用、状态消失。resources 看公开面板，预期全文放在下一动作之后，如 chain 4 7 {"clocks":[]}
简写 p.*shell=4 按当前唯一状态ID末词绑定。新加状态用完整ID
球 chain 1 3?orb=冰霜:2:5 · 只允许上一步向空槽追加一个球，按名称或ID:被动:激发核对
奖 chain gold potion relic card · 两份金币 chain gold gold card · chain 1 next map:3:4 · chain open take next · chain c2 c0 confirm
选 c 编号取首屏，只有计划好选哪几张并确认时才写末尾 confirm。中断按新屏重看，不重发。
图 空奖励页 next 接预选地图时自动复核，建议写明类型 map:3:4:RestSite。换幕或换首领时停下。
店 chain leave next map:3:4:RestSite · 仅在决定离店后使用，路线未定则省略 map。买卖单发。
战 多敌群攻后再指定单体目标，需在群攻后的第一步写齐各敌预计剩血，否则停下复核。
附 end >> piles 或 chain 1 3 >> power | relic 0 | potion 1。只在完成后附查，不能追加动作
续 仅启动器显式开启 -AllowTacticalReload 后，战斗内 sl 原因及改法 可重打当前房间并自动记一次。mark sl 仅记录\n查 look card h0 h2 | piles | relics · seq 4 7 仍仅限普通打防。quit 只退控制台。
文 界面=可见标签，牌面=游戏格式化。目标预览另列，detail 可核对模板和原始字段。
物 card p1 r0 查看药槽 1 与遗物 0 的游戏提示，药槽按原编号。
收 --loop 输出未齐时单独发 . 回车，只回 ·，等前一条的 §。不查游戏，不代表游戏就绪。
读 --reward-text 普通卡奖直接列牌文，最多五张。复杂选择仍看菜单并用 card c0 c1 查。"""
HELP_TOPICS = {
    "": "按菜单号或 end。f 1 3 e 连打，f c2 单选，card c2 查牌。look card h0 | piles 合查。brief 展开，map 连线，map full 原图，known 牌文。help f / pick / reward / all",
    "f": "f 1 3 e 用首屏菜单，插牌后核实原牌再续打。f 1 3?e=2,b=8 核对费用和盾。X 作末牌，前有动作写 ?e=正数，X=0 单发。f 1 e! 仅放弃已知余牌与费用，抽牌、用药、选牌后不用。f p6 单喝菜单6，f p6 1 喝完打1。面板按钮单发，resources 查说明。pending 已发齐也看新屏，勿重发。",
    "pick": "f c2 单选，裸 c2 查牌。f 1 k2 3 选走原槽2。f c2 h0@1 选走后打候选0。全手单选留位 f c2 stay2@0 或 f c2 stay0。明确新增一个关键词用 f c2+关键词ID stay2@0。战斗牌组或弃牌单选入手用 f c2 picked@0。来源不明、变化先单选看新屏。多选 f c2 c4 ok，自动提交省略 ok。",
    "reward": "f 1 g card 击杀后领金开卡奖。f g potion relic card 按存在的项目领取。上屏只余一瓶药，有空槽且要拿用 f c2 potion next。没有其他奖励或火堆升级用 f c2 next，可接 map:3:4:RestSite smith。其他弹窗单发。商店离开用 f leave next。事件选项单发。",
}


def help_topic(topic):
    if topic == "all":
        print(HELP, HELP_TOPICS["pick"], sep="\n")
    else:
        print(HELP_TOPICS.get(topic, HELP_TOPICS[""]))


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


def read_alias(query):
    """A read-only equipment shorthand. Never translate a number into an action."""
    words = query.split()
    prefix = {"relic": "r", "potion": "p"}.get(words[0]) if words else None
    if prefix and len(words) > 1 and all(re.fullmatch(prefix + r"?[0-9]{1,6}", w) for w in words[1:]):
        return "card " + " ".join(prefix + w.removeprefix(prefix) for w in words[1:])
    return query


def follow_queries(tail):
    """Expand a single optional look wrapper, then whitelist the whole suffix before submitting."""
    queries = []
    for raw in tail.split("|"):
        query = read_alias(raw.strip().removeprefix("look ").strip())
        if re.fullmatch(r"r[0-9]{1,6}", query):
            query = "card " + query
        if not re.fullmatch(
                r"(?:map(?: full)?|full|deck(?: all)?|known|relics|piles|resources|choices|event|power(?: [^>|]+)?"
                r"|card(?: (?:[hcdpra]|sr|sp)[0-9]{1,6})+)", query):
            raise NotSent(">> 后仅允许 1~8 项只读查询，查遗物用 >> card r0 r1")
        queries.append(query)
    if not 1 <= len(queries) <= 8:
        raise NotSent(">> 后仅允许 1~8 项只读查询")
    return queries


def pending_notice(status):
    match = re.fullmatch(r"已提交([1-9]\d*)/([1-9]\d*) pending(?: (.*))?", status or "")
    if match:
        done, size = int(match[1]), int(match[2])
        if done <= size:
            note = "已发齐" if done == size else f"余{size-done}步未发"
            reason = "" if not match[3] or match[3] == "decision_available" else " " + match[3]
            return f"已提交{done}/{size} pending{reason} · {note}，核对现场勿重发"


def ready_picker(previous, room, raw, status):
    """Reuse the compact layout, never the prior choices, for a ready combat picker."""
    return (room[1] == "CARD_SELECTION" and previous is not None
            and previous[1] in ("COMBAT", "CARD_SELECTION")
            and room[0] == previous[0] and room[2:] == previous[2:]
            and (raw.get("selection_context") or {}).get("in_combat") is True
            and (status == "pending"
                 or re.fullmatch(r"已提交(\d+)/\1 pending decision_available", status or "") is not None))


class CardNotes:
    """Remember consulted public faces, never store previews, tooltip text or decisions."""
    def __init__(self):
        self.hits = {}

    @staticmethod
    def face(card):
        if not card.get("id") or not card.get("name") or not card.get("description"):
            return None
        # Only regenerate a note if the current public base face still matches.
        keys = ("id", "name", "type", "upgraded", "cost", "star_cost", "costs_x", "star_costs_x",
                "target_type", "description", "stats", "keywords", "affliction", "enchantment", "runtime_specs")
        value = json.dumps([card.get(k) for k in keys], sort_keys=True)
        return hashlib.sha256(value.encode()).hexdigest()[:24]

    def hit(self, key):
        self.hits[key] = min(999, self.hits.pop(key, 0) + 1)
        if len(self.hits) > 64:
            del self.hits[next(iter(self.hits))]

    @staticmethod
    def equipment(raw):
        p = raw.get("player") or {}
        for i, item in enumerate(p.get("relics") or []):
            if item.get("id"):
                yield "r" + str(i), item, hashlib.sha256(("r:" + item["id"]).encode()).hexdigest()[:24]
        for who, unit in enumerate([p, *(raw.get("enemies") or [])], -1):
            for i, item in enumerate(unit.get("powers") or []):
                if item.get("id"):
                    yield f"power.{who}.{i}", item, hashlib.sha256(("p:" + item["id"]).encode()).hexdigest()[:24]

    def frequent(self, raw, minimum):
        ranking = {key: (min(count, 6), i) for i,(key,count) in enumerate(self.hits.items())}
        items = [x for x in self.equipment(raw) if self.hits.get(x[2], 0) >= minimum]
        return sorted(items, key=lambda x: ranking[x[2]], reverse=True)[:2]

    def lookup(self, raw, minimum=1):
        tags = [x[0] for x in self.frequent(raw, minimum)]
        commands = ["power"] if any(t.startswith("power.") for t in tags) else []
        relics = [t for t in tags if t.startswith("r")]
        if relics:
            commands.append("card " + " ".join(relics))
        return " | ".join(commands)

    def remember(self, view, query):
        words = query.split()
        if not words or words[0] not in ("card", "detail", "power"):
            return
        f = view["frame"]
        raw = f.get("raw") or {}
        if words[0] == "power" or any(w.startswith("r") for w in words[1:]):
            for token, obj, key in self.equipment(raw):
                tip = brief.native_text(view,token,obj)
                if token.startswith("power."):
                    if words[0] != "power" or (words[1:] and not any(
                            w in tip or w in obj["id"] or w in brief.g.label(obj) for w in words[1:])):
                        continue
                elif token not in words[1:]:
                    continue
                if tip:
                    self.hit(key)
        pools = dict(h=raw.get("hand"), d=(raw.get("player") or {}).get("deck"),
                     c=raw.get("cards") if f["screen"] == "CARD_SELECTION" else None)
        for word in words[1:]:
            if not re.fullmatch(r"[hdc]\d{1,6}", word):
                continue
            cards = pools[word[0]] or []
            slot = int(word[1:])
            if slot < len(cards) and (key := self.face(cards[slot])):
                self.hit(key)

    def restore(self, data):
        if isinstance(data, dict):
            self.hits = {k: v for k, v in list(data.items())[-64:]
                         if re.fullmatch("[0-9a-f]{24}", k) and type(v) is int and 1 <= v <= 999}

    def show(self, view, *, handoff=False):
        r = view["frame"].get("raw") or {}
        faces = {}
        for card in (r.get("player") or {}).get("deck") or []:
            key = self.face(card)
            if key in self.hits and (not handoff or self.hits[key] >= 2):
                faces[key] = card
        lines = []
        order = [key for key in reversed(self.hits) if key in faces]
        for key in sorted(order, key=lambda k: min(self.hits[k], 6), reverse=True):
            card = faces[key]
            text, _ = brief.fill_numbers(brief.g.card_text(card), card)
            if not text or "{" in text or "}" in text or len(text) > 96:
                continue
            lines.append(f"{card['name']} {text}")
            if len(lines) >= (4 if handoff else 12):
                break
        for token, obj, _ in self.frequent(r, 2 if handoff else 1):
            tip = " ".join(brief.native_text(view,token,obj).split())
            if tip and len(tip) <= 96:
                lines.append(f"{token} {tip}")
        if lines:
            print("本局查过的基础牌文与提示，实战数值看当前预览")
            print(*lines, sep="\n")
        elif not handoff:
            print("本局暂无可复用的完整牌文")


class NotSent(ValueError):
    """Local validation failed before handing any action to the bridge."""


def submit(api, obs, stamp, command, hide=False, *, anchor=None):
    # A one-action f still binds the original stamped menu, never a partial plan.
    single = re.fullmatch(r"(?:flow|f) +([cp]?)([0-9]{1,6})", command)
    if single:
        if single[1] == "p":
            option = chains.potion_menu(obs, stamp, single[2])
            status = api.apply(obs, option)
            return api.get(ready=True), status
        elif not single[1]:
            command = single[2]
        else:
            frame = obs["frame"]
            r = frame.get("raw") or {}
            index = int(single[2])
            if frame["screen"] != "CARD_SELECTION" or index >= len(r.get("cards") or []):
                raise NotSent("c 只选当前候选，用 card c编号 查牌")
            card = r["cards"][index]
            if not card.get("id") or card.get("index", index) != index:
                raise NotSent("候选身份变化")
            if r.get("decision") == "card_reward":
                command = chains.one(frame, "select_card_reward", card_index=index)
            elif (r.get("decision") == "card_select" and r.get("max_select") == 1
                  and not r.get("selected_count") and not r.get("selected_indices")):
                command = f"card:{index}:{card['id']}"
            else:
                raise NotSent("多选请核对完整计划，单点用 card:编号:原名")
    # Both navigation spellings use the same validator for extended room steps.
    extended = (command.startswith("chain ") and obs["frame"]["screen"] != "COMBAT"
                and any(w in ("heal", "smith", "shop", "lift", "g", "ok") or w.startswith("card:")
                        or (w == "next" and command.startswith("chain c")) for w in command.split()[1:]))
    if command.startswith(FLOW_PREFIXES) or extended:
        try:
            import flow
        except ModuleNotFoundError as exc:
            raise ValueError("f 需要完整新版 client，检查 flow.py") from exc
        return flow.run(api, obs, stamp, command, hide, anchor)
    if command.startswith(("chain ", "batch ")):
        return chains.run(api, obs, stamp, command, hide)
    if not command.startswith("seq "):
        try:
            option = step.resolve(obs, stamp, command)
        except (ValueError, IndexError) as exc:
            raise NotSent(str(exc)) from exc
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


def reward_scene(obs):
    r = obs["frame"].get("raw") or {}
    ctx = r.get("context") or {}
    player = (r.get("player") or {}).get("id")
    if (chains.normal(obs) and player and type(ctx.get("act")) is int and type(ctx.get("floor")) is int
            and ctx.get("room_type") and not obs["control"].get("busy") and not obs["control"].get("counter_flashing")
            and not (obs.get("operation_timing") or {}).get("in_flight")):
        return (obs["control"]["session"], player, ctx["act"], ctx["floor"], ctx["room_type"], ctx.get("current_boss"))


def reward_snapshot(obs, remove=None):
    """Take the public reward list, ignoring only the index that shifts after a claim."""
    scene = reward_scene(obs)
    f = obs["frame"]
    r = f.get("raw") or {}
    items = r.get("rewards") or []
    if (not scene or f["screen"] != "REWARD" or r.get("decision") != "navigation"
            or r.get("blocked_potion") or not isinstance(items, list)):
        return None
    seen, left = set(), []
    for item in items:
        if not isinstance(item, dict):
            return None
        idx = item.get("index")
        if (type(idx) is not int or idx < 0 or idx in seen or not item.get("reward_type")
                or (item["reward_type"] in ("Potion","Relic") and
                    (not isinstance(item.get("description"),str) or not item["description"].strip()))
                or type(item.get("claimable")) is not bool):
            return None
        seen.add(idx)
        if idx != remove:
            left.append({k:v for k,v in item.items() if k != "index"})
    if remove is not None and remove not in seen:
        return None
    return scene, left


def reward_hint(items):
    if (len(items) == 1 and items[0].get("claimable") and items[0].get("reward_type") == "Potion"
            and isinstance(items[0].get("description"), str) and items[0]["description"].strip()):
        print("上屏余药", " ".join(items[0]["description"].split()), "· 确定要领可接 potion next")
    elif items:
        print("上屏余奖", "、".join(str(v.get("reward_type")) for v in items), "· 选完核对")


class LastAction:
    """Keep the actual last submission, including the last step of a chain."""
    def __init__(self, api, rewards=None):
        self.api = api
        self.last = None
        self.rewards = rewards

    def __getattr__(self, name):
        return getattr(self.api, name)

    def apply(self, obs, option):
        cmd = option["command"]
        if self.rewards is not None and cmd["action"] == "ui_claim_reward":
            self.rewards = reward_snapshot(obs, cmd["args"]["reward_index"])
        elif cmd["action"] not in ("select_card_reward", "skip_card_reward"):
            self.rewards = None
        self.last = (obs, cmd)
        return self.api.apply(obs, option)

    def before_chain_step(self, obs, option):
        # Both chain parsers call this before submission. A previous card screen
        # may reveal a *different* potion under the same menu index.
        action = option["command"]["action"]
        if self.last and action in ("ui_claim_reward", "ui_proceed_rewards"):
            last = self.last[1]["action"]
            if self.rewards is not None:
                current = reward_snapshot(obs)
                if (action == "ui_proceed_rewards" and last == "skip_card_reward" and current
                        and current[1] and not self.rewards[1] and current[0] == self.rewards[0]):
                    # Only explicit pass-card can reach this with a remaining
                    # card. Keep its full original state and menu checks.
                    chains.pass_card(self.last[0]["frame"], obs["frame"])
                else:
                    chains.require(self.rewards == current, "余奖或房间变化，单独核对")
            elif action == "ui_claim_reward" and last in ("select_card_reward", "skip_card_reward"):
                raise ValueError("未核实开卡奖前的余奖，单独核对")
        hook = getattr(self.api, "before_chain_step", None)
        if hook is not None:
            hook(obs, option)

    def reward_origin(self, after):
        if not self.last or after["frame"]["screen"] != "CARD_SELECTION":
            return
        before, cmd = self.last
        if (cmd["action"] != "ui_claim_reward" or not chains.advanced(before, after)
                or (after["frame"].get("raw") or {}).get("decision") != "card_reward"):
            return
        idx = (cmd.get("args") or {}).get("reward_index")
        if type(idx) is not int:
            return
        prior = reward_snapshot(before, idx)
        if (prior is not None and prior[0] == reward_scene(after)
                and any(x["index"] == idx and x["reward_type"] == "Card" and x["claimable"]
                        for x in before["frame"]["raw"]["rewards"])):
            return step.key(after), prior

    def selection_change(self, after):
        if not self.last:
            return
        before, cmd = self.last
        ctrl = after["control"]
        if (cmd["action"] != "select_cards" or not chains.advanced(before, after)
                or after["frame"]["screen"] != "COMBAT"
                or ctrl.get("retained_from") != before["control"]["revision"]
                or ctrl.get("combat") != before["control"].get("combat")):
            return
        idx = str(cmd.get("args", {}).get("indices"))
        old, new = before["frame"]["raw"].get("cards") or [], after["frame"]["raw"].get("hand") or []
        if not re.fullmatch(r"[0-9]{1,6}",idx) or int(idx) >= len(old) or len(old) != len(new):
            return
        a, b = old[int(idx)], new[int(idx)]
        prev, current = a.get("keywords") or [], b.get("keywords") or []
        if (a.get("id") == b.get("id") and current and current[:-1] == prev
                and isinstance(current[-1], str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}",current[-1])):
            return current[-1]

    def picker_origin(self, after):
        if self.last is None:
            return
        before, cmd = self.last
        if (before["frame"]["screen"] != "COMBAT" or cmd["action"] not in ("play_card", "use_potion", "panel_action")
                or not chains.advanced(before, after)):
            return
        if before["control"].get("combat") != after["control"].get("combat"):
            return
        if cmd["action"] == "panel_action" and not (before["control"].get("combat") and step.panel_index(before["frame"])):
            return
        origin = step.public_view(before)["frame"]["raw"]
        if chains.visible(origin):
            return origin, cmd["args"].get("card_index")


class Console:
    def __init__(self, api, hide=False, reward_text=False, *, lean=False):
        self.lean = lean and not hide
        self.short_count = 0
        self.api = api
        self.hide = hide
        self.reward_text = reward_text
        self.stamp = None
        self.room = None
        self.previous = None
        self.last_frame = None
        self.aliases = {}
        self.lean_count = 0
        self.pick_text = None
        self.pick_source = None
        self.reward_source = None
        self.notes = CardNotes()
        self.seen_keywords = set()
        self.auto = True

    def inspect(self, view, query):
        if self.lean and query == "map":
            print(brief.lineup(view) or "首领未知")
            return brief.map_details(view["frame"], short=True)
        if query == "known":
            return self.notes.show(view)
        if query == "help" or query.startswith("help "):
            return help_topic(query[4:].strip())
        if query in ("e", "e!", "end!"):
            print("未提交 · 单发结束用 end，e 和 e! 只写在战斗链末尾")
            return
        brief.inspect(view, query)
        if not self.hide:
            self.notes.remember(view, query)

    def advance(self, obs, previous=None, status="completed"):
        """Only interactive, post-action navigation. Never retry or cross a relay boundary."""
        used = set()
        for _ in range(3):
            if previous is not None:
                before, command = previous
                if (before["frame"]["screen"] in ("MAP", "COMBAT") or not chains.advanced(before, obs)
                        or command["action"] in ("throw_at_merchant", "discard_potion", "use_potion")):
                    break
            item = chains.no_choice(obs)
            if item is None or obs["frame"]["screen"] in used:
                break
            token, label = item
            if status != "completed" and not (previous and status == "pending" and
                    chains.pending_map(before, obs, {"command": command}, token)):
                break
            used.add(obs["frame"]["screen"])
            option = obs["frame"]["options"][0]
            check = getattr(self.api, "before_chain_step", None)
            if check is not None:
                try:
                    check(obs, option)
                except (RuntimeError, ValueError) as exc:
                    print("自动推进停止 ·", exc)
                    break
            previous = obs, option["command"]
            status = self.api.apply(dict(obs, _automatic=True), option)
            print("自动", label, status)
            obs = self.api.get(ready=True)
            if token.startswith("map:"):
                break
        return obs, status

    def interact(self, command):
        """TTY only. A rejected local choice may refresh, never retry."""
        if command in ("auto on", "auto off"):
            self.auto = command == "auto on"
            print("自动推进", command[5:])
            return
        try:
            self.handle(command, interactive=True)
        except NotSent as exc:
            self.stamp = None
            print("未提交 ·", str(exc)[:150], "请按刷新后的菜单决定")
            self.handle("brief")

    def handle(self, command, explicit=None, *, defer_map=False, interactive=False):
        if command == "help" or command.startswith("help "):
            help_topic(command[4:].strip())
            return
        if explicit is None and command.startswith("brief >> "):
            command = "look brief | " + command[9:]
        if explicit is None and re.fullmatch(r"c[0-9]{1,6}", command):
            command = "card " + command  # lookup, never a selection
        if explicit is None and command.startswith(("relic ", "potion ", "look ")):
            command = ("look " + " | ".join(read_alias(q.strip()) for q in command[5:].split("|"))
                       if command.startswith("look ") else read_alias(command))
        follow = []
        head, sep, tail = command.partition(" >> ")
        # A literal separator in a card name wins. No suffix is ever sent as an action.
        named = sep and head.startswith(("card:", "play:"))
        if named:
            pieces = command.split(":", 2 if head.startswith("card:") else 3)
            field = "cards" if head.startswith("card:") else "hand"
            pool = ((self.last_frame or {}).get("raw") or {}).get(field) or []
            if explicit is not None or any(pieces[-1] in (c.get("name"), c.get("id")) for c in pool):
                named = False
        if sep and (named or head.isdecimal() or head == "end" or head.startswith(CHAIN_PREFIXES)):
            follow = follow_queries(tail)
            command = head
        read = getattr(self.api, "get_for_read", None)
        lookup = ""
        if not self.hide and callable(read) and (command == "known" or command.startswith("look ")):
            if "known" in [q.strip() for q in command.removeprefix("look ").split("|")]:
                lookup = self.notes.lookup((self.last_frame or {}).get("raw") or {})
        if lookup:
            obs = read("look " + command.removeprefix("look ") + " | " + lookup)
        elif not self.hide and callable(read) and (
                command == "power" or command.startswith(("look ", "card ", "detail ", "power "))):
            obs = read(command)
        else:
            obs = self.api.get(ready=True)
        view = step.public_view(obs, self.hide)
        stamp = step.key(obs)
        if self.reward_source and self.reward_source[0] != stamp:
            self.reward_source = None
        prior = self.previous
        self.previous = None
        status = None
        compact_result = False
        action = (command.isdecimal() or command == "end" or
                  command.startswith(CHAIN_PREFIXES + ("card:", "play:")))
        if interactive and command == "go":
            if self.stamp != stamp or not obs["control"]["ready"]:
                print("未提交 · 画面变化或未就绪")
            else:
                self.stamp = None
                obs, status = self.advance(obs)
                view, stamp = step.public_view(obs, self.hide), step.key(obs)
        elif action:
            seen = explicit if explicit is not None else self.stamp
            self.stamp = None
            if seen is None or seen != stamp or not obs["control"]["ready"]:
                reason = ("缺少 stamp" if seen is None else "未就绪" if not obs["control"]["ready"]
                          else "指定 stamp 已失效" if explicit is not None
                          else changed_fields(self.last_frame, view["frame"]))
                print("未提交 ·", reason)
            else:
                try:
                    trace = LastAction(self.api, self.reward_source[1] if self.reward_source else None)
                    source = self.pick_source if self.pick_source and self.pick_source[0] == stamp else None
                    obs, status = submit(trace, obs, seen, command, self.hide,
                                         anchor=source[1] if source else None)
                    # Format only. Preserve pending/partial receipts and all current choices.
                    compact_result = (not self.hide and trace.last and chains.advanced(trace.last[0], obs)
                                      and ((status == "pending" and trace.last[1]["action"] == "panel_action"
                                            and step.panel_index(obs["frame"]) is not None)
                                           or re.match(r"已提交[1-9]\d*/\d+ 停在 ", status or "")))
                    self.pick_source = None
                    self.reward_source = trace.reward_origin(obs) if status == "completed" else None
                    if not self.hide and (word := trace.selection_change(obs)) and word not in self.seen_keywords:
                        self.seen_keywords.add(word)
                        print(f"所选牌新增关键词 {word}。确认同效果才用 c槽+{word} 接 stay槽")
                    if (not self.hide and obs["frame"]["screen"] == "CARD_SELECTION"
                            and ((obs["frame"].get("raw") or {}).get("selection_context") or {}).get("in_combat")):
                        if origin := trace.picker_origin(obs):
                            self.pick_source = (step.key(obs), origin)
                except (OSError, RuntimeError, ValueError, IndexError, KeyError, TypeError) as exc:
                    if not command.startswith(CHAIN_PREFIXES) or explicit is not None:
                        raise
                    # Never retry, even if the last action timed out after submission.
                    obs = self.api.get(ready=True)
                    ctrl = obs["control"]
                    if (trace.last is None and isinstance(exc, ValueError) and chains.normal(obs)
                            and not ctrl.get("busy") and not ctrl.get("counter_flashing")
                            and not (obs.get("operation_timing") or {}).get("in_flight")
                            and ctrl.get("combat") == view["control"].get("combat") and step.key(obs) == seen):
                        self.stamp, self.previous = seen, prior
                        print("未提交 ·", str(exc)[:160], "画面未变，brief 展开")
                        return
                    print(type(exc).__name__, str(exc)[:160])
                    status = "已重新观察"
                if (interactive and self.auto and not self.hide and trace.last
                        and status in ("completed", "pending")):
                    obs, status = self.advance(obs, trace.last, status)
                if stop := settled_stop(status):
                    print(stop[1], stop[2] or "结算变化", "勿重发")
                elif notice := pending_notice(status):
                    print(notice)
                elif status != "completed":
                    print(status, "核对当前画面，勿重发")
                view = step.public_view(obs, self.hide)
                partial = re.match(r"已提交([1-9]\d*)/(\d+) (?:停在 |战斗结算变化)", status or "")
                if (partial and int(partial[1]) < int(partial[2]) and chains.normal(view)
                        and view["frame"]["screen"] == "COMBAT"
                        and any(o["command"]["action"] == "play_card" for o in view["frame"]["options"])):
                    print("仍可出牌，按新菜单重算剩费和来伤再决定是否 end")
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
                    if query == "brief":
                        brief.overview(view)
                    else:
                        self.inspect(view, query)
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
                 and (not raw.get("combat_panels") or step.panel_index(frame) is not None)
                 and (status == "completed" or bool(settled_stop(status))
                      or (compact_result and self.room == room and view["control"].get("combat")
                          and frame["screen"] == "COMBAT" and chains.visible(raw))
                      or ready_picker(self.room, room, raw, status)))
        same_act = (self.room and room[0] == self.room[0] and room[2] == self.room[2]
                    and boss == self.room[-1])
        show_boss = (not dense or not same_act or "?" in boss or frame["screen"] == "MAP"
                     or (ctx.get("act") == 3 and (frame["screen"] in ("SHOP", "REST", "EVENT")
                                                  or raw.get("decision") == "card_reward"))
                     or (frame["screen"] == "COMBAT" and room != self.room))
        same_turn = (dense and room == self.room and frame["screen"] == "COMBAT" and prior is not None
                     and ctx.get("round") is not None and ctx["round"] == (prior.get("context") or {}).get("round")
                     and command.split()[-1].partition("?")[0] not in ("end", "end!", "e", "e!"))
        # A combat picker can interrupt a turn. Reuse the last combat state only
        # after an exact session, room, turn and unit match. Always rebuild its menu.
        picker = frame["screen"] == "CARD_SELECTION"
        active_pick = picker and (raw.get("selection_context") or {}).get("in_combat") is True
        stable = (self.lean and dense and self.room and self.last_frame and room[0]==self.room[0]
                  and room[2:]==self.room[2:] and self.lean_count < 5)
        prior_raw = (self.last_frame or {}).get("raw") or {}
        if (stable and frame["screen"] == "COMBAT" and self.room[1] == "CARD_SELECTION"
                and (prior_raw.get("selection_context") or {}).get("in_combat") is True
                and prior and ctx.get("round") is not None
                and ctx["round"] == (prior.get("context") or {}).get("round") and status == "completed"
                and brief.can_shorten(prior, raw) and "?" not in boss):
            same_turn, show_boss = True, False
        small = (self.lean and same_turn and not show_boss and status == "completed"
                 and brief.can_shorten(prior, raw))
        # At the turn boundary keep HP, intent and new menus, refresh special
        # resources, and compare each unit's full power list to the last frame.
        refresh = (stable and not same_turn and not show_boss and status == "completed"
                   and frame["screen"]=="COMBAT" and prior and ctx.get("round") is not None
                   and type((prior.get("context") or {}).get("round")) is int
                   and ctx["round"] == prior["context"]["round"]+1
                   and brief.can_shorten(prior, raw))
        if refresh:
            small = same_turn = True
        if small and self.short_count >= 4:
            small = same_turn = False  # periodic full refresh even on a very long turn
        self.short_count = self.short_count + 1 if small else 0
        self.lean_count = self.lean_count + 1 if stable else 0
        if not stable or not (active_pick or frame["screen"]=="COMBAT"):
            self.aliases.clear()
        repeat = (stable and picker and room == self.room and status == "completed"
                  and raw.get("selection_context") and raw["selection_context"] == prior_raw.get("selection_context")
                  and raw.get("cards") == prior_raw.get("cards") and view.get("card_text") == self.pick_text
                  and raw.get("decision") == prior_raw.get("decision")
                  and all(raw.get(k)==prior_raw.get(k) for k in ("picker_prompt","enemies","context"))
                  and all(p.get(k)==(prior_raw.get("player") or {}).get(k) for k in ("block","powers")))
        self.pick_text = view.get("card_text") if picker else None
        reuse_drinks = (stable and (active_pick or frame["screen"]=="COMBAT") and p.get("potions")
                        and p["potions"] == (prior_raw.get("player") or {}).get("potions")
                        and all(v.get("id") and type(v.get("index")) is int for v in p["potions"])
                        and (active_pick or len({v["index"] for v in p["potions"]}) == len(p["potions"])))
        if stable and active_pick and prior and ctx.get("round") is not None and ctx["round"] == (prior.get("context") or {}).get("round"):
            self.previous = prior
        brief.overview(view, show_boss, same_turn, dense=dense, previous=prior if same_turn else None,
                       reward_text=self.reward_text, lean=small, aliases=self.aliases if self.lean and dense else None,
                       reuse_drinks=reuse_drinks, repeat=repeat, refresh=refresh, defer_map=defer_map)
        if ready and frame["screen"] == "CARD_SELECTION":
            if self.reward_source and self.reward_source[0] == stamp:
                reward_hint(self.reward_source[1][1])
            src = raw.get("selection_context") or {}
            if (not repeat and src.get("source_zone") != "hand" and raw.get("min_select") == 1
                    and raw.get("max_select") == 1 and not raw.get("selected_count")):
                if self.pick_source and self.pick_source[0] == stamp and chains.pool_pick(raw):
                    print("确认唯一入手且目标相符才接 picked")
                elif src.get("purpose") in ("combat_choice", "transform"):
                    print("先选再看新屏，不接 picked")
        if ready and frame["screen"] == "COMBAT":
            self.previous = raw
        self.room = room
        self.stamp = stamp if obs["control"]["ready"] else None
        self.last_frame = frame if self.stamp else None
        if follow and status == "completed" and ready:
            lookup = self.notes.lookup(raw) if not self.hide and "known" in follow else ""
            if not self.hide and callable(read) and (lookup or any(q.split()[0] in ("power", "card") for q in follow)):
                # Never attach a tooltip from a later frame to an earlier decision.
                try:
                    extra = read("look " + " | ".join(follow + ([lookup] if lookup else [])))
                    if not chains.normal(extra) or step.key(extra) != self.stamp:
                        raise ValueError("附查画面变化")
                    view = step.public_view(extra)
                except (OSError, RuntimeError, ValueError, KeyError, TypeError):
                    self.stamp = self.previous = None
                    print("动作已完成，附查未核实。先 brief，勿重发")
                    return
            for q in follow:
                try:
                    self.inspect(view, q)
                except (ValueError, IndexError, KeyError, TypeError):
                    print("附查不可用", q, "动作已完成，勿重发")


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=HELP,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--hide-intents", action="store_true")
    cli.add_argument("--loop", action="store_true")
    cli.add_argument("--lean", action="store_true", help="省略未变状态，brief 展开")
    cli.add_argument("--reward-text", action="store_true", help="普通卡奖到达时同时显示牌文")
    cli.add_argument("--stamp")
    cli.add_argument("command", nargs="*")
    args = cli.parse_args()
    if args.loop and (args.command or args.stamp):
        cli.error("--loop 先展示当前画面，逐行输入命令")
    if args.command[:1] == ["help"]:
        help_topic(" ".join(args.command[1:]))
        return
    import play
    play.reward_text = args.reward_text and not args.hide_intents
    if args.loop:
        print("= 表示菜单号同手牌槽，4-6→0-2 逐一对应，药槽名[菜单→敌]，商店价格[购买号]，brief 展开")
        print("药同前、敌0表示沿用已知名称。菜单重看。c0~2表示连续相同候选，附同沿用本行附魔名。")
        print("条件连发 f 1 3 e、f 1 k2 3、f c2 picked@0。known 查已知牌文。严格用 chain 1 3 或 chain gold card。链尾 end! 明确放弃已知余牌和费用。严格链抽牌放最后。?h2.cost=0 核对首屏手牌2，?rng=4 核对额外4伤。中断勿重发。")
        print("输出未齐可单独发 . 收尾，等上条结束符。· 仅表示控制台已读到点号。")
    if args.loop and args.lean and not args.hide_intents:
        print("短屏沿用未变状态、药名和 #长牌名。菜单和目标看本屏，brief 展开。")
    console = Console(play, args.hide_intents, args.reward_text, lean=args.lean)
    command = " ".join(args.command) or "brief"
    while True:
        try:
            if args.loop and (command == "sl" or command.startswith("sl ")):
                import tactical
                fresh = tactical.restart(console, play, command[2:].strip())
                automatic = console.auto
                console = Console(play, args.hide_intents, args.reward_text, lean=args.lean)
                console.auto = automatic
                console.handle("brief")
                if console.stamp != step.key(fresh):
                    raise SystemExit("恢复后画面已变，停止并重新核对")
            else:
                if args.loop and args.stamp is None:
                    console.interact(command)
                else:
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
