---
name: sts2modding
description: Slay the Spire 2（STS2、杀戮尖塔 2）模组开发的起步技能，涵盖环境搭建、最小可运行模组、角色原型、卡池设计、平衡性测试、构建与工坊流程。维护、调试或迁移成熟模组时，优先使用项目自身的架构和流程。
---

# STS2 Modding 起步指南

帮助初次接触 STS2 modding 的 agent 或开发者，从环境准备走到第一个能被游戏加载并验证的模组。使用目标安装的代码与资源确认 API，不把某个项目的目录、脚本、库或习惯当成游戏标准。

## 适用范围

- 新建模组或角色原型时，按下面的路线建立可运行基线，再按任务查阅专项参考。
- 接手成熟项目时，先读项目的 `AGENTS.md`、文档、构建与测试入口。按需查本技能的相关参考，沿用项目的开发流程。

移植模组或把完整设计稿做成实装时，开工先盘点专属界面、被改写的原版入口和规则例外。比对来源版本的实装、文本和依赖，或从设计稿找出缺少交互定义的地方。先确认预期行为和实现路径，让最小原型覆盖关键差异，再估算完整卡池和资源的制作量。详见[开工前确认模组的特殊性](references/character-manual.md#开工前确认模组的特殊性)。

## 先建立可验证的基线

1. 确认工作目录、相关工程说明、目标 Steam 分支、`release_info.json`、`sts2.dll` 来源和运行时依赖。已有相同版本的反编译/解包缓存时直接复用。新机器先读 [环境与路径](references/environment.md)，运行只读的 `scripts/discover_sts2.py`。
2. 按任务选资料。修一个补丁时，从相关类型、调用点和当前日志开始，按缺少的证据补取反编译结果。
3. 找目标版本中最接近的原版实现，连同调用者、相关 Cmd、模型与资源路径一起看。需要源码/素材时读 [GDRE 与 ILSpy](references/reverse-engineering.md)。网上示例的签名必须与本地 DLL 核对。
4. 新建工程选择 [开发与构建](references/development.md) 中的合适路线；已有早期原型则沿用其构建/部署入口，先确认它会写到哪里。完成一条可见的最小功能链，再扩展功能。
5. 编译、资源打包、部署、启动与行为验证分别记录结果。用 `scripts/check_package.py` 检查包和部署副本。回归先覆盖改动进入游戏的正常路径和一项关键边界，按受影响的存档、联机、界面或版本追加验证。用启动日志确认实际加载路径，再用相应入口验证行为。

## 按任务读取

| 当前工作 | 参考 |
| --- | --- |
| 找安装、模组、存档、日志、版本与工具 | [environment.md](references/environment.md) |
| 反编译、资源恢复、建立原版代码检索路线 | [reverse-engineering.md](references/reverse-engineering.md) |
| 新建模组、manifest、模型注册、Harmony、构建部署 | [development.md](references/development.md) |
| 新建角色卡池、拆分大型效果分派、维护单卡 | [单卡独立实现与共享机制](references/character-manual.md#单卡独立实现与共享机制) · [C# 示例](references/character-manual.md#单卡示例) · [重构核对](references/character-manual.md#拆分已有卡池时保留行为) |
| 引用关键词、悬停、升级着色与条件高亮 | [本地化与卡面显示](references/development.md#引用关键词与卡面高亮) |
| 角色译文缺失、切换语言后混用两种语言 | [角色文本与语言回退](references/character-manual.md#角色文本与语言回退) |
| 「能量」与「耗能」、增减费、回能的图标写法 | [能量与耗能的写法](references/character-manual.md#能量与耗能的写法) |
| 卡图、PCK、atlas、缓存、音效与动效 | [resources.md](references/resources.md) |
| 角色原型、选人与图鉴、Epoch 与结局、Spine 与充能球挂点 | [characters.md](references/characters.md) |
| 角色设置、先古奖励、初始遗物升级与公共功能包 | [设置页](references/characters.md#从选人页进入角色设置) · [先古奖励](references/character-manual.md#先古奖励与初始遗物升级) · [内置公共程序集与同名状态](references/version-migration.md#多个模组内置同一功能包) |
| 移植或实现完整设计稿、专属 UI、原文与实装冲突 | [手册的开工检查](references/character-manual.md#开工前确认模组的特殊性) |
| 角色机制、[单卡设计](references/character-manual.md#先定单卡职责)、卡面文案、美术与发布 | [角色模组设计与制作手册](references/character-manual.md) |
| 看社区模组演示、实况、源码和发布包，记录设计样本与 credit | [手册的调研与参考](references/character-manual.md#2-调研与参考) |
| 卡牌分类、[卡池成分分析](references/card-pools.md#卡池成分分析)、扩池、X 费与先古牌 | [card-pools.md](references/card-pools.md) |
| 移植原文与实装分歧、触发时点、实机选牌错位 | [裁定来源差异](references/character-manual.md#移植时怎样裁定原文与实装的分歧) · [触发条件](references/character-manual.md#跨代引擎中容易看错的触发条件) · [选牌与高亮](references/debugging.md#选牌高亮与兼容性异常) |
| 抽牌溢出、复制、触发次数、临时生命 | [抽牌与复制](references/character-manual.md#连续抽牌选取与复制的顺序) · [触发单位](references/character-manual.md#同名状态出牌次数与命中次数) · [承伤与离场](references/character-manual.md#伤害临时生命与非胜利结算) |
| 玩家觉得几张牌作用相同、越打越缺攻防 | [用同一手牌比较原版效果](references/character-manual.md#用同一手牌比较最近的原版效果) · [按对象分析消耗](references/card-pools.md#卡池成分分析) |
| 从 v0.114 升至 v0.115、维护跨版本支持或迁移文本覆盖 | [版本迁移](references/version-migration.md) · [旋律的失去与重新获得](references/version-migration.md#旋律可以在同一回合失去并重新获得) |
| 流派混搭、关键牌难凑、自动出牌互相挤占 | [借用另一种打法的组件](references/character-manual.md#借用另一种打法的组件) · [奖励能否凑齐](references/card-pools.md#两张牌能否及时凑齐) · [自动出牌的优先级](references/character-manual.md#自动出牌会挤掉什么) |
| 开局很强，打长战却反复失守 | [定位连续防守的缺口](references/playtesting.md#定位连续防守的缺口) |
| 查卡牌强度与抓取体验、按路线预算构筑、手打高进阶首领 | [playtesting.md](references/playtesting.md) |
| 不加载、崩溃、卡死、断点、控制台、运行时探针 | [debugging.md](references/debugging.md) |
| 回合与选牌时点、承伤、随机数、联机恢复与复制 | [state-and-multiplayer.md](references/state-and-multiplayer.md) |
| 准备或更新创意工坊条目、判断提交与审核状态 | [workshop.md](references/workshop.md) |
| 选择参考库、教程和示例工程 | [sources-and-libraries.md](references/sources-and-libraries.md) |
| 按症状快速定位 | [faq.md](references/faq.md) |

## 高价值约束

- **角色先做一场能说明机制的战斗。** 用一句话写清角色的玩法，让起始牌或遗物在首战展示机制如何运作。跑到第一次奖励再扩池，卡面从同版本原版近例找句式。
- **版本有出处。** 示例中的版本是各自的验证基线。实现前核对目标游戏和依赖版本，以及编译和启动实际使用的游戏文件。
- **使用真实 API。** STS2 是 Godot/C#，不是 STS1 的 Java/ModTheSpire。`CardModel`、`DynamicVar`、`PlayerChoiceContext`、游戏 `*Cmd` 才是这里的出发点。不要把旧笔记中的 `Game.Cards`、`CardRegistry.Register` 或伪 `OnUse` 示例当作已验证接口。
- **尊重初始化与实例生命周期。** 注册必须赶在相关模型缓存/序列化映射建立之前。不要为日志而提前枚举全库。运行中生成卡牌使用游戏的 scope/命令，不直接修改 canonical 模型；复制、预览、存档、联机要各自确认。
- **区分磁盘与虚拟路径。** 磁盘 `mods/MyMod/MyMod.pck` 不意味着包内资源在 `res://mods/MyMod/`。从代码请求的路径反查 PCK 条目、导入映射及实际资源类型。
- **依赖按需求选择。** 原生加载器即可加载模组；BaseLib、RitsuLib、公共化工具都是可选方案。采用某个库时同时核对编译依赖、运行时 manifest 和实际加载版本。
- **PCK 不变时立即部署。** 原样保留已安装的 PCK，只更新有变化的 DLL、清单等文件。游戏正在运行也照常执行，无需等待退出、要求重启或打断当前对局。磁盘更新后核对文件。新版由下一次启动加载，实际载入另记。详见[构建与部署](references/development.md#构建到真正生效)。
- **工坊提交与审核分别记录。** 常规上传以工具回执和目标 ID 验收。确需了解审核结果或原因时，使用新版官方上传器的 `status` 和原上传工作区，见[工坊验收流程](references/workshop.md#提交与审核的验收)。
- **行动范围跟随请求。** 开发指南不自动授权发布到工坊、修改用户进度或终止其正在玩的进程。已有明确部署/上传授权时，在对应范围完成准备和执行，不重复索要同一授权。调试报告要说明实测范围与尚未运行的场景。

设计角色时先[用起始牌试出玩法](references/character-manual.md#用起始牌试出玩法)，再看[成型后还要决定什么](references/character-manual.md#成型后还要决定什么)。改一张牌时按[单卡职责](references/character-manual.md#先定单卡职责)验收。遇到固定打法或强度争议，先[从战报定位设计问题](references/playtesting.md#从战报定位设计问题)，把角色本身、开局奖励和操作选择分开。

## 附带工具与样例

- `scripts/discover_sts2.py`：Python 3.10+ 标准库，只读发现 Steam 库、游戏版本、程序集、PCK 头、模组、存档目录和日志文件；不会启动游戏或读取存档正文。
- `scripts/check_package.py`：静态检查产物命名、manifest、缺失文件、重复 ID、PCK 基础头、Workshop 工作区；可按 SHA-256 对比部署副本。不能替代 Godot 资源加载和游戏内测试。
- [assets/minimal-code-mod](assets/minimal-code-mod)：可编译的原生加载器最小代码入口，不依赖 BaseLib，不自动部署。只用于验证代码加载；新增内容应选当前兼容的内容/角色模板。

维护本技能时，先说明换一个角色后，这条经验还能帮助开发者作什么判断。角色独有的演出、专名与实现约定留在项目文档。教学案例用中性指代和简短片段，保留原版术语。技术定位、命名审稿和卡面原文导出按任务使用真名。见[教学案例匿名](references/character-manual.md#教学案例匿名)。
