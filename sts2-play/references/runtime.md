# 单人接入与存档

加入好友房或继续联机局请使用[联机游玩](coop.md)中的 Steam 入口。下文的隔离存档、端口、启动和停止命令仅用于单人局。

## 启动

从当前目录、技能上一级或环境变量 `STS2_PLAY_HOME` 定位完整工具包。读包根目录的 README.md，确认有 Start-Play.ps1、client 和 mods。单独安装技能时需要另备可用的工具包。先检查目标游戏版本、角色内部 ID 和模组依赖。新局用干净副本，已有 session.json 时先确认是否应续局。

在包根目录运行 `./Start-Play.ps1 -CheckOnly`，再根据 README.md 启动一次。保留启动终端，记下 client/pid.txt 的进程号。核对 client/trial.log 中的角色列表、实际进阶、种子和首个可操作画面。不要输出连接凭证。脚本限定标准单人 A10，支持可见窗口和无窗口运行。两种方式均由游戏引擎结算。

遇到额外按钮，先核对原生界面的解锁、就绪、目标、选择弹窗和结算时点。桥接有缺口时只改隔离副本。把可见资源、当前可用动作和实际目标写入观察与版本校验，调用模组自身的操作入口，保留行动队列与合法性校验。不要直接改资源、发奖励或调内部结算来代替点击。只对目标模组加载适配，其他角色不依赖该程序集。看不到按钮时检查加载、角色、解锁、是否处于玩家行动阶段及是否有待确认弹窗。

### 开局前核对模组版本

1. 每次新局先确认作者、分支和发布渠道。用户本地开发的模组使用指定本地构建，保护开发目录。续局保持原环境，用户点名历史版本时按指定版本准备。
2. 其他模组从原发布渠道核对最新正式发布。Steam 工坊按物品 ID 查询 GetPublishedFileDetails，将在线 hcontent_file 与对应游戏库 appworkshop_2868840.acf 中 WorkshopItemsInstalled 的 manifest 按字符串比较。本地 latest_manifest、文件时间和版本号都不能单独证明已更新。非工坊模组核对作者发布页及对应构建。
3. 不一致时通过原渠道更新并重新核验，同时检查必需依赖及游戏兼容性。旧模板只复用接入逻辑，不能把旧包带入新局。在线核对失败时尝试其他官方来源，仍无法确认或最新版无法加载时，说明具体阻塞，不默认回退旧版开局。
4. 将核实过的文件放入独立运行目录。对照源文件和副本的清单、DLL、PCK 等实际文件哈希，检查启动日志中加载的版本、重复加载和依赖错误，在当局记录里保留版本及发布标识。

## 核对本幕首领

桥接 0.2.1 起，`step.py` 和 `play.py` 显示「本幕首领」及交战中的首领。自写界面保留 `step.boss_line(view)`，其中 `view` 是过滤后的观察。进入第三幕、续局或地图重建后，在第一次选路前核对一次。

- `raw.context.bosses` 按挑战顺序给出本幕地图上的 `id`、`col`、`row`。地图页的 `raw.map.bosses` 与它一致，可分别对照 `map.boss` 和 `map.second_boss` 的坐标。单王幕只有一项。
- `raw.context.current_boss` 标记当前首领房间的遭遇。兼容字段 `context.boss.id` 只表示当前或下一位，不能用它判断全幕有几位首领。实战目标和意图仍看可见敌人。
- 标准 A10 三幕出现问号或只报一位，先重新观察稳定的地图，核对游戏地图上的两个图标。旧版只返回第一王，即使进了第二战也可能沿用旧值。检查实际加载的 DLL 和客户端是否一起更新。无法确认时保留未知，不从存档、种子或未公开的房间队列推断。

## 观察和发送

0.2.6 起，桥接可读取 BaseLib 单体目标规则。选择牌时看实际列出的 `play_card` 选项，`target_index=-1` 专指自己，非负数对应当前敌人列表。不能把缺省目标当作自己。出牌后核对状态究竟落在谁身上，尤其要区分状态持有者和后续效果覆盖的对象。未注册的目标、自定义多选和其他友军需要另行核实。

0.2.5 起，奖励页按当前按钮逐项列出。用 `reward_index` 对照 `raw.rewards[].index`，菜单号可能不同。跳过一组后再看剩下几组，别重复点仍显示的同一组。药槽满时先比较使用、弃置和放弃。只在确认不要其他奖励后选 `ui_proceed_rewards`。

