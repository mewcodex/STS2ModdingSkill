# GDRE、ILSpy 与原版检索

## 两种工具解决不同问题

- **ILSpy/ilspycmd** 读取 .NET 程序集，查看 C# 类型、调用点、方法签名和 IL。输入通常是 `data_sts2_<platform>/sts2.dll`。
- **GDRE Tools** 读取 Godot PCK/嵌入式包，提取原始条目，或恢复图片、文本、场景、导入配置等工程资源。较新版本也可能恢复 C# 内容；仍以目标 DLL 核对代码。

来源：[ILSpy](https://github.com/icsharpcode/ILSpy)、[GDRE Tools](https://github.com/GDRETools/gdsdecomp)。获取与目标包兼容的官方 release，先查本机已有工具，不默认重复下载安装。

## ILSpy：先单类，必要时整库

PowerShell 示例变量须换成发现的绝对路径。输出放独立研究目录；不要覆盖已有人工编辑的工程。

```powershell
$GameDir = '<游戏安装目录>'
$DataDir = Join-Path $GameDir 'data_sts2_windows_x86_64'
$Dll = Join-Path $DataDir 'sts2.dll'
$Ilspy = '<ilspycmd.exe 的完整路径>'
$SourceOut = '<反编译输出目录>'

& $Ilspy --version
& $Ilspy -t MegaCrit.Sts2.Core.Models.Cards.StrikeIronclad -r $DataDir $Dll
& $Ilspy -l c $Dll
# 只有需要全库检索、且 SourceOut 是新/专用目录时执行：
& $Ilspy -p -o $SourceOut -r $DataDir $Dll
```

GUI 中打开 DLL，用 Analyze/查找引用追调用者；保存代码可获得可检索项目。CLI 的 `-r` 指**依赖目录**。按实际帮助使用 `-il` 查看反编译不清楚的逻辑；单类型的泛型名称也以 ILSpy 列表为准。

没有工具时可以 `dotnet tool install ilspycmd --tool-path <工具目录>`；兼容版本需求先查工具 release/runtime。不要为了安装一个工具随意升级游戏项目 target framework。

反编译项目主要是阅读材料。编译器生成的 `<>z__ReadOnlyArray`、`CollectionsMarshal.SetCount`、async 状态机、Godot 生成绑定和“Unknown result type”不应原样迁入新模组。补齐依赖重新反编译，或把语义写成普通 C#。游戏程序集包含 source generator 产物和引擎集成，整库重新编译报错不能证明模组环境坏了。

## GDRE：原始提取与工程恢复

GUI：RE Tools → Recover Project → 选择游戏的 `SlayTheSpire2.pck` → 新输出目录。CLI 先看所装版本的帮助：

```powershell
$Gdre = '<gdre_tools.exe 的完整路径>'
$Pck = Join-Path $GameDir 'SlayTheSpire2.pck'
$AssetOut = '<资源恢复输出目录>'
& $Gdre --headless --gdre-help
& $Gdre --headless "--list-files=$Pck"
# 完整恢复，可获得易编辑的图片/场景：
& $Gdre --headless "--recover=$Pck" "--output=$AssetOut"
# 或者只为检查包内原始条目而提取到另一个目录：
# & $Gdre --headless "--extract=$Pck" "--output=<raw-output>"
```

`--recover` 会转换导入资源；`--extract` 更适合观察实际包内的 `.ctex/.res/.remap` 等。恢复文件布局与运行时包内布局不一定相同，必须保留这个区别。

大包先 `--list-files` 再缩小范围。支持时用 `--include=res://localization/**` 等；glob 对**原始包条目**匹配。过滤不存在于包里的源 PNG，不能保证恢复其 `.ctex`。只提取 `.tscn` 也可能漏纹理、材质、脚本等依赖。参数随版本变化，以 [GDRE CLI 文档](https://github.com/GDRETools/gdsdecomp#command-line) 和本机帮助为准。

Windows GUI 子系统 exe 有时不把输出送回当前终端；用 console 版本或 `Start-Process -Wait -PassThru -WindowStyle Hidden` 并重定向 stdout/stderr，检查退出码和生成的 `gdre_export.log`。没有终端文字不代表任务成功。若 `--help` 显示的是 Godot 通用参数，改用 `--gdre-help`；版本用 `--gdre-version`。本机 GDRE 2.4.0 已验证这些参数和游戏 PCK 的 `--list-files`。

遇到“不支持 PCK 版本/导入格式”先升级到支持目标格式的 GDRE；遇到个别扩展资源恢复失败，记录失败类型并检查原始条目，不要重装整个游戏。GDRE 自带的 Godot 不是自动适合项目开发的编辑器。不要直接保存/导出解包的整套原版工程来发布模组。

## 最快的代码检索路线

| 需求 | 从哪里开始 | 接着追哪里 |
| --- | --- | --- |
| 中文名称不知道对应类 | `localization/zhs/cards.json` 等，找到 `ENTRY.title` | eng 同 key → `Models.Cards` 的类型 / `ModelId.Entry` |
| 伤害/格挡/抽牌 | `StrikeIronclad`、`DefendIronclad` 和最相近原版牌 | `Commands` 下 DamageCmd、CreatureCmd、CardPileCmd；ValueProp 和调用上下文 |
| 触发型遗物/能力 | 相似 RelicModel / PowerModel | AbstractModel 的 hook → hook dispatcher，确认触发范围与次数 |
| 注册/生成/卡池 | `ModelDb`、`CardPoolModel`、角色 StartingDeck | 库的注册实现、奖励/商店/变换各自的候选构造 |
| 加载失败 | `Core.Modding.ModManager/ModManifest` | 扫描、去重、依赖排序、DLL/PCK、initializer、模型初始化时序 |
| 卡图/图标 | `CardModel.PortraitPath/Portrait/HasPortrait` | NCard、inspect 界面、atlas 的 `.tres` 与实际纹理 |
| UI/角色 | `Nodes` 类型与 `[ScriptPath]` | 对应 scenes、`_Ready` 的节点名和 signals，再看角色/视觉工厂 |
| 存档/联机 | `UserDataPathProvider`、SerializableCard/Run | SavedProperties、PacketReader/Writer、ModelIdSerializationCache |
| 快速复现 | `Core.DevConsole.ConsoleCommands` | 命令 Args/Process、Tab completion、调用的游戏 Cmd |

```powershell
rg -n '目标中文名' $AssetOut/localization/zhs
rg -n 'PortraitPath|GetModdedLocTables|CreateCard' $SourceOut -g '*.cs'
rg --files $SourceOut | rg 'CardModel|CharacterModel|DamageCmd|ModelDb'
```

只检索当前版本，避免一次扫历史备份、多个 export 和 obj/bin 而混入旧签名。找到一个可复用行为后，记下版本、类型、方法及一两个调用者，通常比保存大片代码更有用。用户要分析大量内容时再建立目录/索引。
