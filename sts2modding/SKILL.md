---
name: sts2modding
description: 开发、维护、调试和发布《杀戮尖塔 2》（STS2）模组。适用于修改卡牌、角色、资源、兼容性与构建流程，以及设计评审和定向验证。单纯游玩或写试玩评价时无需启动开发流程。
---

# STS2 模组开发

## 先确定改动范围

只问机制或评审时，用对应版本的源码、日志或实战证据回答，保留项目原状。维护已有项目先查相关实现、项目约定和最近有效的证据，沿用现有架构和构建入口。

## 按需读取

按问题选一行。只在遇到关联问题时展开其他专题。完整角色项目见[分章手册](references/character-manual.md#目录)。

### 维护与排错

| 问题 | 查阅位置 |
| --- | --- |
| 改单卡数值、升级或触发顺序 | [单卡实现](references/card-implementation.md#改一张牌要看哪些地方) · [结算时点](references/combat-mechanics.md) |
| 改卡名、描述、简中空格或耗能符号 | [卡面文案](references/localization.md) · [匿名改写](references/wording-examples.md) |
| 关键词、悬停、发光或预览异常 | [引用与高亮](references/development.md#引用关键词与卡面高亮) · [动态提示](references/tooltips.md) |
| 牌不出现、抽错池或变化结果不对 | [卡牌分类与候选入口](references/card-pools.md#卡牌分类与真实候选入口) |
| 复制后相互影响、读档丢失、联机不同步 | [实例、存档与联机](references/state-and-multiplayer.md) |
| 卡图缺失、PCK 路径或战斗音画异常 | [资源加载与音效动效](references/resources.md) |
| 报错、卡住或模组没加载 | [按症状查](references/faq.md) · [对照日志](references/debugging.md) |
| 版本或 API 变化 | [版本迁移](references/version-migration.md) · [ILSpy 与 GDRE](references/reverse-engineering.md) |

### 新建、设计与评审

| 任务 | 查阅位置 |
| --- | --- |
| 新建工程或完整移植 | [工程起点](references/development.md#选择起点) · [专属界面与规则例外](references/project-scope.md#开工前确认模组的特殊性) |
| 评审角色机制和成型体验 | [核心玩法](references/character-design.md) · [设计冲突](references/design-review.md) |
| 奖励雷同、流派难凑 | [区分供给与用途](references/pool-design.md#奖励雷同怎么查) · [卡池成分分析](references/card-pools.md#卡池成分分析) |
| 设计或重做单卡 | [单卡职责与改写](references/card-design.md) |
| 角色注册、图鉴、先古、建筑师结局或遗物 | [角色接入与事件](references/character-integration.md) |
| 选人、设置、Spine 或充能球 | [场景与节点](references/characters.md) · [战斗界面](references/animation.md) |
| 人设、卡图或立绘 | [美术设计](references/card-art.md) |
| 评估强度或分析战报 | [试玩方式](references/playtesting.md#先选要回答的问题) · [证据可信度](references/playtest-evidence.md) |

## 容易误判的边界

- STS2 使用 Godot/C#。按[目标环境](references/environment.md)复用同版缓存，热修查 commit 或程序集哈希。核对接口时看调用者，写卡面时找同语言原版近例。
- 新项目先做最小原型，按需选[依赖](references/sources-and-libraries.md)或[代码样例](assets/minimal-code-mod)。注册早于模型缓存和序列化映射，避免为日志提前枚举模型。生成牌用当前作用域和游戏命令，保护共享定义。查资源从实际 `res://` 请求与导入映射开始。

## 验证和交付

- **默认[定向验证](references/verification.md#验证选择表)**，复用同条件证据。仅在用户要求或定点检查无法界定系统性影响时扩大，主动扩大前说明原因。不例行启动游戏或跑整局。实机测试隔离进度，结束后关闭自己启动且不再需要的实例。
- **[构建与本地部署](references/development.md#构建到真正生效)** 先查脚本已做哪些步骤。已获授权且 PCK 不变时，游戏运行中也立即部署变化的 DLL 和清单，保留原 PCK。需要替换已挂载的 PCK 时等游戏正常退出。磁盘更新和进程实际加载分开报告。
- **[卡面 PDF 与卡表](references/tooltips.md#卡面导出与审阅稿)** 用游戏展开后的原文。[版本交接](references/handoff.md)说明实际验证范围与已知限制。
- **[工坊发布](references/workshop.md)** 需有授权。记录本次成功回执和条目 ID，报告「已提交」即结束。默认不查线上审核、公开页或订阅包，不因旧版可见而重传。仅在用户明确要求时另查[审核或分发](references/workshop.md#提交与审核的验收)。
