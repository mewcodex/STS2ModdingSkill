# STS2 联机游玩接口 0.5.1

适用 Windows、杀戮尖塔 2 v0.115.0。真人建房，Agent 可以用本地接口加入 Steam 好友房、选角和准备，进入游戏后只操作本机这一席。每个席位都需要独立的游戏客户端。桥接不创建虚拟玩家，也不控制队友的客户端。

本文的相对路径和命令都从 `coop/` 目录开始。在工具包根目录打开 PowerShell 后，先执行 `Set-Location ./coop`。已附预编译模组，正常游玩不需要 .NET SDK。

## 使用

1. 先告诉同局玩家，Agent 会读取本机同步的队友手牌和状态。联机桥按不影响玩法的本地模组打包（`affects_gameplay: false`），只在 Agent 端将包内 `mods/Sts2CoopPlayer` 整个目录放到游戏的 `mods` 目录并启用。各端仍需匹配游戏版本和影响玩法的模组。单人测试包放在另一套运行目录，不要同时加载。无需向队友开放任何网络端口。
2. **只在 Agent 端**将 `--coop-bridge` 加到 Steam 的游戏启动选项，或为游戏进程设置 `STS2_COOP_ENABLE=1`。通过 Steam 正常启动游戏。这会使用游戏自己的联机档案和云同步，进房前核对存档与房间。不要运行单人启动器 `Start-Play.ps1`。桥接不会自动解锁、加速或创建隔离存档。
3. 启动游戏后可在主菜单使用接口。更新 DLL 后重启游戏生效。记下 Agent 端游戏 PID，日志可搜索 `[Sts2CoopPlayer]`。记录中的 PID 每次重开会变。接口默认只监听本机 18376，可在启动前用进程变量 `STS2_COOP_PORT` 指定其他独立端口。勿分享本机连接文件。使用 Python 3.10+，无第三方包。
4. 用 `Get-Process -Name SlayTheSpire2 | Select-Object Id, StartTime` 核对游戏进程。把 12345 换成本局 PID。多实例时根据启动时间和日志确认本机 Agent 的 PID。结束联机测试后移除临时启动选项，避免下次启动时再次开启接口。

## 常驻控制台

在 `coop/` 目录启动，替换 PID。保留同一终端，一行执行一个命令。使用普通面板时去掉 `--lean`，熟悉卡池时可去掉 `--reward-text`。两种面板的操作和核验相同。等独立的 `§` 行再作决定，输出未齐时单发 `.`，只回 `·`，不刷新。

~~~powershell
python -X utf8 -B client/coop.py --pid 12345 --loop --lean --reward-text
~~~

**先看房主和本机席位。** 用 `act 3` 执行当前的 `choice-3`。大厅依次打开多人、好友列表，核对房主显示名后加入，选角色、准备。房主重名时先确认。投票、药水、商店和弹窗也按当前菜单号单步提交。每次提交后自动取新菜单。

| 控制台输入 | 用法 |
| --- | --- |
| `card h0 c1 @0:2 p0 r1` | 在本屏查手牌、候选、友方席位 0 的第 2 号牌、药槽、遗物。只填当前存在的编号 |
| `team` / `map` / `deck` / `pile` | 配合提示、完整地图连线、本机牌组或牌堆计数。抽牌堆不显示未来顺序 |
| `pick 2` | 选择卡奖或选牌框里的 c2。多选时逐次看已选数量和确认菜单 |
| `play 2:0 3 1:@0 e` | 牌序确定时整串入队。原手牌 2 打敌 0，再打无目标牌 3、给席位 0 用牌 1，最后结束 |
| `f 2:0 3?b=8,e=1` | 逐步核验。先打原手牌 2，结算后仅在本机正好 8 盾、1 费时打原牌 3 |
| `wait vulnerable 0 4` | 等敌 0 易伤，最多轮询 4 秒。可换 `setup` 等配合、`spent` 等标记消失、`ally` 等指定友方结束。另有 `wait change` 和 `wait ready` |
| `brief` / `show` | 前者刷新当前画面和出牌码，后者只展开控制台已有的完整快照。查牌和地图也只读本屏 |
| `disarm` / `quit` | 前者撤销未用授权、关闭 QuickSL 自动同意并退出控制台，后者只退出。已提交的动作无法撤销 |