桥接 0.2.4 的几个核对点

- 同时看能量和辉星。先读卡牌的 `costs_x`、`star_costs_x`，任一为真就把对应费用读作 X。即使数值是 0，也可能用完剩余能量。星尘的星费会随手里的辉星变化。商店的 `cost` 是售价，能量费用另见 `card_cost`。
- 战斗用 `raw.context.stars`、`raw.orb_capacity`、`raw.orbs` 和 `raw.pets` 核对额外资源。充能球按槽位顺序显示被动值和激发值，宠物栏仅列存活的奥斯提。旧版没有字段时不能据此当成零。
- 药槽满时先查奖励页当前的 `use_potion` 选项。果汁等允许战外使用的药水可以喝掉再领新的，喝完重新核对血量上限、空槽和待领奖励。不要把弃置当成使用。
- 选进战斗节点后可能直接进入 `CARD_SELECTION`。先处理开局换牌或其他选择，回到战斗再读手牌。切换中出现 `pending` 或局面版本变化时只刷新观察，确认动作是否生效后再决定下一步。
- 地图的 `marked` 表示有特殊情况。多选附魔时，先查界面允许选几张，首个菜单项可能是确认。扭曲锤子实测可以从零张开始逐张选择，第三张选满就直接退出。
- 火堆进化会经过 `BYRD_EVOLUTION` 动画页。等到原生继续按钮可用，确认卡牌和遗物均已替换再离开。动画中没选项时不要重复进化。

每局首步后和收尾检查新增的 `manual-trajectory.jsonl`。逐行核对 `observed_at <= time <= ack_at`，依次为同一可操作局面的首次观察、动作提交和返回时间，单位为 Unix 秒。重复读取保留首次观察，换会话或局面版本后重新计时。菜单 stamp 不能用作时间戳。临时文件 `.last-ready.json` 不打包。

