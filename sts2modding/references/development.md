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

加载器按 `manifest.id + .dll/.pck` 找主文件。115 起，额外文件按清单中列出的文件名加载。源码叫 `mod_manifest.json` 是一些工程的习惯，可以由构建脚本重命名；推荐发布成 `<id>.json` 并与 DLL/PCK 同目录。不要把工坊 workspace 的 `workshop.json` 当运行时 manifest，也不要把工坊数字 ID 填入运行时库依赖。

证据：目标 `Core.Modding.ModManifest/ModDependency/ModManager`；[manifest 概览](https://github.com/Alchyr/ModTemplate-StS2/wiki/Modding-Basics#mod-manifest)。

## 模型、注册和实际出现是不同环节

原版主要使用 `CardModel/RelicModel/PowerModel/CharacterModel`。`ModelDb` 提供 canonical 定义；运行时由游戏创建具有 owner/scope 的 mutable 实例。`v0.111.0 ModelDb.AllCards` 来源包含各卡池与角色初始卡组，并非“程序集里所有 CardModel 子类”。

BaseLib 的常见方式是继承 `CustomCardModel` 或模板的模组卡基类，通过 `[Pool(typeof(...))]` 加入卡池。这是 BaseLib 的能力，不是原生 attribute。自定义模型的 ID 生成、注册扫描和继承标签行为要对照所用库版本。已有原生注册工程不必为一个修复迁移到该方式。[CustomCardModel](https://alchyr.github.io/BaseLib-Wiki/docs/models/custom-card.html)

固定卡池中的手写牌，默认用独立模型类和同名文件承载该牌的行为。共用命令按动作复用，持续规则由有相应生命周期的状态或遗物持有。已有项目按当前注册方式接入，重排源码前先保存实际牌池顺序。详见[单卡独立实现与共享机制](card-implementation.md#单卡独立实现与共享机制)及[可编译的模型示例](card-implementation.md#单卡示例)。

新卡按实际用途检查下列环节。区分注册信息和真实结算，选能覆盖本次变化的入口。共用实现可以批量查数据、按行为抽样，见[验证选择表](verification.md#验证选择表)。

1. 加载器装载了程序集，模型能通过实际 `ModelId` 查询。
2. 卡牌关联了正确的逻辑卡池；视觉卡池可能不同。图鉴可见、奖励可抽、商店可售、转化可得分别可能有过滤条件。
3. `CanonicalVars`、类型、稀有度、目标与 tag 符合语义；升级用游戏的升级流程和 DynamicVars。
4. `OnPlay(PlayerChoiceContext, CardPlay)` 用目标版本命令链。v0.111.0 一张原版基础攻击使用 `.FromCard(this, cardPlay)`。迁移时核对命令的签名与来源传递。
5. 文本键和卡图对应真实 ID。控制台可用于快速造牌，不能证明奖励中可得。只在修改获取规则时核对相应来源，涉及升级或预览再看对应差异。

不要为“图鉴里显示但不能抽到”的牌随便改成 Common；直接找图鉴、奖励、商店等候选来源。Basic/特殊稀有度、Ancient/Transcendence、unlock 等会改变可获得性。生成型牌或特殊卡池按本次改动选择受影响的入口，详见 [状态](state-and-multiplayer.md)。

同时修改事件选项和卡池时，确认预览与领取使用同一候选身份。东尼算法曾在古老牙齿领取时重算卡牌，给了与预览不同的先古牌。保存或传递已选定的牌 ID 及所需状态，核对数量、升级和附魔。展示无主的 canonical 模型时，避免读取 `Owner` 或当前玩家的牌堆。涉及续档时再从选项出现的存档边界重开一次。

## 效果实现与 Harmony

优先复用原版近似行为的 `*Cmd`，传递同一 `PlayerChoiceContext`，await 完成。手动写生命/格挡/牌堆列表容易跳过 hooks、动画、历史和网络动作。伤害的 `ValueProp`、FromCard/FromCreature、来源和目标会影响力量、易伤、反伤等，不能把所有数值路径统一成一个“伤害函数”。

针对同一方法，只改必须改变的部分：有合适 hook/virtual override 就用；需要补丁时确认 overload、getter/setter、声明类型。简单 Postfix 能实现的变化通常不需跳过整个原方法。Prefix 返回 false 会影响原方法及某些其他补丁；异步方法的普通 Postfix 不代表等待原 Task 已结束。[Harmony Prefix](https://harmony.pardeike.net/articles/patching-prefix.html)

必须替换方法时列出保留的副作用。Transpiler 依赖 IL 结构，匹配失败要显式诊断；不能在找不到锚点后静默改别处。Harmony ID、优先级、Before/After 是具体兼容协调工具，不能靠无限提高优先级解决所有冲突。

可选依赖别出现在无条件执行的静态初始化/类型解析链里。先检查依赖是否实际加载，再进入隔离适配代码；仅在方法内部写一个 if，未必能避免方法签名触发缺失程序集解析。

与兼容库同时修改同一调用链时，至少用同一机制局面测两种配置，只装模组及必要依赖，以及再装兼容库。若补丁安装顺序会影响 IL 匹配，再对照两种相关加载顺序。若兼容库提供的钩子也会影响伤害计算，在仅安装必要依赖的配置下同样要打出一击。用游戏内的命中结果验证，另外记录补丁是否安装。受击类测试点见[触发语义](state-and-multiplayer.md#触发语义)。

## 本地化

`v0.111.0 ModManager.GetModdedLocTables` 在加载的 PCK 中找：

```text
res://<manifest.id>/localization/eng/cards.json
res://<manifest.id>/localization/zhs/cards.json
```

原版采用平铺的 `ENTRY.title`、`ENTRY.description` 等键；模组前缀由实际 ID/库决定，不猜 `mod:card`。典型翻译覆盖是在自己的 localization 目录里只写要改的原版 key，让游戏合并。把整份原版 `res://localization/...` 覆盖掉会扩大冲突范围。

玩家可见文本放在可独立校对的本地化表。基础、升级和实时值读相同的规则字段。以同版原生牌核对 `DynamicVar`、复数、条件语法和颜色。批量转换时保护完整的占位符、条件分支和嵌套模板。改 JSON 后更新 PCK，核对 UTF-8、键名大小写和导出包含规则。

角色模组还要查[角色文本与语言回退](tooltips.md#角色文本与语言回退)。动态合并语言表时，用当前正在构建的语言表或传入的管理器决定语言。首次加载时全局单例可能尚未赋值，切换时也可能仍指向旧表。保证界面重新取词之前已完成合并。取样时调用实际格式化入口，空字符串、未展开占位符和取错语言都可能通过键名比对。

### 引用关键词与卡面高亮

| 检查项 | 实现与最短验证 |
| --- | --- |
| 牌自身具有的关键词 | 用实际的 `CardKeyword` 或框架的自定义注册入口声明玩法关键词。让引擎生成常规关键词的行和提示。基础、升级各查一次关键词及排列 |
| 牌面引用的术语、状态和牌 | 对基础、升级、新增句和条件分支列出该显示的提示。复用原生定义。STS2 v0.114.0 的 `CardModel.ExtraHoverTips` 可加入 `HoverTipFactory.FromPower<T>()` 等提示。衍生牌的显示名、悬停实例和实际生成物共用 ID 及所需的升级、附魔。引用本身不赋予引用者对应的玩法关键词 |
| 正文着色、升级预览、战斗数值 | 原生术语和被引用牌名按同版格式显示。对比基础面、升级预览、已经升级后的普通牌面。变化的数字或词组按原生预览标识，未变片段保持正常。战斗里再用两个目标检查即时预览的值与颜色，例如有无易伤，并比对实际伤害 |
| 手牌条件高亮 | 用实际效果的条件和拥有者数据驱动。v0.114.0 可查 `ShouldGlowGoldInternal`、`ShouldGlowRedInternal`，并留意附魔也可能提供边框。用同一场战斗让条件从不满足变为满足，再变回不满足，核对何时刷新及效果能否发动 |

全文扫描可从同版原生术语和衍生牌清单生成待查项，结合已经自动附带的提示去重。结果按语义复核。例如「施加易伤」需要查易伤提示，普通措辞「这个敌人很脆弱」没有引用该规则。用两种支持语言查渲染后的牌面与实际悬停内容。带设置的项目再核对开关两侧，刻意隐藏的提示应记在例外清单。金色文字、悬停解释与运行时发光各有独立入口。

中文卡面用词与图标布局见[能量与耗能的写法](localization.md#能量与耗能的写法)。STS2 v0.114.0 的 `{Energy:energyIcons()}` 可按绑定的 `EnergyVar` 展开动态回能，1 至 4 展开为相应个数的图标，0 和 5 以上展开为数字加一个图标。需要数值后固定跟一枚图标时，分别格式化数值和 `{energyPrefix:energyIcons(1)}`。在当前本地化入口确认参数已绑定。手册里的 `[E]` 是书写示意，写进游戏本地化时用实际格式化标记。

### 配置覆盖与版本预览

做运行时编辑器或配置覆盖时，状态至少区分继承原卡、显式启用和显式移除。基础版和升级版分别记覆盖，清除升级覆盖后恢复原卡的升级逻辑。若同时支持「升级费用变化量」和「升级后绝对费用」，设置和界面分别保存语义。用原卡恰好在升级时改费或换关键词的实例检查继承、显式覆盖和重启。提供独立补丁导出时，从仅安装导出包的环境验证。界面另外标明哪些修改随包分发，哪些只保存在本地。

带详情预览的按需角色包，用静态清单或已生成的快照浏览标题、遗物和卡池。只有选用角色或继续其存档才注册实际模型。验证时连续浏览几个未启用的角色，比较浏览前后的模型与卡池注册表。若浏览会共享局内随机流，再用固定种子验证打开详情前后的后续奖励。核对实际选用、旧包缺预览、新包更新与续档。已由游戏正常加载的角色可直接读取现有模型。

批量编辑卡牌时，验证保存期间界面仍响应。避免为每个字段重复编译或刷新全部卡面。若把纯文件写入放到后台，将卡牌模型与 Godot 节点的更新留在适用线程，并在实际应用完成后更新界面状态。

可切换版本或修改发放物时，沿实际来源解析候选的规则和描述。一个事件奖励的遗物可以有当前版本、悬停和历史预览三条读法。需要同步时让事件选项和预览读同一已选版本的数值，再切换两个差异明显的版本，逐一对照选项正文、悬停、实际发放和领取效果。若事件自身也有历史变化，单独核对事件选项的版本归属。

若项目包含独立开发工具，把编辑、编译和导出留在开发端。准备上架的模组将随包代码预编译，把可编辑规则表示为数据，由已编译的实现读取。分别核对编辑工具的导出与干净游戏环境中的实际加载。

运行于游戏内的工坊分发内容需符合[官方审核规则](workshop.md#工坊分发规则)。遇到 115 的多文件清单、存储接口或战斗签名变化，查[版本迁移](version-migration.md)。

## 构建到真正生效

1. 新接手或构建链变动时检查 `.csproj`、`Directory.Build.props`、`global.json`、锁定包和 build/publish targets。游戏 DLL 通常设 `Private=false`，避免把 `sts2.dll/GodotSharp.dll/0Harmony.dll` 作为模组产物复制过去；公共化程序集也只用作编译引用。
2. 明确 build 和 publish 的差别。当前 Alchyr 模板 build 复制 DLL/PDB/JSON，publish 调编辑器导出 PCK；自定义工程可能完全不同。有的 target 允许导出失败仅记 warning，所以不能只看 `dotnet` 退出码。 先查脚本调用和 MSBuild 的 AfterTargets。若项目脚本已编译并打包，直接复用该产物。部署不再重跑构建。
3. 资源变化时按项目现有流程更新 PCK，核对相关条目与目标目录。使用 Godot 导出时从项目 export_presets.cfg 读取 preset 名。纯代码改动且项目支持增量构建时，沿用原 PCK。不要为省时跳过生成器或让旧资源混入候选。
4. 按目标选下面一条命令。部署比对已包含候选检查。已知安装位置时给具体模组目录。需要查重时传整个 mods 目录，只对匹配 ID 校验产物。只有明确审计全目录时才加 --audit-all。去掉 --brief 可查看文件详情和哈希。

```powershell
python '<skill>/scripts/check_package.py' '<发布目录>' --brief
python '<skill>/scripts/check_package.py' '<发布目录>' --compare-to '<游戏>/mods/<目标目录>' --brief
```

5. 已获本地更新授权时，比较候选包与已安装文件。**PCK 不变时立即部署，不等待游戏退出。** 保留已安装的 PCK，跳过对它的覆盖，只替换有变化的 DLL、清单等文件。有 PCK 的项目可用 SHA-256 确认沿用的是同一资源包。没有 PCK 的纯代码模组同样直接部署。安装后核对磁盘文件。运行中的游戏继续用已加载的版本，新版由下一次启动载入。若实际写入失败，记录被占用或报错的文件，保留可部署候选。
6. 新版确实需要替换当前进程已挂载的 PCK 时，先准备好完整候选，等游戏正常退出后一起安装。地精小队 Remake 在 v0.114.0 曾因运行中换 PCK，回主菜单再续局时读到旧资源索引而黑屏。验证实际载入时，用新进程的加载路径、版本与 initializer 日志确认。

旧版备份放在 mods 扫描范围外。只要求本地部署时，核对目标文件并说明生效时机。同一候选已实测且安装未改变相关条件时，不必解包再测。若问题涉及安装路径、加载顺序、挂载状态或存档迁移，用实际安装文件和隔离存档复验相关入口。

提交时报告改动、目标版本、构建/打包结果、游戏里实测的场景；不能把静态检查记成运行时通过。依赖游戏对象生命周期的测试用真实游戏验证；纯数据解析/算法可以单测，无需为每个静态文档或资源移动写镜像测试。

## 游戏升级后的适配

先保留旧版本测试基线，获取新 DLL/资源到另一目录。编译与测试统一指向明确的游戏安装，核对实际解析路径，排除输出目录或测试目录里的旧游戏程序集。比较自己实际引用的符号与行为，包括构造函数和方法参数、virtual hook、资源路径、保存与网络类型。更新编译引用后检查签名差异，再查反射字符串、Harmony overload、Transpiler 锚点和场景节点契约。

库升级与游戏升级尽可能分别确认；只改 NuGet 不会自动更新玩家运行时库，更新 BaseLib 也不保证自有补丁继续正确。承诺支持多个 API 版本时，明确每版产物或经过验证的能力检测/适配层；不要用“找不到就随便选第一个方法”的反射 fallback。最后用每个承诺版本的独立引用和运行环境验证受影响场景，并在发布页说明实际覆盖范围。

同一 DLL 跨分支时，把差异约束在具体调用点。启动时按实际声明类型、参数和返回类型选择已验证的补丁路径，记录选择结果和缺失的能力。必要入口缺失时，让对应功能明确报告不可用。经典随机数 v0.1.1 用同一发行包覆盖 v0.111.1 和 v0.114.0。两个版本的商店与奖励入口不同，分别做了随机流与存档往返验证。
