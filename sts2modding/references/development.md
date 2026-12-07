# 开发、构建与部署

## 选择起点

| 工作 | 起点 | 需要理解的边界 |
| --- | --- | --- |
| 纯替换资源 | PCK + manifest；必要时加少量补丁 | 不必为无代码模组强制增加 DLL/BaseLib |
| 小型行为补丁、诊断 | 原生 ModInitializer + 游戏自带 Harmony | 本 skill 附最小入口；没有模型注册和内容辅助功能 |
| 新卡/遗物/能力/角色 | 与目标兼容的社区模板/库 | BaseLib 较完整；已有 RitsuLib 工程可延续其 API |
| 维护现有工程 | 先看其 csproj、构建脚本、部署目标 | 不为统一风格替换架构或打包器 |

社区模板入口：[Alchyr ModTemplate-StS2](https://github.com/Alchyr/ModTemplate-StS2/wiki/Setup)。模板短名可用 `dotnet new list` 核对：`alchyrsts2mod`、`alchyrsts2contentmod`、`alchyrsts2charmod`。新装模板使用 `dotnet new install Alchyr.Sts2.Templates`；选择目标兼容版本，不把今天的 main 当成所有游戏分支都能用的模板。

## 最小原生入口

复制 [minimal-code-mod](../assets/minimal-code-mod) 到新的工程目录，再运行：

```powershell
dotnet build '<新工程>/ExampleMod.csproj' -c Release '-p:Sts2DataDir=<目标游戏data目录>'
```

样例只输出自身 DLL/PDB/JSON，不自动写 mods。`net9.0` 是编写时已验证基线，未来需对照 runtimeconfig。换项目名时同时修改 manifest id、程序集名、文件名和 Harmony ID。

`v0.111.0` 的真实约定是**在类上**标记 `[ModInitializer(nameof(Initialize))]`，该类提供无参数 static 方法；不是把属性标在方法上。加载器先装载 DLL、挂载 PCK，再调用 initializer。若程序集没有 initializer，该版本会回退到 Harmony.PatchAll；如果有 initializer，补丁由 initializer 自己调用，不要漏掉或重复 PatchAll。细节见目标 `ModManager.CallModInitializer/TryLoadMod`。

init 中注册/安装补丁，但避免为了打印统计就访问 `ModelDb.AllCards` 等懒缓存。加载依赖与注册完成的时点并不相同。场景用到自定义 Godot C# 脚本时，按所用库/模板安排 `Godot.Bridge.ScriptManagerBridge.LookupScriptsInAssembly(assembly)`，不能认为所有 C# DLL 都必须调用它。[脚本注册说明](https://github.com/Alchyr/ModTemplate-StS2/wiki/Things-to-Note)

## Manifest 是运行时契约

典型产物：

```text
mods/
  ExampleMod/
    ExampleMod.json
    ExampleMod.dll    has_dll=true 时存在
    ExampleMod.pck    has_pck=true 时存在
    ExampleMod.pdb    开发断点使用，可不发布
```

`v0.111.0` 的纯代码 manifest 示例（此样例无库依赖）：

```json
{
  "id": "ExampleMod",
  "name": "Example Mod",
  "author": "YourName",
  "description": "A small code mod.",
  "version": "0.1.0",
  "min_game_version": "0.111.0",
  "has_dll": true,
  "has_pck": false,
  "dependencies": [],
  "affects_gameplay": false
}
```

这个最低版本只是样例的测试基线。做了玩法修改要把 `affects_gameplay` 改为 true；它影响联机模组匹配，不是兼容性承诺。

使用 BaseLib 时例如 `"dependencies": [{"id":"BaseLib","min_version":"<实际需要的版本>"}]`，替换占位值后才能发布。早于 0.105 的 parser 可能只接受字符串数组；0.111 对旧数组会迁移并告警。`min_game_version` 不表达最大兼容版本，也不能阻止未来 ABI 破坏。

加载器按 `manifest.id + .dll/.pck` 找文件。源码叫 `mod_manifest.json` 是一些工程的习惯，可以由构建脚本重命名；推荐发布成 `<id>.json` 并与 DLL/PCK 同目录。不要把工坊 workspace 的 `workshop.json` 当运行时 manifest，也不要把工坊数字 ID 填入运行时库依赖。

证据：目标 `Core.Modding.ModManifest/ModDependency/ModManager`；[manifest 概览](https://github.com/Alchyr/ModTemplate-StS2/wiki/Modding-Basics#mod-manifest)。

## 模型、注册和实际出现是不同环节

原版主要使用 `CardModel/RelicModel/PowerModel/CharacterModel`。`ModelDb` 提供 canonical 定义；运行时由游戏创建具有 owner/scope 的 mutable 实例。`v0.111.0 ModelDb.AllCards` 来源包含各卡池与角色初始卡组，并非“程序集里所有 CardModel 子类”。

BaseLib 的常见方式是继承 `CustomCardModel` 或模板的模组卡基类，通过 `[Pool(typeof(...))]` 加入卡池。这是 BaseLib 的能力，不是原生 attribute。自定义模型的 ID 生成、注册扫描和继承标签行为要对照所用库版本。已有原生注册工程不必为一个修复迁移到该方式。[CustomCardModel](https://alchyr.github.io/BaseLib-Wiki/docs/models/custom-card.html)

一张新卡至少验证这些链路：

1. 加载器装载了程序集，模型能通过实际 `ModelId` 查询。
2. 卡牌关联了正确的逻辑卡池；视觉卡池可能不同。图鉴可见、奖励可抽、商店可售、转化可得分别可能有过滤条件。
3. `CanonicalVars`、类型、稀有度、目标与 tag 符合语义；升级用游戏的升级流程和 DynamicVars。
4. `OnPlay(PlayerChoiceContext, CardPlay)` 用目标版本命令链。`v0.111.0 StrikeIronclad` 使用 `.FromCard(this, cardPlay)`；旧示例可能只有 `.FromCard(this)`。
5. 文本 key 和卡图对应真实 ID；控制台、奖励生成、实际打出、升级/预览都验证。

不要为“图鉴里显示但不能抽到”的牌随便改成 Common；直接找图鉴、奖励、商店等候选来源。Basic/特殊稀有度、Ancient/Transcendence、unlock 等会改变可获得性。生成型牌或特殊卡池应验证所有相关入口，详见 [状态](state-and-multiplayer.md)。

同时修改事件选项和卡池时，确认预览与领取使用同一候选身份。东尼算法曾在古老牙齿领取时重算卡牌，给了与预览不同的先古牌。保存或传递已选定的牌 ID 及所需状态，核对数量、升级和附魔。展示无主的 canonical 模型时，避免读取 `Owner` 或当前玩家的牌堆。涉及续档时再从选项出现的存档边界重开一次。

## 效果实现与 Harmony

优先复用原版近似行为的 `*Cmd`，传递同一 `PlayerChoiceContext`，await 完成。手动写生命/格挡/牌堆列表容易跳过 hooks、动画、历史和网络动作。伤害的 `ValueProp`、FromCard/FromCreature、来源和目标会影响力量、易伤、反伤等，不能把所有数值路径统一成一个“伤害函数”。

针对同一方法，只改必须改变的部分：有合适 hook/virtual override 就用；需要补丁时确认 overload、getter/setter、声明类型。简单 Postfix 能实现的变化通常不需跳过整个原方法。Prefix 返回 false 会影响原方法及某些其他补丁；异步方法的普通 Postfix 不代表等待原 Task 已结束。[Harmony Prefix](https://harmony.pardeike.net/articles/patching-prefix.html)

必须替换方法时列出保留的副作用。Transpiler 依赖 IL 结构，匹配失败要显式诊断；不能在找不到锚点后静默改别处。Harmony ID、优先级、Before/After 是具体兼容协调工具，不能靠无限提高优先级解决所有冲突。

可选依赖别出现在无条件执行的静态初始化/类型解析链里。先检查依赖是否实际加载，再进入隔离适配代码；仅在方法内部写一个 if，未必能避免方法签名触发缺失程序集解析。

与兼容库同时修改同一调用链时，至少用同一机制局面测两种配置，只装模组及必要依赖，以及再装兼容库。若补丁安装顺序会影响 IL 匹配，再对照两种相关加载顺序。白龙档案官 v0.3.40 的改向和删去曾通过 RitsuLib 两种加载顺序的回归，却在缺席 RitsuLib 时漏掉实际命中，v0.3.41 补测并修复。用游戏内的命中结果验证，另外记录补丁是否安装。受击类测试点见[触发语义](state-and-multiplayer.md#触发语义)。

## 本地化

`v0.111.0 ModManager.GetModdedLocTables` 在加载的 PCK 中找：

```text
res://<manifest.id>/localization/eng/cards.json
res://<manifest.id>/localization/zhs/cards.json
```

原版采用平铺的 `ENTRY.title`、`ENTRY.description` 等键；模组前缀由实际 ID/库决定，不猜 `mod:card`。典型翻译覆盖是在自己的 localization 目录里只写要改的原版 key，让游戏合并。把整份原版 `res://localization/...` 覆盖掉会扩大冲突范围。

DynamicVar 占位符、数字着色、复数/条件格式、keyword tooltips 以同版本原版或所用库为准。不要用简单字符串替换把描述解析成玩法，也不要将当前最终数值硬编码为卡牌描述。中文与英文至少核对同一组 key；不要把 STS1 文本 key/简中排版脚本当成 STS2 规范。

按语义字段校对升级与渲染。区分数值收益、代价、筛选值和触发门槛。例如「弃牌堆的 0 费牌」里的 0 是筛选值，「每消耗 2 点能量」里的 2 是门槛。用真实 `DynamicVar` 或等价结构驱动结算、基础版和升级版。自动加高亮时保护完整的格式模板及嵌套参数，避免把 `GainsBlock` 这类占位符当术语替换。引用衍生牌时一并对照牌面名字、悬停实例和实际生成物上的目标牌、升级及附魔。

改 JSON 后还需重新打包 PCK。确认 UTF-8、JSON 语法、大小写和导出包含规则；“DLL 是新的”不能证明文本是新的。

做运行时编辑器或配置覆盖时，状态至少区分继承原卡、显式启用和显式移除。基础版和升级版分别记覆盖，清除升级覆盖后恢复原卡的升级逻辑。若同时支持「升级费用变化量」和「升级后绝对费用」，设置和界面分别保存语义。用原卡恰好在升级时改费或换关键词的实例检查继承、显式覆盖和重启。提供独立补丁导出时，从仅安装导出包的环境验证。界面另外标明哪些修改随包分发，哪些只保存在本地。

批量编辑卡牌时，验证保存期间界面仍响应。避免为每个字段重复编译或刷新全部卡面。若把纯文件写入放到后台，将卡牌模型与 Godot 节点的更新留在适用线程，并在实际应用完成后更新界面状态。

可切换版本或修改发放物时，沿实际来源解析候选的规则和描述。一个事件奖励的遗物可以有当前版本、悬停和历史预览三条读法。需要同步时让事件选项和预览读同一已选版本的数值，再切换两个差异明显的版本，逐一对照选项正文、悬停、实际发放和领取效果。若事件自身也有历史变化，单独核对事件选项的版本归属。

编辑器提供外部本机控制时，按功能拆开读写配置、编译和载入执行，默认关闭控制入口。只需本机进程互操作时优先使用受当前系统账号约束的本机通信。校验、预览和导出可以仅生成产物，只有明确应用时才加载代码。分别核对未启用、只启用设置编辑、允许代码应用和独立导出包的行为。

## 构建到真正生效

1. 检查 `.csproj`、`Directory.Build.props`、`global.json`、锁定包和 build/publish targets。游戏 DLL 通常设 `Private=false`，避免把 `sts2.dll/GodotSharp.dll/0Harmony.dll` 作为模组产物复制过去；公共化程序集也只用作编译引用。
2. 明确 build 和 publish 的差别。当前 Alchyr 模板 build 复制 DLL/PDB/JSON，publish 调编辑器导出 PCK；自定义工程可能完全不同。有的 target 允许导出失败仅记 warning，所以不能只看 `dotnet` 退出码。
3. 资源变化就重新打包；核对新 PCK 的时间、大小、条目和目标目录。使用 Godot 的 headless `--export-pack <实际preset名> <输出PCK>`，preset 名从本项目 `export_presets.cfg` 读取，不臆造。
4. 用静态检查器验证发布目录；需要时按 manifest ID 对比部署副本：

```powershell
python '<skill>/scripts/check_package.py' '<发布目录>'
python '<skill>/scripts/check_package.py' '<发布目录>' --compare-to '<游戏>/mods'
```

5. 比较已安装文件与候选包。PCK 内容相同可保留磁盘副本。需要替换已挂载的 PCK 或被占用的 DLL 时，等游戏正常退出再复制。回到主菜单再继续可能仍使用本进程的旧资源索引。地精小队 Remake 在 v0.114.0 实测过这种 PCK 换包导致的继续游戏黑屏。重启后查实际加载路径、版本与 initializer 日志，再测试变化。

更新已经安装的模组时，先在隔离目录展开实测版本的发行包并核对 manifest、游戏分支、依赖和文件清单。旧版备份放到 `mods` 扫描范围外，安装后以 SHA-256 比较实测包。失败时用备份恢复。涉及资源加载或存档迁移时，用安装目录取出的文件和隔离存档复验，覆盖本轮影响的新开局或继续游戏入口。只要求本地部署时，报告实际替换和校验的文件，以及何时载入。

提交时报告改动、目标版本、构建/打包结果、游戏里实测的场景；不能把静态检查记成运行时通过。依赖游戏对象生命周期的测试用真实游戏验证；纯数据解析/算法可以单测，无需为每个静态文档或资源移动写镜像测试。

## 游戏升级后的适配

先保留旧版本测试基线，获取新 DLL/资源到另一目录。编译与测试统一指向明确的游戏安装，核对实际解析路径，排除输出目录或测试目录里的旧游戏程序集。比较自己实际引用的符号与行为，包括构造函数和方法参数、virtual hook、资源路径、保存与网络类型。更新编译引用后检查签名差异，再查反射字符串、Harmony overload、Transpiler 锚点和场景节点契约。

库升级与游戏升级尽可能分别确认；只改 NuGet 不会自动更新玩家运行时库，更新 BaseLib 也不保证自有补丁继续正确。承诺支持多个 API 版本时，明确每版产物或经过验证的能力检测/适配层；不要用“找不到就随便选第一个方法”的反射 fallback。最后用每个承诺版本的独立引用和运行环境验证受影响场景，并在发布页说明实际覆盖范围。

同一 DLL 跨分支时，把差异约束在具体调用点。启动时按实际声明类型、参数和返回类型选择已验证的补丁路径，记录选择结果和缺失的能力。必要入口缺失时，让对应功能明确报告不可用。经典随机数 v0.1.1 用同一发行包覆盖 v0.111.1 和 v0.114.0。两个版本的商店与奖励入口不同，分别做了随机流与存档往返验证。
