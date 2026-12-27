# STS2 联机游玩接口 0.4.2

0.4.2 修复大牌组选牌只返回已加载卡位的问题。升级、删牌、变化、附魔和通用选牌按本机原生界面完整候选编号，仍需每步刷新自己的菜单。

适用 Windows、杀戮尖塔 2 v0.115.0。真人建房，Agent 可以用本地接口加入 Steam 好友房、选角和准备，进入游戏后只操作本机这一席。每个席位都需要独立的游戏客户端。桥接不创建虚拟玩家，也不控制队友的客户端。

本文的相对路径和命令都从 `coop/` 目录开始。在工具包根目录打开 PowerShell 后，先执行 `Set-Location ./coop`。已附预编译模组，正常游玩不需要 .NET SDK。

## 使用

1. 先告诉同局玩家，Agent 会读取本机同步的队友手牌和状态。联机桥按不影响玩法的本地模组打包（`affects_gameplay: false`），只在 Agent 端将包内 `mods/Sts2CoopPlayer` 整个目录放到游戏的 `mods` 目录并启用。各端仍需匹配游戏版本和影响玩法的模组。单人测试包放在另一套运行目录，不要同时加载。无需向队友开放任何网络端口。
2. **只在 Agent 端**将 `--coop-bridge` 加到 Steam 的游戏启动选项，或为游戏进程设置 `STS2_COOP_ENABLE=1`。通过 Steam 正常启动游戏。这会使用游戏自己的联机档案和云同步，进房前核对存档与房间。不要运行单人启动器 `Start-Play.ps1`。桥接不会自动解锁、加速或创建隔离存档。
3. 启动游戏后可在主菜单使用接口。更新 DLL 后重启游戏生效。记下 Agent 端游戏 PID，日志可搜索 `[Sts2CoopPlayer]`。记录中的 PID 每次重开会变。接口默认只监听本机 18376，可在启动前用进程变量 `STS2_COOP_PORT` 指定其他独立端口。勿分享本机连接文件。使用 Python 3.10+，无第三方包。
4. 用 `Get-Process -Name SlayTheSpire2 | Select-Object Id, StartTime` 核对游戏进程。把 12345 换成本局 PID。多实例时根据启动时间和日志确认本机 Agent 的 PID。结束联机测试后移除临时启动选项，避免下次启动时再次开启接口。

## 常用操作

```powershell
python -X utf8 -B client/coop.py --pid 12345 brief
```

以下是两种互斥的提交示例。第一行适用于显示了快照和选项编号的界面，第二行适用于战斗。执行前按本次输出替换编号和出牌码。

```powershell
python -X utf8 -B client/coop.py --pid 12345 act SESSION:REVISION choice-0
python -X utf8 -B client/coop.py --pid 12345 play a2b35c899cda 2:0 3 1:0 e
```

- 大厅每次先读 `brief`，再用 `act` 选当前编号。依次为 `open_multiplayer`、`open_friends`、核对名字后 `join_friend`、`select_character`、`ready`。读档房为 `ready_saved_run`。只调用当前可用的原版按钮，重名或无法确定房间时先核对。路线、事件、奖励、选牌也使用 `act`。不要复用旧编号。
- 战斗用 `brief` 取首行的 12 位出牌码。r、e、b、d 分别表示回合、能量、格挡、抽牌堆张数，零格挡省略。多段伤害显示总值和段数。手牌按原手牌从零编号，牌名后是费用，! 表示当前不可用。友方显示席位、血量、格挡、能量和当前能打的牌，已结束的队友省略手牌。需要具体说明、特殊目标、药水操作或核对牌堆时读 `show` 或 `--full show`。
- 示例表示原手牌 2 打敌人 0，出无目标牌 3，原手牌 1 打敌人 0，最后结束。给友方用 `3:@0`，特殊自选目标按提示用 `3:-1`。同一张牌只能指定一次，只有末尾明确写了 `e` 才提交结束回合。遇到抽牌、选牌、变费或需确认击杀等情况，可先只提交前半串，等新的简报。
- 出牌码限当前战斗、本机回合和原牌、目标实体，一次有效，30 秒过期，再读 `brief` 会替换旧码。提交前检查当前合法性，队友出牌或结束回合本身不会使指令失效。需要消耗 Tag Team 时明确加 `--spend-tag`。
- `play` 一次提交整串，随后返回新简报。提交之间不逐张轮询，也不主动打断游戏队列。`submitted` 是已提交，`partial` 是只提交了前几项。原版仍可取消排队的牌，结束回合是独立动作。若还在等待、超时或收到拒绝，先重新观察，禁止自动重发。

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

## 给游玩 Agent