### 火堆愈合

火堆选项由原版按钮处理。选「愈合」后，按新画面的 `player_slot` 和血量核对目标，执行对应的 `act` 编号。三个数字容易混淆，席位标识队友，`target_index` 是本次候选序号，只有菜单行号用于 `act`。选好后等治疗和前进按钮结算。0.5.0 及更早的旧桥请直接点游戏中的愈合与目标。

### 商店同步

0.5.1 起，买牌、遗物、药水和删牌都由原版商店同步器通知全队。删牌或买入需要选牌的遗物时，先等原版弹窗，再逐项选牌。若队伍已经动身、出现超时或暂时还没扣钱，先刷新，核对金钱、牌组、库存和选牌框。不要直接重买。

旧联机桥只在本机处理商店购买。离开商店时画面可能正常，之后才报多人数据不同步。新版客户端连到旧桥时会阻止这四项操作，仍可开店、看牌和离店。在玩局请用游戏界面购买，等退回桌面后再更新联机桥。断线后从原好友房恢复存档，核对席位、金币、卡牌和 QuickSL 开关。

### 选择出牌方式

- **确定整串都要打**用 `play`。30 秒内使用本屏手牌和目标，队友出牌不一定使整串失效。原生队列会自行处理取消。回执 `submitted` 表示入队，`partial` 只提交了前缀。不要把入队当成已结算。
- **下一步要看结算**用 `f`。每张牌都按本机新菜单提交，核验这次回执、原牌实体和费用、敌人顺序、队友状态、夹标和意图。插入新牌后仍按首屏手牌编号，换牌、换目标、弹窗、待结算或过期就停。条件用 `?b=8,e=1,n=3` 指定格挡、能量、手牌数，`2:0?v=2` 要求敌 0 恰有两层易伤。没有填的数值不会自动推算。需要判断新抽牌时主动断开。
- 两者均从 0 编号，`2:0` 打敌人，`2:@0` 对友方，`2:-1` 仅用于显示的特殊目标。每张原牌只用一次。只有尾部写 `e` 才尝试结束，`f` 连发末尾若有新牌或仍能出牌会停下。看清手牌、药水和队友需求后可单独 `f e`。
- **耗标**先看 `team`。确定由自己消耗 Tag Team 时，在命令最后加 `--spend-tag`。`f` 只授权本屏第一击，后续遇标重新判断。`play` 对整串授权，争标时单发。任何中断先看返回的已提交数和新画面，不自动重发。队友手里有易伤牌只代表有配合机会。
- 同目录、同 PID 同时只运行一份控制台。常驻时不要另发单次 `brief`、`play` 或 `act`。战斗外的投票和选牌重新编号，旧快照可能被队友动作作废。

## 换幕交接

联机优先由一个 Player 打到底。需要交接时使用下面的联机流程，勿调用单人 relay、重打或关闭脚本。

1. 只在第二、三幕**第 0 层、自己还没投票**的入口地图考虑交接。控制台按本段已输出字符和已过幕均值，粗估再打一幕的文字量，达到 `--screen-budget`（默认 140000 字符）才提示。宿主应再核对真实剩余上下文、对局节奏和队友等待成本。字符数不含推理和宿主消息，不等于 token，也不会触发模型压缩。
2. 正常留任直接选路，无需确认。预计上下文不足且已获准换人时，输入 `handoff 冰球防守，友0先铺易伤，留虚弱药给第二场`。计划限 1～500 字。桥接复查入口后旧控制台退出，游戏和房间保持运行。不要在战斗、幕中、双 boss 之间切换。
3. 仅在旧 Player 已退出并返回完整的 `COOP_READY 2 after=012345abcdef` 后，由宿主把同一目录、PID、规则和回执交给一位新 Player。按实际幕号和标记执行下行。

