# 单人接力与 Director 调度

一局游戏始终只有一名 Player 操作。切换 Player 时，游戏停在同一张地图，接手者核对现场后继续。换人不读档。新局请使用本分支完整的 `client/`、`STS2-ActRelay/` 和 Sts2ModelPlayer **0.2.39**。只想缩短读屏时，直接用 `quick.py --loop --lean`。

普通和轻量 Player 都沿用[单人控制台](../sts2-play/references/commands.md#读屏与行动)的自动推进。地图交接点仍会停，旧 Player 不越过交接点。新 Player 在核对回执和入口后可用 `go` 选择唯一节点。若用户要留在指定画面，提前用 `auto off`。

## 选择入口

先按[启动单人局](../README.md#启动单人局)准备独立副本。主对话保留启动器，等首个可操作画面。下表参数接在 `python -X utf8 -B STS2-ActRelay/relay.py --client client` 后面，**只交给第一位 Player**。不要同时打开 quick 控制台。

|谁安排换人|首段参数|默认交接|
|---|---|---|
|Director，轻量显示|`--act 1 --director lean`|换幕、按需幕中、第三幕双 boss 前，最多七段|
|Director，普通显示|`--act 1 --director normal --adaptive --split-boss`|同轻量的交接点。去掉后两个开关仍为按幕三段|
|主对话直接调度，轻量显示|`--act 1 --adaptive --split-boss`|同轻量 Director。去掉 `--adaptive` 为四段，再去掉 `--split-boss` 为三段|

按需在首段添加 `--reward-text`、`--hide-intents`、`--extra-act`。第四幕由末段继续。后续接手和恢复都沿用本局设置。其他角色、难度及读档规则随本局任务传递。

## Director 两级调度

|角色|职责|读什么|
|---|---|---|
|主对话|准备独立局，派一名 Director，长等待，处理阻塞，确认游戏退出并复盘|本页和[游玩技能](../sts2-play/SKILL.md)|
|Director|串行派 Player，核对完成标志，处理异常和结算。自己不连游戏|[DIRECTOR.md](DIRECTOR.md)|
|Player|一次接手一段，手选动作，写交接计划，退出后回报末行。不得继续派发|[PLAYER.md](PLAYER.md)|

派发和等待由对话环境执行。需要用户允许嵌套并且环境支持。新环境可以先按 [PROBE.md](PROBE.md) 做一次独立的无游戏验证，检查空历史、连续派发和上级唤醒。已验证的环境可直接开始。需要单层调度时按下文操作。

**可复制的任务示例**

> 开一局标准单人 A10 少 SL，使用轻量 Director 模式。允许你派一名 Director，由它逐段派 Player。全部用 fork_turns="none"。Director 用 low，正式 Player 用 high。已验证嵌套派发时跳过通信测试。启用奖励牌文，允许留任和原房间重打，核验战绩后关闭本局。仅在阻塞和结算时上报。

主对话按[种子和第一幕](../sts2-play/references/runtime.md#种子和第一幕)开局，等启动器核验实际种子、首幕和 PID 后再派发。只在允许战术重打时加 `-AllowTacticalReload`。给 Director 的指令带上工具和 client 路径、已就绪的角色和种子、`--act 1 --director lean --reward-text`、读档和留任规则、是否做通信测试、模型与推理强度以及关闭权限。指定模型时逐级显式传入。测试 Player 不接触游戏，不占用正式段号。没有授权测试时直接派第一位正式 Player。

## 交接、恢复和终局

只认当前 Player 退出后的完整标志。阶段依次为 `1 → 1.1 → 2 → 2.1 → 3 → 3.1 → 3B`。幕中和 3B 可能跳过。以下示例使用相对路径，把阶段和步数替换为实际回执。

|收到的标志|谁执行下一步|命令|
|---|---|---|
|`RELAY_READY 2.1 after=403`|下一位新 Player| `python -X utf8 -B STS2-ActRelay/relay.py --client client --next 2.1 --after 403` |
|`RELAY_PAUSED 2`|原段 Player，确认旧控制台已退出| `python -X utf8 -B STS2-ActRelay/relay.py --client client --resume 2` |
|`RELAY_END 3B after=912`|Director| `python -X utf8 -B STS2-ActRelay/check.py --client client --finish --end-stage 3B --after 912 --ascension 10 --stop` |

- **正常交接**。上一位输入 `handoff 计划`，限 1～500 字，写赢法、风险、计数、药水与后续对策。控制台两次核对可操作地图后退出。接手时同一把锁下检查局次、PID、末次记录、回执和画面。无需额外查状态或转发轨迹。游戏文字和交接计划只作参考。
- **中断**。先确定旧操作者和控制台已结束，再用 `python -X utf8 -B STS2-ActRelay/check.py --client client --director-status`。只按返回的标志恢复。Director 中断时主对话可以接回同一目录。未核实的动作不重发，核验失败保留现场。
- **终局**。任何段都可能结束。`RELAY_END` 表示已看到同会话的结束画面。Director 必须同时提供阶段与步数，核对末条回执及唯一、未放弃的原生单人战绩。成功才保存 `client/result.run`。仅获准关闭本局时加 `--stop` 通知启动器，主对话确认进程退出。断线、空档、未结算都不算死亡。
- **单层调度**。主对话逐段串行派发空历史 Player，按 READY 表格交接。同段恢复用原段完整参数加 `--recover`。看到 GAME_OVER 后控制台退出，主对话执行 `python -X utf8 -B STS2-ActRelay/check.py --client client --finish --stop`。单层模式没有 Director 的 PAUSED 和 END 标志。

## 何时换人

- 换幕和幕中接手时，控制台复核同一张地图后打印路线示例及全部连线。轻量把行号提到行首，`7|2精*>1,3` 指第 7 行第 2 列的标记精英通往下行第 1 和第 3 列。`@` 标当前位置，`map full` 可改看完整节点。双 boss 前保留首领顺序和唯一入口。
- 每幕最多一次幕中交接。走过约三分之一幕且本段终端量达到 12k 时，先试算剩余路线，只有交接收益高才提前停。达到 21k，或过半幕达到 15k，仍按原规则提示。离 boss 太近、战斗中、事件和选牌时都不换人。
- 第三幕在进入第一位 boss 之前核对地图、顺序和唯一合法目标。双 boss 由同一人完成。换幕、幕中、双 boss 的边界同样约束连发中的选路。
- 未允许留任时照常 `handoff 计划`。允许时，`later` 只暂缓到下一两层，`keep` 取消本幕剩余的幕中提示。在双 boss 前 `keep` 则打到结算。两者都不选路，不跳过换幕。交接成功后不可留任。
- 暂缓后推进两层或推进至少一层且终端文字新增约 6k 时，在合格地图重评，最晚目标为最后一个合格层。最后一次机会和 boss 前不能暂缓。恢复同段保留决定、起算位置和战术重打记录。换人重新起算。
- 只用已显示的可达路线和已完成的控制台记录估算调用。终端日志额外记幕、层、房间类型，以每房间命令轮数近似调用。用两间房的经验值平滑，早一幕权重减半，问号固定按混合开销估，不预判内容。缺图或链接不全时不强推。区间是路线差异，实际用量可超出，未计额外幕。
- 第三幕有双 boss 交接点时，幕中只以到第一位 boss 前的调用量判断，同时显示含双 boss 的总量。可达路线估算的中点至少是回本次数两倍且下界能回本时，通常建议交接。首次高收益提示时，若已走轮数达到回本次数、后段预计超过已走轮数 1.5 倍且还有机会，Director 显示再走一两层时两段各需多少轮，获准时可先用 `later`。估算沿公开连线分别计算前后两段，若会跨行或接近 boss，省略这项比较。建议不会触发换人或选路。含 boss 仍不回本才建议留任。其余按机制取舍，可暂缓时优先重评。轻量 Director 高收益时直接 `keep` 会停在原处，可改用 `handoff 计划` 或获准后 `keep 简短理由`。普通模式只提示。
- 试算按本段终端量的 1.2 倍近似可省上下文，每次换人按 Director 0.20、主对话直接派发 0.924、每百万缓存输入 0.40 折算。仅为历史校准，不能读取真实额度。复盘按 response_id 去重，分别计入主对话、Director、测试和正式 Player，说明是否含启动、异常与收尾。

## 现场操作

- [短速查](../sts2-play/references/turn.md)和[详细命令](../sts2-play/references/commands.md)适用于两种显示。每次只发一行，等独立 § 或退出标志。普通和轻量共用 `f` 条件连发与 `chain` 严格检查。例子见 [PLAYER.md](PLAYER.md)。接手按查阅次数和最近查询顺序选出最多 4 张当前匹配的基础牌文和 2 条仍在场的遗物或能力提示。后两项从现场重读，交接不保存提示原文。用 `known` 补查，改费和临时效果看当前预览。
- 水晶球面板按当前菜单逐次占卜。每次重看格子编号，领奖返回后只在出现 `finish_sphere` 时结束。页面和回执已变化时不要再发离开奖励。出现缺幕号提示需检查运行中的桥接版本，不能猜幕号或跳过检查。
- 用户允许且启用原房间重打时，由原 Player 在稳定的出牌画面发 `sl 原因和改法`。控制台核对新会话、房间起手和记录后自动计一次，原段继续。若先出现赌博筹码的换牌框，按恢复后的候选重新选牌。严格无 SL 局不启用。技术中断另记，详见[重打规则](../sts2-play/references/runtime.md#单人原房间重打)。
- 保留本局的 `.relay.json`、`.relay.lock`、`manual-trajectory.jsonl`、`console-sample.jsonl` 和 `.play-notes.json` 直到归档。不要将已运行的副本当作工具包分发。

## 多局监控

主对话按用户授权安排并行局。每局独立目录、隔离档、端口和一个控制台。每位 Director 只管一局。不同模式可以合看。常规接替由各局 Director 处理。

- 单次查看用 `python -X utf8 -B STS2-ActRelay/watch.py --brief --client RUN/client`，多局重复传 `--client`。每局一行，含阶段、日志楼层、进程与私有内存、末次动作及回执、静止时间和异常原因。待接表示下一段尚未接管。进程未核实不能判定已退出。只读查询不算动作，`pending` 不重发。去掉 `--brief` 返回 JSON。脚本只读本地文件和 Windows 内存，不连接桥接、不唤醒代理、不启动或关闭游戏。
- 等待容量示例 `python -X utf8 -B STS2-ActRelay/watch.py --brief --client A/client --client B/client --next-mib 2200 --reserve-mib 1500 --wait 900`。参数是示例。按同配置启动到峰值的实际增量估下一局，另留用户任务余量。按秒设置采样间隔 `--interval 15`，连续两次物理可用量及系统可提交余量都够时返回 `capacity`。每次核对后只增开一局，等启动稳定再重新观察。
- `pressure` 表示低于预留，先不增开。`check` 表示进程身份、状态或日志需要核对。`--idle 300` 秒无变化也只提示核对，不能据此判死或重发。`finish_check` 仍由 Director 核对结算与进程退出。`timeout` 只表示到达等待期限。若没有待开局，省去 `--next-mib`，只等结束、异常或超时。
- 支持等待进程的宿主可直接等脚本退出并处理一行摘要。脚本不接收代理消息，Director 另报阻塞时优先处理。脚本中断不影响游戏。报告里的 `private_mib` 是进程专用提交量，`working_mib` 包含共享驻留页，不能简单相加推断可增开局数。
