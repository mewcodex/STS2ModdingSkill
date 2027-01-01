# 单人高级选项与构建

命令都从[工具包根目录](../README.md#启动单人局)运行。

## 接入模组战斗面板

手牌即使标为「任意敌人」，模组也可能通过游戏的 `IsValidTarget` 允许选择自己。桥接在观察和提交时都检查目标，以当前菜单为准。单人出牌和面板动作中，`target_index=-1` 表示自己，非负编号指本帧可见的存活敌人。没有目标参数的按钮直接按一次，再等下一帧或选牌弹窗。

`raw.combat_panels` 显示适配器提供的公开资源条和按钮。已解锁但不可用的按钮仍显示，只有可执行的选项才进入 `panel_action` 菜单。零费时也检查这些选项。内置 No.7 适配器会在该模组加载后读取它的状态，并通过模组自己的行动队列使用美德。未加载时没有额外依赖。部分自定义动作无法写入游戏内置回放，复盘请保留手选轨迹。

其他模组可以在初始化时注册自己的读取函数。参见[面板接口](../src/Game/CombatPanels.cs)和[可选适配器](../src/Game/No7Panel.cs)。下例中 `FindVisiblePanel` 和 `ui` 的成员由接入者按自己的模组实现。编译引用单人桥接程序集即可调用注册方法。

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

## 无窗口图集精简

默认保留原图。仅在不读取像素的文字局使用。窗口、截图、录屏或模组依赖图像像素时不启用。续局也要显式带上开关。

~~~powershell
./Start-Play.ps1 -Character CHARACTER_ID -ModDir @('./addons/dependency','./addons/character') -Headless -LiteAtlases
./Start-Play.ps1 -ContinueIsolated -Headless -LiteAtlases
~~~

启动时扫描独立实例的模组目录中受支持的 Godot PCK v3 索引。检查 `atlas`、`atlases`、`spritesheet`、`spritesheets`、`animations` 目录下的 PNG 导入记录，按实际挂载的 CTEX 头读取逻辑宽高。对至少 4,194,304 像素的合格纹理缓存透明占位图，保留逻辑尺寸。仅影响当前进程，不写入原包和存档。重复路径、无法核对、已加载的资源跳过。资源包组织方式不同，覆盖率也会不同。

在本次 `client/trial.log` 中查 `[LiteAtlases] cached X/Y sheets`。X 是实际缓存数，Y 是通过尺寸和导入检查的候选数。0/0 表示未命中。即使全部命中也仅覆盖符合条件的图集。

## 多局与存储

多开时每局用干净副本、独立存档和不同的 `-BridgePort`，例如 18277 和 18278。默认端口为 18276，续局沿用原端口。错峰启动，先看[多局监控](../STS2-ActRelay/README.md#多局监控)。`-LowMemory` 仅降低该游戏进程可见的处理器数并提高内存回收倾向，续局仍需显式指定。

Steam 库所在分区需要支持硬链接和目录联接。单个资源达到硬链接上限后，启动器会在 `STS2Play-Isolated/.links` 保留一份校验过 SHA-256 的副本，后续实例可以共用。给首次复制留出空间，不直接写入已链接的游戏资源。

## 开局与自动推进

- 同种复现实验请固定游戏、角色、模组版本、配置和动作。开局记录在 `client/session.json`。见[种子和第一幕](../sts2-play/references/runtime.md#种子和第一幕)。`-CheckOnly -ContinueIsolated` 仅核对原目录、会话元数据和存档存在。真正进入游戏后，启动器才会比对原生启动回执，含种子、首幕和已记录的模组 ID、版本与顺序。旧记录可能缺失部分字段。
- `quick.py --loop` 和两种 Player 使用[相同的跟进规则](../sts2-play/references/commands.md#读屏与行动)。回放逐步提交时用 `auto off` 或单次命令。轨迹中的 `automatic` 标出自动导航，也要按原顺序重演。

## 回放检查

在包根目录运行 `python -X utf8 -B sts2-play/scripts/check_replay.py client/manual-trajectory.jsonl` 检查时间缺失、待核实动作和重打边界。另见[回放制作](../sts2-play/references/replay.md)。视频重演需另备渲染与采集环境。

## 重新构建单人桥接

安装 .NET 9 SDK，设置 `STS2_GAME_DIR` 后从包根目录执行。只将本项目的 DLL 和清单放入包内的模组目录。

~~~powershell
dotnet build src -c Release
if ($LASTEXITCODE) { throw 'Build failed' }
Copy-Item src/bin/Release/net9.0/Sts2ModelPlayer.dll mods/Sts2ModelPlayer/
Copy-Item src/Sts2ModelPlayer.json mods/Sts2ModelPlayer/
~~~