~~~powershell
python -X utf8 -B client/coop.py --pid 12345 --loop --next 2 --after 012345abcdef
~~~

新控制台核对会话、队伍、席位、入口和可选坐标，继承显示模式，再展示计划、牌组和地图。回执一次有效。其他玩家可能已投票，按新画面判断。若房间已推进或断线，先核对实际状态，不凭旧计划提交。交接不自动派发，不更改 QuickSL 设置。交接凭据仅存在本地 `client/.coop-PID.json`，核验通过即删除。

## 单次命令

不使用常驻终端时可单次运行。下列操作按实际需求选择，替换 PID、快照、菜单号和一次性出牌码。

~~~powershell
python -X utf8 -B client/coop.py --pid 12345 brief
python -X utf8 -B client/coop.py --pid 12345 act SESSION:REVISION choice-0
python -X utf8 -B client/coop.py --pid 12345 play a2b35c899cda 2:0 3 1:0 e
~~~

战斗 `brief` 首行有 12 位出牌码，重复读取会换码。r、e、b、d 分别表示回合、能量、格挡、抽牌堆张数。手牌名后是费用，! 表示不可用。已结束的队友省略手牌。多段伤害显示总值和段数。单次模式的等待与详细观察见下文。

## QuickSL

```powershell
python -B client/coop.py --pid 12345 quicksl check
python -B client/coop.py --pid 12345 quicksl on
python -B client/coop.py --pid 12345 quicksl off
```

可选，需另外安装 QuickSL 和它的依赖。适配 QuickSL 1.9.2。`check` 检查并挂接两个确认入口，不改变开关。进入联机对局后用 `on` 为当前连接和队伍启用自动同意，仅处理别人发起的 QuickSL 请求，不主动发起 SL，不处理普通确认框。重连或人员变化后检查 `quicksl_auto`，需要时重新启用。`off` 或 `disarm` 关闭。暂停和交还操作时执行 `disarm`。

## 详细观察与单步操作

```powershell
python -B client/coop.py --pid 12345 show
python -B client/coop.py --pid 12345 --full show
python -B client/coop.py --pid 12345 wait ready --seconds 4
python -B client/coop.py --pid 12345 act SESSION:REVISION choice-2
```

`show` 以 JSON 展示本地手牌、敌人意图、队友简表、可执行选项和配合提示。`--full show` 另有队友牌面、自己牌组和遗物。没有队友抽牌顺序、未来随机数或账号 ID。客户端会向 `client/coop-trajectory.jsonl` 追加本地记录，可能包含大厅显示名和队友手牌。不要转发运行过的目录、轨迹、日志或连接文件。

```powershell
python -B client/coop.py --pid 12345 wait vulnerable --target 0 --seconds 4
python -B client/coop.py --pid 12345 wait setup --target 0 --seconds 4
python -B client/coop.py --pid 12345 wait spent --target 0 --seconds 4
python -B client/coop.py --pid 12345 wait ally --slot 1 --seconds 4
python -B client/coop.py --pid 12345 wait change --from-snapshot SESSION:REVISION --seconds 4
python -B client/coop.py --pid 12345 act SESSION:REVISION choice-3 --spend-tag
python -B client/coop.py --pid 12345 disarm
```

等待仅轮询，不提交动作。默认 4 秒，最长 30 秒，网络调用有自己的超时。setup 等待目标已易伤或出现对自己生效的配合标记。spent 查看该目标的 Tag Team 是否全部消失。ally 等指定队友不再处于可行动状态。change 等任何版本变化。目标序号从零开始，追踪时校验战斗内实体 ID。等待前可用 --from-snapshot 检查起点。等待返回后先检查 wait_result、ready 和新选项。主动让真人接管时停止发指令，执行 disarm 取消当前授权，已经提交的动作无法撤销。恢复时重新 show。

