# STS2 Modding Skill

用于新建、维护和发布《杀戮尖塔 2》模组。在 Codex 中使用时，将整个 `sts2modding` 文件夹复制到个人技能目录，再用 `$sts2modding` 调用。

## 从哪里开始

- 修改已有项目或排查问题，从[技能入口](sts2modding/SKILL.md#按需读取)选一项任务。已有证据够用时只做[定向验证](sts2modding/references/verification.md#验证选择表)。
- 设计或制作完整角色，按[手册的 14 章目录](sts2modding/references/character-manual.md#目录)查阅。每章围绕具体问题组织，原有分节链接仍可使用。
- 常用专题包括[版本迁移](sts2modding/references/version-migration.md)、[构建与部署](sts2modding/references/development.md#构建到真正生效)、[卡池统计](sts2modding/references/card-pools.md#卡池成分分析)和[奖励雷同的诊断](sts2modding/references/pool-design.md#奖励雷同怎么查)。

## 维护这个技能

`SKILL.md` 负责选择任务和共用边界。具体规则、反例和版本差异集中写在对应专题，其他章节链接到该节。新增案例通常只需更新专题。出现新的独立任务时再调整入口。移动章节时保留旧标题的锚点。

在仓库根目录运行 `python -B -m unittest discover -s tests`，检查本地链接、章节定位、专题可达性和随包工具。提交前从用户问题出发试查一次，确认能定位到实际做法。
