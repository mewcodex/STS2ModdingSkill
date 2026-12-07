# 参考资料、常见库与证据优先级

## 如何判断资料是否适用

优先级通常是：**实际运行目标的 DLL/PCK 与日志 → 同版本依赖的源码/发布包 → 对应上游文档 → 已知版本的示例 → 旧笔记/社区讨论**。网页发布时间不等于示例适用版本；某个修复“以前奏效”也不证明应继续保留。

以下链接于 2026-09-06 核对可访问，版本会变化。不缓存整套网页到每次上下文；进入具体任务时再读对应主题。没有本地游戏代码时，先获得合法安装的程序集/资源或用户提供的最小资料，不用未经核对的生成代码充当 API。

## 最有用的入口

| 来源 | 用途 | 使用边界 |
| --- | --- | --- |
| [Alchyr ModTemplate Setup](https://github.com/Alchyr/ModTemplate-StS2/wiki/Setup) | 内容/角色/空白模组模板、环境与发布流程 | 社区模板；其目录和 Publish target 是模板实现 |
| [Modding Basics](https://github.com/Alchyr/ModTemplate-StS2/wiki/Modding-Basics) | 加载、manifest、模型/Cmd 思路 | API 示例与目标版本核对 |
| [BaseLib Wiki](https://alchyr.github.io/BaseLib-Wiki/) | Custom Models、hooks、场景、配置、localization | 部分页是 stub，源码更完整 |
| [GlitchedReme 教程仓库](https://github.com/GlitchedReme/SlayTheSpire2ModdingTutorials) | 中英文入门与 Harmony/Godot 示例 | README 标注 public-beta，章节更新速度不同 |
| [MegaDot 下载](https://megadot.megacrit.com/) | Mega Crit 的定制 Godot | 匹配目标，不把“最新引擎”作为强制升级理由 |
| [Godot 4 文档](https://docs.godotengine.org/en/4.x/) | 场景、资源、导入、C#、动画 | 使用与目标引擎相符的文档版本 |
| [Harmony 文档](https://harmony.pardeike.net/articles/intro.html) | Prefix/Postfix/Transpiler、注入与 patch ordering | 按游戏实际带的 0Harmony 变体/版本核对 |
| [官方上传器](https://github.com/megacrit/sts2-mod-uploader) | Steam Workshop 上传和更新 | 上传语义以当前源码/工具为准 |
| [GDRE](https://github.com/GDRETools/gdsdecomp) / [ILSpy](https://github.com/icsharpcode/ILSpy) | 提取资源/反编译程序集 | 输出是研究材料，不是可原样发布的原版工程 |

## 库的选择表

| 库/工具 | 常见价值 | 编译与运行时注意 |
| --- | --- | --- |
| [BaseLib-StS2](https://github.com/Alchyr/BaseLib-StS2) | 添加模型/卡池、角色视觉、hooks、配置与本地化辅助、扩展状态 | NuGet `Alchyr.Sts2.BaseLib`；运行时 mod ID `BaseLib`。安装 NuGet 不等于玩家已安装运行库 |
| [STS2-RitsuLib](https://github.com/BAKAOLC/STS2-RitsuLib) | 内容注册、生命周期、补丁诊断、持久化、设置/运行时 UI 等 | NuGet `STS2.RitsuLib`，runtime ID `STS2-RitsuLib`；主包与 `Compat.<api-version>` 路线按目标选择 |
| 游戏自带 `0Harmony.dll` | 运行时方法补丁 | 常规引用用实际游戏文件且 `Private=false`，不要额外覆盖游戏 Harmony |
| `Alchyr.Sts2.ModAnalyzers` | 模板中的本地化分析/代码生成辅助 | 开发期工具；检查 AdditionalFiles 与生成诊断。不是玩家必须订阅的独立 mod |
| [Krafs.Publicizer](https://github.com/krafs/Publicizer) | 编译期访问原本 private/protected 的成员 | 可选；公共化产物不是要替换/随包分发的原版 DLL。公共化不能消除版本耦合 |
| [HarmonyX](https://github.com/BepInEx/HarmonyX) / MonoMod 相关工具 | 理解部分 detour/runtime 报错 | 不因为见到 MonoMod 堆栈就安装 BepInEx 或更换游戏框架 |
| `BSchneppe.StS2.PckPacker` | 模板中列出的可选简单资源快速打包器 | 上游模板将其作为可选尝试；复杂资源/全部平台未必适用，核对实际包和版本 |

RitsuLib 文档入口见其 README 链接的 [getting started](https://sts2-ritsulib.ritsukage.com/guide/getting-started)。其 variant pack 可以在运行时选择 API 对应实现，但不会使自己的 mod 自动跨版本兼容，也不应把整个 variant pack 当普通编译引用目录。

某些模组依赖 ModConfig、SharedConfig 或项目自有库时，先查其 manifest 和加载日志再找对应源码；名字相近不代表同一个库。不把 STS1 的 BaseMod/StSLib/ModTheSpire 文档用于 STS2 接口；STS2 的原生 mod loader 已可加载 DLL/PCK。

## 可读的实例

社区模组的界面、卡池、艺术和兼容案例集中在[手册的第三方来源与鸣谢](character-manual.md#第三方案例来源与鸣谢)。教学正文默认用匿名卡牌片段。补录样本时保留原发链接、作者及能区分版本的证据。

一代《天才作家》的牌效取自本地 JAR，创作意图见手册末尾的工坊历史出处。反例配有可在二代复用的验证局面。 [匿名反例](character-manual.md#用讽刺牌做反向审查)

- **崩坠（Downfall，二代）。** 普通版图鉴适合比较卡池结构与资源循环。工坊有玩家反馈多个角色偏弱，尤其是前期过渡。数值基线用目标版本的原版同类牌和试玩结果。查角色接入、模型注册、获取入口和结算时，读对应版本源码。 [崩坠图鉴（普通版）](https://mewcodex.github.io/DownfallConpendium2/?lang=zh&catfall=0) · [崩坠上游源码](https://github.com/lamali292/Downfall) · [手册的调研与参考](character-manual.md#2-调研与参考)
- [WatcherMod](https://github.com/lamali292/WatcherMod)：角色、姿态、视觉和移植的例子。先看目标分支/版本，端口特有的适配不自动推广。
- [The Engineer](https://github.com/r2Nexus/The-Engineer)：角色与非原版动画方案研究。沿其 wiki/代码确认当前接口。

读别人的 mod 时抓入口、manifest、依赖、模型注册、一个完整效果、资源路径、构建与保存/网络处理。无需先读所有卡牌。复用代码/素材时检查许可证和来源；自己的发布包只包含有权分发且实际需要的内容，不附带完整游戏反编译输出。

## 已核对的版本与证据

| 核对对象 | 快照与用途 |
| --- | --- |
| 起步示例的历史基线 | `release_info.json` 为 v0.111.0 / 41cef1ea，DLL SHA-256 为 `0861bfa1df347538d932f22d580e75420f08082792eb914e53b4882764acdbe9` |
| 角色手册的复验基线 | `release_info.json` 为 v0.114.0 / a7b9a9c0，DLL SHA-256 为 `ddceb87905b6096deb7be975922e24a53992453675df26df545b1c46b1826c5d`。用于六个原版角色的卡池、崩坠 v0.1.28 和定点战斗对照 |
| 原版加载/路径 | `Core.Modding.ModManager/ModManifest/ModInitializerAttribute`、`Core.Saves.UserDataPathProvider` |
| 模型/资源/调试 | `Models.CardModel/ModelDb/AbstractModel`、`Models.Cards.StrikeIronclad`、`Nodes.Combat.NCreatureVisuals`、ConsoleCommands |
| [官方上传器](https://github.com/megacrit/sts2-mod-uploader/tree/d7b7e6b16c413d5a124f474f9e5104ef01f76ab1) | UploadCommand / ModConfig / template；确认省略字段、分支、依赖同步、预览与 mod_id 行为 |
| [模板快照](https://github.com/Alchyr/ModTemplate-StS2/tree/55ca2c606e6c78dd39689a5cf979b243a49652e7) | 构建与 Publish targets、CharacterModTemplate、可选 quick packer |
| [BaseLib 快照](https://github.com/Alchyr/BaseLib-StS2/tree/22757933ba10adc4322a628519a233a567507d87) | CustomCard/Character、NodeFactory、Pool、保存扩展；源码树 manifest 标为 v3.4.5，不推断所有用户都已安装此版 |
| 本机工具/验证 | ilspycmd 11.0.0.9375；GDRE 2.4.0 的帮助与游戏 PCK 列表实测；PCK 头格式 3/引擎 4.5.1；最小代码样例对目标 DLL Release 编译通过 |

公开文档和最新主分支可能与实际安装错位。记录来源是为了快速重新核验，不是冻结生态版本。

起步技能在 Windows 核对了环境发现、发布包与部署副本的哈希及脚本检查。v0.114.0 复验从解压后的技能包编译最小样例，在隔离的 Windows 实例中确认原生加载器调用初始化函数并加载主菜单。这个样例只覆盖代码加载。资源包实际加载、macOS/Linux 路径与工坊上传需要各自验证。