- 核对 self_slot、network_role。team 是房间席位，队友同角色也按 slot 区分。player_slot 表示友方席位，target_index 表示当前敌人列表下标，二段选目标以 targets 为准。单步 act 只传当前选项 ID。
- 看 cooperation.windows 和 ally_setup。若本方大攻击还没出，队友有能打的痛击或夹击，先看目标身上的人工制品、当前易伤和队友费用。能靠现有伤害收掉就不要空等。可以先做不会影响配合的防守，再等几秒。队友手中有牌不能证明他准备出它。
- 本方能铺易伤、夹击或击倒，队友还有合适输出时，尽量先铺。ally_attacks 展示牌面基础值，不能当作实际伤害。可用 --full 复核多段、X 费和特殊效果。卡牌静态变量难以识别全部条件易伤、遗物、药水和模组效果。
- Tag Team 是绑定目标和施加者的额外出牌次数。施加者自己不消耗。别人的单攻命中该怪或打群攻会触发，随机目标攻击不触发。先看其他可用攻击，必要时换怪、先出技能或暂等。确认该由自己吃掉时才加 --spend-tag。服务端直接调用原版 TagTeamPower 判定。夹击、击倒是整回合倍率，不会被小攻击抢掉。personal_next 是个人效果，shared_free_sources 提醒留意合奏的共享免费次数。
- 不要和队友互等。队友结束回合、倒地、目标变化、已无法配合、超时都要重读。观察到行动队列忙或自己已结束回合时只等待。接到新的选牌界面先完成自己的选择。
- 地图、共享事件和宝箱分别读取 map_votes、event_votes、relic_votes。投票一次后等原版结算。其余奖励、休息和商店按本机可用选项处理。大厅异常弹窗、掉线重连、未支持的界面和模组额外按钮交给真人。遇到没有选项的异常界面先看 reason。

## 并发边界

本地协议 sts2-coop-player-v1。单步模式 GET /observation 后以同一 session 和 revision 单步 POST /arm、POST /action，后者携带 option_id、唯一 request_id 和可选 spend_tag。队友手牌、准备状态、投票、效果来源和战斗行动序号参与版本校验。游戏线程在派发前再次取状态。过时请求会被拒绝，不会沿用原来的手牌序号。pending 表示已提交、结算待确认，遇到超时、拒绝或上下文恢复都先观察，不自动重发。网络上尚未到达的队友操作无法提前锁定，最终顺序以原版结算为准。

批量模式 GET /observation?sequence=1 取得 control.sequence，用 POST /sequence 提交 offer、plays、request_id 和可选 spend_tag。操作间隔按整串计算。disarm 使未使用的出牌码失效。

## 构建和验收

安装 .NET 9 SDK 或包含目标框架的更新 SDK 后执行 `./Build.ps1 -GameDir $env:STS2_GAME_DIR -Test`。脚本只构建到包目录，不安装到游戏。tests/NativeProbe 使用独立进程中的本地游戏程序集和最小测试对象，检查本地席位、目标解析、额外出牌规则和操作门控。Python 测试使用模拟快照。测试不启动游戏，不连接任何正在运行的接口。

0.4.1 已在 Steam 双人 A10 局中作为客机从主菜单打到第三幕结算。实测包括加入好友房、以默认角色准备、地图与宝箱投票、给队友使用药水、整串出牌及倒地后恢复操作。选角切换、由 Agent 担任房主和断线重连仍待实测。QuickSL 1.9.2 已验证两个确认入口能挂接，实战未触发投票，尚未验证自动同意和重载的完整流程。可在构建后用 `dotnet tests/bin/Release/net9.0/NativeProbe.dll GAME_DIR QUICKSL_DLL` 对本地 QuickSL 额外检查两个确认入口。

**已知限制**　队友改变局面时，单步选牌、投票和药水操作可能返回 `stale_or_not_ready`。先重新观察并核对目标。本机倒地后会显示 `waiting_for_revive_or_team`，此时没有队友详情。长牌组升级时需核对候选列表是否完整。

### 双端复测项目

1. 房主为真人，Agent 为第二席。对照双方显示的手牌、能量、牌序和 ready。互换房主再验一次。
2. 保存快照，真人先出痛击。单步旧快照应被拒绝。批量出牌在原牌和目标仍合法时应正常入队，目标已死亡时不得转移到另一只怪。检查对友方用牌和药水的实际接收者。
3. 施加 Tag Team 后，对照群攻、其他目标和本人攻击。保护性拒绝不能消耗牌或费用。显式确认后两端应一致结算。
4. 交替先结束回合、先投路线、共享事件和争同一遗物。检查投票等待、跨幕、队友倒地与重连。两端日志若出现不同步，立即停手记录首个分歧。
