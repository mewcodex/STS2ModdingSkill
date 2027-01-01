---
name: sts2modding
description: 开发、维护、调试和发布《杀戮尖塔 2》（STS2）模组。适用于修改卡牌、角色、资源、兼容性与构建流程，以及设计评审和定向验证。单纯游玩或写试玩评价时无需启动开发流程。
---

# STS2 模组开发

## 先确定改动范围

- **已有项目**先看适用的项目约定、相关实现和最近有效的证据。沿用其架构与构建入口。修一张牌时先找该模型和相近实现，缺什么再查什么。不默认盘点全池、重做环境调查或引入新框架。
- **新项目**先核对目标游戏与依赖，选能跑通核心机制的最小原型。新机器可用 `scripts/discover_sts2.py --brief`。完整移植先找专属界面、特殊输入与规则例外。
- **只问机制或要求评审**，用相应版本的源码、日志或实战记录回答。设计建议不自动变成改动要求。复用对应版本的反编译或资源缓存，遇到热修差异看 commit 或程序集哈希。

## 验证和交付

**默认只做定向验证。** 选择能区分改动前后的一项检查。文案看相关键和占位符，数值看模型及适用的升级差异，逻辑修复用原问题复现，视觉问题看对应界面。仅对改变的边界、依赖或调用者追加检查。已能回答本次问题且没有具体未覆盖风险时停止测试。

用户要求完整测试时按要求完成。否则只有定点验证无法界定系统性影响才扩大，先说明原因。不要自动启动游戏、跑整局、全套回归或重复验证同一候选。细分场景见[验证选择表与停止条件](references/verification.md)。

- 先看项目脚本是否已编译、打包或部署。按约定完成交付，不重复执行。部署比对可用 `scripts/check_package.py <候选目录> --compare-to <已安装模组目录> --brief`。
- 已授权本地更新且 PCK 未变时，保留已安装的 PCK，只替换变化的 DLL、清单等文件。需要替换已挂载的 PCK 时等游戏正常退出。磁盘更新与运行中实际生效分开说明。
- 保护玩家进度和其他会话。测试用隔离环境，结束后关闭自己启动且不再需要的实例。发布需有相应授权。只报告实际验证过的结果和关键限制。
- **工坊上传以本次成功回执为准。** 新发布或更新成功后，记录条目 ID，报告「已提交」即结束上传步骤。默认不查线上状态、公开页或订阅包，不等待审核，不因旧版仍可见而重传。仅在用户明确要求时另查[审核或分发](references/workshop.md#提交与审核的验收)。

## 容易误判的边界

- STS2 使用 Godot/C#。接口签名与行为以目标版本的类型、调用者和原版近例为准。BaseLib、RitsuLib 按项目选用。卡面文案先找同版本同语言的原版句式。
- 注册须早于模型缓存和序列化映射。不要为日志提前枚举全部模型。生成牌用当前作用域和游戏命令，避免改写共享定义。
- 磁盘安装目录不能推出包内路径。资源问题从请求的 `res://` 路径、导入映射和实际资源类型排查。

## 按需读取

从最相关的一行选具体小节。已有证据足够时无需展开链接。长文先搜标题或符号。

| 任务 | 参考 |
| --- | --- |
| 安装、版本、API | [环境](references/environment.md) · [ILSpy 与 GDRE](references/reverse-engineering.md) · [依赖与来源](references/sources-and-libraries.md) |
| 构建、加载、故障 | [构建与部署](references/development.md#构建到真正生效) · [调试](references/debugging.md) · [按症状查](references/faq.md) · [最小代码模组](assets/minimal-code-mod) |
| 改卡与结算 | [单卡实现](references/card-implementation.md#改一张牌要看哪些地方) · [触发与复制](references/combat-mechanics.md) · [状态与联机](references/state-and-multiplayer.md) |
| 角色与移植 | [项目范围](references/project-scope.md) · [选人与场景](references/characters.md) · [图鉴与先古](references/character-integration.md) · [专属遗物与描边](references/character-integration.md#角色专属遗物与图鉴描边) · [先古与建筑师对话](references/character-integration.md#先古之民与建筑师对话) · [事件与遗物差分](references/character-integration.md#事件与遗物的角色差分) · [版本迁移](references/version-migration.md) |
| 文案与美术 | [卡面与耗能](references/localization.md) · [提示与导出](references/tooltips.md) · [卡图](references/card-art.md) · [资源加载](references/resources.md) · [动画](references/animation.md) |
| 设计与平衡 | [核心玩法](references/character-design.md) · [构筑分化](references/pool-design.md#同一组奖励何时会换选) · [单卡](references/card-design.md) · [卡池分析](references/card-pools.md) · [实战诊断](references/playtesting.md#从战报定位设计问题) |
| 发布与交接 | [工坊](references/workshop.md) · [交付](references/handoff.md) · [角色手册索引](references/character-manual.md) |
