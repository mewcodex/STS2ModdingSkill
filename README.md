# 杀戮尖塔 2 · Agent 游玩工具包

让能操作终端的 Agent 逐步选择路线、奖励和战斗动作，游戏负责结算。支持单人游玩和 Steam 好友联机。包内不含游戏、第三方角色、模型或自动决策程序。

[下载本分支 ZIP](https://github.com/mewcodex/STS2ModdingSkill/archive/refs/heads/sts2-play.zip) · [技能入口](sts2-play/SKILL.md) · [通用实战](sts2-play/references/general.md) · [模组上手](sts2-play/references/modded.md) · [操作和恢复](sts2-play/references/runtime.md)

| 玩法 | 入口 | 存档和规则 |
| --- | --- | --- |
| 单人 | 根目录的 `Start-Play.ps1` 和 `client/quick.py` | 独立存档，默认标准 A10、全解锁、随机新种子、少读档 |
| Steam 联机 | [联机安装与命令](coop/README.md) · [多人配合](sts2-play/references/coop.md) | 使用正常 Steam 客户端和联机存档，难度由房间决定，Agent 只操作本机席位 |

两种桥接均适配 Windows 版 **v0.115.0**。单人和联机的客户端、模组与启动方式各自独立，切勿混装。

**单人桥接 0.2.37** 配套客户端支持接手首屏地图、卡奖余药提示和[多局简报](STS2-ActRelay/README.md#多局监控)。战斗选牌后核实留位和目标，插牌后核实原牌。普通和轻量共用 `help pick`、`help f` 和 `help reward`。更新时一起替换 `mods/Sts2ModelPlayer/`、`client/` 和 `STS2-ActRelay/`，保留已有对局的独立副本。

单人可选用 `quick.py --loop --lean` 精简显示。长局可以让主对话直接[分段交接](STS2-ActRelay/README.md#选择入口)，也可以在允许嵌套派发时使用 [Director 两级调度](STS2-ActRelay/README.md#director-两级调度)。主对话持有启动器，Director 串行换人并核验原生战绩，Player 手选本段。全程只有一名操作者。

允许少 SL 的独立单人局可给启动器加 `-AllowTacticalReload`。在稳定的出牌画面输入 `sl 原因和改法`，原启动器只重启自己持有的进程。命令会核验当前房间的原生存档、起手与记录并自动记一次战术 SL。遇到赌博筹码等开场换牌，重打会回到尚未选择的手牌框，由游玩者重新选牌。[使用限制与故障处理](sts2-play/references/runtime.md#单人原房间重打)。严格无 SL 局不加此开关。

## 交给 Agent

将完整工具包解压到可写目录，打开该目录，让 Agent 读取本页及 `sts2-play/SKILL.md`。可以直接说「用这里的游玩技能，开一局静默猎手，A10 少 SL，打完复盘」。

技能列表里找不到时也能直接读文件。单人开局把[短速查](sts2-play/references/turn.md)放在手边，按当前问题查小节。例如在 `sts2-play` 目录运行 `python -X utf8 -B scripts/section.py general 残杀千足虫`，或用 `python -X utf8 -B scripts/section.py modded 流派间的配合` 查跨流派构筑。

在 Codex 中长期使用时，将 `sts2-play` 文件夹复制到个人技能目录。保留完整工具包，用 `STS2_PLAY_HOME` 指向包根目录，或直接在包根目录调用 `$sts2-play`。每局用一份干净副本。

## 加入好友房

例如「用这里的游玩技能加入好友的房间。我会告诉你房主显示名，你选铁甲战士，跟我一起打」。每个席位都需要能正常联机的游戏客户端。提前和队友说明 Agent 能看到本机同步的手牌。

在 Agent 端按[联机说明](coop/README.md)安装 `coop/mods/Sts2CoopPlayer`，通过 Steam 带 `--coop-bridge` 启动游戏。进入主菜单后在包根目录执行以下命令，把 12345 换成该实例的 PID。

~~~powershell
Get-Process -Name SlayTheSpire2 | Select-Object Id, StartTime
python -X utf8 -B coop/client/coop.py --pid 12345 brief
~~~

可以用接口打开好友列表、加入指定房间、选角和准备。战斗支持连续出牌，队友用自己的客户端操作。QuickSL 是可选项，自动同意默认关闭。

## 启动单人局

需要 Windows、PowerShell 7.4+、Python 3.10+ 和 Steam 版游戏 **v0.115.0**。预编译桥接已包含在包内。启动器自动查找 Steam 库，也可设置 `STS2_GAME_DIR` 或传入 `-GameDir`。需要能在 steamapps 下创建独立运行目录、硬链接和目录联接。

多次开局使单个游戏文件达到硬链接上限时，启动器会在 `STS2Play-Isolated/.links` 保存一份校验过 SHA-256 的副本，后续实例优先复用。首次达到上限时请给该文件预留一份额外空间。不要直接改写运行目录里的硬链接文件。

在包根目录用 PowerShell 运行。第一行只检查环境，第二行实际启动游戏。去掉 `-Headless` 可在窗口中运行。

~~~powershell
./Start-Play.ps1 -CheckOnly
./Start-Play.ps1 -Character SILENT -Headless
~~~

要玩模组角色，改用下面的启动命令。替换角色内部 ID 和各模组目录。每个目录应直接包含清单，目录名不能重复。只传入信任的模组和依赖，不要传整个游戏或创意工坊目录。

~~~powershell
./Start-Play.ps1 -Character CHARACTER_ID -ModDir @('./addons/dependency','./addons/character') -Headless
~~~

只加载桥接和显式指定的模组，使用独立存档。端口为本机回环地址的 18276。启动日志的 `Characters` 行列出已注册的角色。特殊按钮和自定义界面可能需要额外适配。

### 卡包（单人 0.2.19）

卡包页按包分组，`card c0 c3` 可跨包查牌。点进预览后，从 `c0` 重新编号，只展示当前预览的牌。每次按本屏的菜单号预览、取消或确认。开启 `--reward-text` 时，当前页不超过六张会直接展开牌文。

### 状态与营地（单人 0.2.18）

`power` 按需读取可见状态的游戏悬浮提示。可用 `power 易伤` 查名称或效果，编号区分自身和各个敌人。客户端核对所属单位、位置和状态 ID，提示缺失时保留计数。日常出牌不会附带这段文字。

营地通过原生按钮执行操作，让游戏更新后续选项。额外付费操作与离开按钮可以同时出现，按菜单编号选择。只要还有别的操作，连发 `next` 就会停下。

### 药水与遗物提示（单人 0.2.17）

`card p2 r0` 读取药槽 2 和遗物 0 的游戏悬浮提示，保留药槽编号、可用状态和遗物计数。未能读取时保留原有 ID 和公开数值。`预览=目标0,2` 表示这两个目标与无目标预览一致，其他目标另列。用 `detail` 检查未合并的字段。

模组可能保留其他模式的数值。已取得完整游戏文字时，普通查询省略基础变量和纯数字关键词 ID，仍显示预览。用 `detail` 核对基础字段，以实际结算为准。出牌后同一实例直接回手时，桥接会核对本次手动出牌的完成记录和队列状态。严格连发遇到手牌变化仍停下重看。

### 分行选牌（单人 0.2.16）

模组隐藏普通网格、按牌堆分行时，接口核对可见卡位和游戏原候选是否一一对应，并按界面顺序编号。`c0手·打击` 和 `c2抽·打击` 分别来自手牌和抽牌堆。候选顺序不代表抽牌顺序。用 `chain c1 c6` 选满两张时，中途若出现候选、来源或选中标记与预期不符，客户端会停下。未写 `confirm` 不会额外发确认命令。

### 游戏牌文与商人投掷（单人 0.2.15）

用 `card h0 c1 d2` 查牌时，标「界面」的文字直接来自当前可见卡牌标签，包含游戏显示的关键词、附魔效果和动态数值。标「牌面」的文字来自游戏的 `GetDescriptionForPile`，常见于牌组和没有显示节点的选牌列表。两者都只整理排版和图标。比如打击牌面是 6，敌人有易伤时，目标预览可以是 9。用 `detail h0` 同时核对原始模板、基础数值和目标预览。

单人客户端按需在同一次观察中请求 `/observation?card_text=h0,c1,d2`。返回的 `card_text` 按区域和槽位索引，独立于动作校验使用的 `frame`。`--reward-text` 会为至多五张的普通卡奖请求 `reward`。旧接口、隐藏意图或读取失败时仍显示模板及可确认的基础数值。

持有污浊药水时，商人可选且货架关闭才会出现「向商人投掷」。核对药槽后单步选择，离店连发遇到这个选择会停下。

### 二次选目标与商店换药（单人 0.2.14）

二次选择按当前战斗的存活敌人顺序列出合法目标。精简菜单显示候选号、对应战斗位、名称和血盾。部分目标不可选时，候选号和战斗位可以不同。输入当前行等号左边的菜单号。接口的 `choose_target.target_index` 仍索引本次 `raw.enemies`，其中的 `combat_index` 仅供对照。非敌方候选可能没有战斗位。

商店有买得起的药且药槽已满时，菜单列出可以丢弃的随身药水。先选「弃药」腾出位置，核对金币、库存和药槽，再选「购药」。弃药立即生效，不会自动购买。没有可丢弃的药水时不会强制替换。

### 换牌结果（单人 0.2.13）

潘多拉魔盒等换牌结果页显示本次得到的牌，输入 `card c0` 可查详情。等原生按钮可用，手选「关闭卡牌预览」返回事件。此页不会替你选牌、领取或继续事件。

### 愚者战斗资源（单人 0.2.12）

战斗时显示可用箭数与总槽数、本回合仍持有的旋律及种数。状态取自游戏的箭槽和旋律判定，清空旋律或回收箭后重新读取。手牌带射击标签且当前无箭时，单步客户端会提醒。提示不改变合法动作。自定义显示可调用 `g.fool_line(raw)`，旧版没有 `raw.fool` 时不推断为零。

### 单人战斗面板（0.2.11）

手牌即使标为「任意敌人」，模组也可能通过游戏的 `IsValidTarget` 允许选择自己。桥接在观察和提交时都检查目标，以当前菜单为准。单人出牌和面板动作中，`target_index=-1` 表示自己，非负编号指本帧可见的存活敌人。没有目标参数的按钮直接按一次，再等下一帧或选牌弹窗。

`raw.combat_panels` 显示适配器提供的公开资源条和按钮。已解锁但不可用的按钮仍显示，只有可执行的选项才进入 `panel_action` 菜单。零费时也检查这些选项。内置 No.7 适配器会在该模组加载后读取它的状态，并通过模组自己的行动队列使用美德。未加载时没有额外依赖。部分自定义动作无法写入游戏内置回放，复盘请保留手选轨迹。

其他模组可以在初始化时注册自己的读取函数。参见[面板接口](src/Game/CombatPanels.cs)和[可选适配器](src/Game/No7Panel.cs)。下例中 `FindVisiblePanel` 和 `ui` 的成员由接入者按自己的模组实现。编译引用单人桥接程序集即可调用注册方法。

~~~csharp
Sts2ModelPlayer.CombatPanels.Register("example.focus", (player, panel) =>
{
    var ui = FindVisiblePanel(player);
    if (ui == null) return;
    panel.Gauge("focus", "专注", ui.Current, ui.Maximum);
    if (ui.Unlocked)
        panel.Button("draw", "抽牌", ui.Description, ui.CanDraw, () => ui.TryDraw());
    if (ui.AimUnlocked)
        panel.TargetButton("aim", "瞄准", ui.AimDescription, ui.CanAim,
            unit => ui.IsValidTarget(unit), unit => ui.TryAim(unit));
});
~~~

读取函数在游戏线程反复运行，仅读取可见状态，不修改资源或调用随机效果。面板 ID 全局唯一，元素 ID 在面板内唯一。激活动作返回原生入口是否接受请求。桥接按当前选项和版本校验，接受后返回 `pending`，重新观察确认结果，不自动重发。自定义拖拽、多选和队友目标仍需接入相应原生选择界面。

### 无窗口图集精简（单人 0.2.11，可选）

默认保留原图。仅在不读取像素的文字局使用。窗口、截图、录屏或模组依赖图像像素时不启用。续局也要显式带上开关。

~~~powershell
./Start-Play.ps1 -Character CHARACTER_ID -ModDir @('./addons/dependency','./addons/character') -Headless -LiteAtlases
./Start-Play.ps1 -ContinueIsolated -Headless -LiteAtlases
~~~

启动时扫描独立实例的模组目录中受支持的 Godot PCK v3 索引。检查 `atlas`、`atlases`、`spritesheet`、`spritesheets`、`animations` 目录下的 PNG 导入记录，按实际挂载的 CTEX 头读取逻辑宽高。对至少 4,194,304 像素的合格纹理缓存透明占位图，保留逻辑尺寸。仅影响当前进程，不写入原包和存档。重复路径、无法核对、已加载的资源跳过。资源包组织方式不同，覆盖率也会不同。

在本次 `client/trial.log` 中查 `[LiteAtlases] cached X/Y sheets`。X 是实际缓存数，Y 是通过尺寸和导入检查的候选数。0/0 表示未命中。即使全部命中也仅覆盖符合条件的图集。

0.2.10 也调整了单人商店观测，直接从在售卡牌生成公开信息，省去对未填入动态变量的文本模板的重复格式化。购买下标、商店价格及卡牌费用分开保留。

## 单人操作和结束

保留启动终端。等 `client/trial.log` 出现 `Started ascension=10` 后，在包根目录另开终端。

~~~powershell
Set-Location client
python -X utf8 -B quick.py --loop
~~~

多局并行时，每局先复制一份干净的启动包，使用各自的 client、独立档和不同的 `-BridgePort`。例如第一局用 `-BridgePort 18277`，第二局用 `-BridgePort 18278`。续局自动读取该局原端口，旧档默认为 18276。可加 `-LowMemory`，仅为该游戏进程限制 .NET 可见的处理器数并提高内存回收倾向。续局如需该模式仍要传入。多开前检查可用内存，错峰启动，核对 PID 和种子。

陌生角色可用 `python -X utf8 -B quick.py --loop --reward-text`，普通卡奖会同时显示候选牌文。常驻控制台的上一条输出未齐时，单独发一行 `.` 可以收取余下输出。它只回复 `·`，不读取游戏。等到上条命令的独立 § 行再决策。

复制完整 client（含 `chains.py` 和 `flow.py`），等 § 后一次输入一行。普通和 `--lean` 共用[短速查](sts2-play/references/turn.md)和[条件连发](sts2-play/references/commands.md#条件连发)。

单人岔路会列出各入口到 boss 的路线示例，短屏只展开到第一处火堆。换幕、幕中接手首屏附详细路线，`map` 可再查连线，`map full` 展开原节点。选牌后重看新菜单。需要核对原手牌时用 `f 1 play:2:-:防御`，首屏手牌槽 2 与牌名、目标不符就整串不发。原房间重打遇到启动期暂时拒绝读取画面时会继续等，无需重发。

- `f 1 3 e` 按首屏菜单打两张后有条件结束。`f 1 k2 3` 跨手牌选择，`f c2 picked@0` 从战斗牌组或弃牌框单选入手后打敌 0。需要特定结算就写 `f 1 3?b=8`。未写的资源变化可能通过。逐项预测用 `chain`。每步重新观察、核验并单独记录，中断后核对已提交数，勿重发整链。
- `f 1 g card` 胜利后领金币开卡奖，`f c2 next` 选卡奖或火堆升级后尝试继续。单发结束用 `end`。链尾 `end!` 明确放弃已知余牌及费用。`end >> piles` 完成后附查牌堆。
- `brief` 展开，`choices` 核对选项，`card h0` 查手牌，`known` 复看查过的基础牌文。`note` 存短计划，`resume` 续看现场，`quit` 退出。旧版逐步入口 `python -X utf8 step.py` 仍保留。战绩核对后可离线运行 `python -X utf8 recap.py`。

单人桥接 0.2.9 支持读取 TheTide 的公开命令堆。战斗中 `step.py` 显示每份命令的效果，选牌时以当前弹窗里的说明和下标为准。命令堆顺序与候选顺序可能不同。

桥接 0.2.8 修复大牌组末尾候选缺失。升级、删牌、变化、附魔和通用选牌使用原生网格筛选、排序后的完整列表。第 36 张以后的牌也可用当前菜单的下标选择，重复牌按实例区分。多选时重新读取菜单，达到最少张数且界面允许提前结束时再用 `confirm_selection`。

桥接 0.2.7 支持 RitsuLib 注册的自定义单体目标，仍可不安装该库。手牌的 `targets` 列出本次可选的目标编号。状态保留原始 `amount`，并增加图标读数 `visible_amount`。两者不同时，客户端先显示图标读数，再用括号标出原值。请同时更新 DLL、清单和客户端。

桥接 0.2.6 支持 BaseLib 已注册的自定义单体目标（自己和可选敌人）。菜单的 `target_index=-1` 表示自己，其他非负编号指当前可见敌人。未装 BaseLib 也可启动。

桥接 0.2.5 在奖励页分别列出各组可选奖励和离开按钮，跳过一组后仍能查看其他组。战斗观察不再发送内部招式和历史，已知隐藏意图标记会在桥接端屏蔽意图。

桥接 0.2.4 补上了战斗中的充能球、奥斯提和 X 费显示。奖励页可以使用原生允许在战外喝的无目标药水，进化走原生火堆按钮。进战斗时可直接处理开局换牌，附魔也支持按界面逐张选择、提前确认或选满提交。升级时同时替换 DLL、清单与客户端。

桥接 0.2.3 支持通用选牌和战斗牌堆的逐张多选。看 `selected_indices` 和 `can_confirm`，选满会提交。想少选时，使用当前菜单中的 `confirm_selection`。奖励界面将跳过与其他按钮分开，例如佩尔之翼的献祭可通过 `choose_reward_alternative` 选择。

桥接 0.2.2 在地图的 `raw.map.rows` 和 `raw.choices` 中提供 `marked`。它与游戏地图上的任务图标一致。`step.py` 列出标记坐标，`play.py` 用星号标记。皮草大衣和其他地图任务可能共用此图标，不能单凭星号断定敌人只剩 1 点生命。

桥接 0.2.1 起会按地图顺序显示本幕首领。标准 A10 进入第三幕时应看到两位，进入战斗后还会标明当前首领。旧包请同时更新桥接 DLL、清单和客户端。详见[核对本幕首领](sts2-play/references/runtime.md#核对本幕首领)和[双王备战](sts2-play/references/general.md#三幕开图就按双王抓牌)。

每步核对 `ready`、`stamp` 和当前菜单。普通动作使用菜单号，结束回合用 `end`，单张选牌用输出中的 `card:下标:全名`。详见[操作和恢复](sts2-play/references/runtime.md)。

在 `client` 目录运行 `New-Item -ItemType File stop-test` 通知启动器关闭本次实例。启动器运行上限为 150 分钟。只在存在本局原生存档时续局，先归档停止标记，再从包根目录运行 `./Start-Play.ps1 -ContinueIsolated -Headless`。不要转发运行过的目录、连接凭证、存档或日志。

## 单人回放制作

客户端在 `client/manual-trajectory.jsonl` 记录首次观察、动作提交和返回时间。已有轨迹可以先在包根目录运行 `python -X utf8 sts2-play/scripts/check_replay.py client/manual-trajectory.jsonl`，检查时间缺失、待核实动作和可能的重打分界。详见[回放制作](sts2-play/references/replay.md)。视频重演需要另外准备渲染与采集环境，本包不含自动录屏器。

## 重新构建单人桥接

安装 .NET 9 SDK，设置 `STS2_GAME_DIR` 后从包根目录执行。只将本项目的 DLL 和清单放入包内的模组目录。

~~~powershell
dotnet build src -c Release
if ($LASTEXITCODE) { throw 'Build failed' }
Copy-Item src/bin/Release/net9.0/Sts2ModelPlayer.dll mods/Sts2ModelPlayer/
Copy-Item src/Sts2ModelPlayer.json mods/Sts2ModelPlayer/
~~~

[桥接源码](src) · [来源说明](NOTICE.md) · [许可](LICENSE)