[给游玩 Agent 的配合与恢复说明](../sts2-play/references/coop.md)

## 并发边界

本地协议 sts2-coop-player-v1。单步模式 GET /observation 后以同一 session 和 revision 单步 POST /arm、POST /action，后者携带 option_id、唯一 request_id 和可选 spend_tag。队友手牌、准备状态、投票、效果来源和战斗行动序号参与版本校验。游戏线程在派发前再次取状态。过时请求会被拒绝，不会沿用原来的手牌序号。pending 表示已提交、结算待确认，遇到超时、拒绝或上下文恢复都先观察，不自动重发。网络上尚未到达的队友操作无法提前锁定，最终顺序以原版结算为准。

批量模式 GET /observation?sequence=1 取得 control.sequence，用 POST /sequence 提交 offer、plays、request_id 和可选 spend_tag。操作间隔按整串计算。disarm 使未使用的出牌码失效。

## 构建和验收

安装 .NET 9 SDK 或包含目标框架的更新 SDK 后执行 `./Build.ps1 -GameDir $env:STS2_GAME_DIR -Test`。脚本只构建到包目录，不安装到游戏。tests/NativeProbe 使用独立进程中的本地游戏程序集和最小测试对象，检查本地席位、目标解析、额外出牌规则和操作门控。Python 测试使用模拟快照。测试不启动游戏，不连接任何正在运行的接口。

0.5.1 的商店同步和火堆选人通过了离线检查，还需真人联机复测。0.5.0 的常驻控制台已用于 Steam 六人 A10，实测包括准备、断线重连、恢复原存档和重新启用 QuickSL 自动同意。旧版 0.4.1 已在 Steam 双人 A10 局中作为客机从主菜单打到第三幕结算。实测包括加入好友房、以默认角色准备、地图与宝箱投票、给队友使用药水、整串出牌及倒地后恢复操作。选角切换、由 Agent 担任房主和断线重连仍待实测。QuickSL 1.9.2 已验证两个确认入口能挂接，实战未触发投票，尚未验证自动同意和重载的完整流程。可在构建后用 `dotnet tests/bin/Release/net9.0/NativeProbe.dll GAME_DIR QUICKSL_DLL` 对本地 QuickSL 额外检查两个确认入口。

**已知限制**　队友改变局面时，单步选牌、投票和药水操作可能返回 `stale_or_not_ready`。先重新观察并核对目标。本机倒地后会显示 `waiting_for_revive_or_team`，此时没有队友详情。长牌组升级、删牌、变化、附魔按完整原生候选编号，每次操作后重新核对。

### 双端复测项目

商店优先复测客机买入、删牌确认与取消、队友同时投票离店。核对房主先收到对应商品的购买消息，再收到选牌结果，下一次状态校验的选择序号一致。复测火堆时核对愈合目标的席位和恢复量，检查取消后可重选、选中后能继续投票。

1. 房主为真人，Agent 为第二席。对照双方显示的手牌、能量、牌序和 ready。互换房主再验一次。
2. 保存快照，真人先出痛击。单步旧快照应被拒绝。批量出牌在原牌和目标仍合法时应正常入队，目标已死亡时不得转移到另一只怪。检查对友方用牌和药水的实际接收者。
3. 施加 Tag Team 后，对照群攻、其他目标和本人攻击。保护性拒绝不能消耗牌或费用。显式确认后两端应一致结算。
4. 交替先结束回合、先投路线、共享事件和争同一遗物。检查投票等待、跨幕、队友倒地与重连。两端日志若出现不同步，立即停手记录首个分歧。
5. 端到端核对 `f` 插牌、改费、队友施加夹标、换目标、选牌待定和未确认回执。换幕前核验旧控制台退出、新席位复核及队友先投票时的接手。