另记上下文压缩、暂停、技术恢复和战术重打发生在哪两行之间。有起止时间时一起保留，无需记录对话内容。旧版缺时间时保留原轨迹，估计值单独存放。见[录前先查轨迹](replay.md#录前先查轨迹)。

在包根目录另开终端。第一次只读取状态。后续命令都在 client 目录执行。

~~~powershell
Set-Location client
python -X utf8 step.py
~~~

确认 ready 为 True。用刚刚显示的值替换下面的变量或示例，**每次只选一行**。带空格的单张选牌参数要完整加引号。单张选择可使用候选列表显示的全名或完整 ID，以当前选牌列表下标为准。

~~~powershell
python -X utf8 step.py $stamp $menuIndex
python -X utf8 step.py $stamp end
python -X utf8 step.py $stamp 'card:2:防御'
~~~

用 `python -X utf8 play.py` 查看当前详细局面和地图连线。追加 `deck` 看牌组、药水和遗物，`hand` 看当前手牌数值和逐目标预览，`piles` 看公开的牌堆构成。抽牌堆仅按公开信息使用。意图 damage 可能已经是总数，确认命中次数再算。

客户端过滤已识别的隐藏意图。遇到未识别的遮蔽机制，观察和操作命令每次都加 `--hide-intents`，直到确认恢复可见。不要用招式 ID、历史列表、日志或派生数值反推隐藏动作。

每次提交前重新检查 session、revision、当前公开局面和合法列表，任一变化都重新观察。只提交一个动作，输出后重新决策。menu[0] 可能是确认，menu[1] 才是 card[0]。检查实际 indices、费用、升级、附魔、目标、药水槽和选中数量。重复卡名不能代替具体实例。敌人死亡或抽牌后序号会变。不要把多个未验证的动作拼成命令。

- 新版 step.py 按手牌下标列出 `affliction`，并提示昏眩和魂缚。自写精简界面可逐行打印 `step.hand_effects(view)`，其中 view 是过滤后的观察。标记范围包括当前不可打的牌，是否可打仍查 options。不要把 affliction_amount 当成剩余出牌次数，也别把能力的 amount 当成所有内部计数。桥接缺少公开计数时，按已发生的命中或出牌逐次记，无法确定就保留不确定性。
- 卡面变量按名称匹配 stats，别把数值列表按出现顺序填回描述。比如先写获得拉伸再写抽牌，返回字段可能先列抽牌数。区分基础值、当前预览和实际变化。商店另分 card_cost（费用）与 cost（售价）。
- step.py 的精简界面会截断长事件或遗漏部分选项。以最新 frame.options 和实际效果为准。step.py 对选牌按 indices 显示名称，确认和跳过仍是独立操作。
- 桥接 0.2.3 的通用网格与战斗牌堆用 raw.selected_indices 标注已选牌在当前列表中的下标。达到上限后自动提交。未选满时，想提前结束就看 raw.can_confirm 和菜单中的 confirm_selection。允许选零张时，直接确认就是本次不选。单选仍按原方式提交。
- 卡牌奖励中，skip_card_reward 只代表原生跳过。其他可用按钮各有 choose_reward_alternative 动作，按 args.label 核对名称和 args.alternative_index 位置。献祭会消耗奖励，重掷后要重新观察候选牌。
- 多选每次用最新 options 中的 indices 对照 raw.cards。已选项消失后，菜单序号会移动，牌表也可能重排。重名时看升级、附魔和实例。每选一次核对已选项、剩余数量和确认条件。特殊按钮用语义、目标身份和本次 stamp 绑定，按钮消失时停止，不沿用旧序号。不要让连续命令自动采用中间未经检查的新 stamp。
- pending、超时、HTTP 409 或界面过渡时重新观察并对照轨迹，不自动重发。已进入目标战斗就沿用当前局面，单次请求超时不记作读档。若卡在无合法动作，先查 frame.reason、界面、游戏日志和进程。桥接缺功能时优先修复本次副本。
- 大批换牌后若停在 CARDS_VIEW、manual_or_unsupported_screen 且无选项，先确认是结果页还是仍待选牌。能正常关闭就关闭。确实卡死才按下文恢复，重连后检查同一房间、遗物、换牌前后牌组和剩余选项。选择已落盘就继续，不重复领取。仅当存档回到选择前才按原选择重做，记录哪些决定重复过、哪些信息已经看到。
- 多组奖励先核对剩余组数。跳过一组后若只剩离开，先核对界面和桥接是否把“已跳过”记在整个房间上，避免误丢余下奖励。二次选目标后核对目标状态和弹窗，区分重放再次询问与点击未生效。取消不等于成功指定目标。
- 有实时倒计时时先安排保命动作，长查询放在回合外。强制过回合后丢弃旧指令。转场、对白期间暂时没有合法动作时，先检查等待原因；敌人血量突变为极大值时核对其是否已退场或正在转阶段。

## 恢复与退出

先核对本局 session.json 和原生存档。下面的命令在 client 目录执行。仅在胜负结算后用 history 核实本局结果。

~~~powershell
$meta = Get-Content session.json -Raw | ConvertFrom-Json
$save = Join-Path $env:APPDATA "$($meta.profile)/default/1/modded/profile1/saves"
Test-Path -LiteralPath "$save/current_run.save"
Get-ChildItem -LiteralPath "$save/history" -Filter '*.run' -ErrorAction SilentlyContinue
~~~

确需恢复时，先记录原因、当前局面和 manual-trajectory.jsonl 的行号。执行 `New-Item -ItemType File stop-test`，等启动器确认本次进程退出。给停止标记、pid.txt 和各日志加唯一编号留档，保留原 session.json 和轨迹。回包根目录用 `./Start-Play.ps1 -ContinueIsolated -Headless` 续局，沿用原角色和模组。窗口模式去掉 -Headless。重新连接新进程，核对当前房间和上次选择，再用新 stamp 操作。没有原生存档或已结算时不能重开冒充续局。

胜负后继续处理尾声对话。GAME_OVER 也可能表示玩家暂不可用，不能单独作凭证。读取匹配种子的 .run JSON，核对 build_id、ascension、game_mode、win、was_abandoned、killed_by_encounter 和末层 player_stats。复盘用 map_point_history 中对应房间的 rooms[].model_id 和 turns_taken 核实。

保存匹配的战绩、手选轨迹、重打分界与简短复盘。完成后在 client 目录用 `New-Item stop-test -ItemType File` 通知启动脚本关闭，等会话退出并检查对应 PID。用户指定保留实例或只暂停时按其要求处理。
