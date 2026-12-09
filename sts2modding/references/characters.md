# 角色 mod 与视觉实现

## 从角色的核心玩法开始

- 用一句话写清玩家做什么、会发生什么。若机制的乐趣来自取舍，再写清两边各有什么价值。让一张起始牌或初始遗物在第一场战斗就展示核心反馈。移植或重制时，先记录采用的原版实装、设计稿及明确要改的规则。
- 先定义玩家可见的结算单位。多意图、连击、换位、延时等机制要写清对象、时点、计数与清除。用一个常见局面和一个边界局面验证牌面能否预测牌效。
- 首批奖励用少量有不同抓取理由的牌检验扩展空间，例如处理眼前压力、接续牌序或支撑长战。卡面从同版本原版近例找句式，正文写影响结算的规则，悬浮提示解释共用关键词。第一次从选人走到奖励时，观察玩家能否发现机制并看懂一张配合牌。

原型完成后，按任务查阅 [角色卡池](card-pools.md)、[路线试玩](playtesting.md)或[角色模组设计与制作手册](character-manual.md)。手册涵盖完整角色的机制、卡名和文案、人设与卡图、Spine、验证与发布。

机制改变下一步的费用或候选时，用初始遗物或起始牌在首战展示变化。常驻状态显示当前输入，牌面、高亮和选择界面显示下一步可兑现的效果。给首次接触的玩家一个可触发和一个同样外观却不可触发的手牌局面，请他们先预测再出牌。样本见[手册的首次接触验收](character-manual.md#首次接触验收)。

## 分开确定玩法角色和显示方案

角色不是一张立绘。先确定 CharacterModel、初始卡组/遗物、卡/遗物/药水池与角色注册，再接选择页、战斗、地图、休息点、商店、结算等显示。只替换原版角色外观时，不必建立一个新 CharacterModel。

| 方案 | 适合 | 工作量来源 |
| --- | --- | --- |
| BaseLib 角色模板 + PlaceholderCharacterModel | 先验证角色玩法 | 复用已有视觉占位，逐项换为自有资源 |
| 原生 CharacterModel + 明确注册补丁 | 维护原生实现、特定兼容需求 | 需自己处理角色列表、卡池、选择界面、解锁与缓存 |
| RitsuLib 角色/内容注册 | 已采用该库的工程 | 按实际运行版本查 content pack、生命周期和资源集成 |

选择依据是目标与已有工程，不要求所有角色同时依赖 BaseLib/RitsuLib。不要把 `ModelDb.AllCharacters` 的本地数组补丁或某个旧 Watcher port 的 helper 当成角色开发通则。

推荐看 [角色模板源文件](https://github.com/Alchyr/ModTemplate-StS2/blob/55ca2c606e6c78dd39689a5cf979b243a49652e7/content/CharacterModTemplate/CharModCode/Character/CharMod.cs)、[CustomCharacterModel](https://alchyr.github.io/BaseLib-Wiki/docs/models/custom-character.html)。PlaceholderCharacterModel 允许先复用原版角色资源；它是库提供的起点，之后应按需补全视觉。

## 最小可玩纵切

1. 新角色在目标选择界面出现并能开始一局；角色 ID、解锁状态和初始对象有效。
2. 初始卡组能抽到并打出，角色卡池能产生预期奖励；初始遗物与资源系统工作。
3. 战斗 visual 能创建，命中框、选中、意图/说话位置正常；先占位即可。
4. 完成战斗、选奖励、进下个房间，保存退出后能继续。
5. 再逐项完成选择背景/过场、图标/地图标记、能量球、休息点/商店、美术/音效、死亡/胜利/多人展示。

这是一条缩短反馈时间的建议路线，不是卡组数量或美术风格要求。模板的 Strike/Defend 数量、70 HP、战士占位都不是游戏标准。

## 选人、图鉴与原版进度

以下入口以 v0.114.0 为例。先确认框架版本已提供哪些注册或兼容逻辑，再补项目缺少的部分。

注册入口通过后，再查 `ModelDb.AllCharacters` 被用于哪些原版进度统计。v0.114.0 的恐惧模式解锁涉及逐角色进阶。额外角色可能改变要求的角色集合。用接近解锁条件的独立档对照，额外模式则要实际选人并核对开局角色。 [手册的角色与进度案例](character-manual.md#缺少专属-epoch-与事件台词时的处理)

| 入口 | 实现与最小验证 |
| --- | --- |
| 角色与选人 | 在模型 ID、序列化映射和卡池缓存建立前登记角色、池和初始内容。独立实现还需让 `ModelDb.AllCharacters` 枚举到角色，并按 `ModelId` 去重。用新档实际选人，再验证重启续档 |
| 角色卡牌图鉴 | 独立实现可在 `NCardLibrary._Ready` 完成后补 `NCardPoolFilter`、角色到按钮映射及按钮到单池谓词，沿用原版切换刷新。局内 `OnSubmenuOpened` 按当前角色查映射，须与主菜单入口分别验证。再区分未解锁、未发现及 `ShouldShowInCardLibrary` |
| 专属 Epoch 未制作 | 确认 `ObtainCharUnlockEpoch` 和 `CheckFifteenElitesDefeatedEpoch`、`CheckFifteenBossesDefeatedEpoch` 对该角色有缺省处理。首场精英或首领胜利就可能到达检查。保持外层胜利、统计和奖励流程原样 |
| 建筑师结局 | 无专属会话时该版本仍给「继续」，原生 `WinRun` 可能读空台词的 `EndAttackers`。若沿用无对话流程，按角色与缺台词条件回退到原生胜利结算。制作专属会话时，用角色 ID 关联台词，实测首次、重复通关及翻译回退，确认胜利画面和胜场记录 |

## 场景与动画选项

| 显示方案 | 如何接入 | 常见失败 |
| --- | --- | --- |
| 静态立绘 | BaseLib `NodeFactory<NCreatureVisuals>.CreateFromResource` 或合规视觉 scene | 图片能读但缺 Bounds/anchor，或根本没返回 NCreatureVisuals |
| Godot scene / AnimationPlayer / AnimatedSprite2D | 通过视觉工厂或自定义 NCreatureVisuals 子类，绑定游戏 animator 的实际触发 | 只播放了 idle，没有处理 attack/hit/dead 等状态 |
| 原版 Spine 换皮 | 保持 skeleton/atlas attachment 对应关系，替换相关纹理 | 任意改 atlas 布局导致贴错块，或 Spine 版本不符 |
| 新 Spine 动画 | 匹配导出格式和游戏原生扩展，设置状态映射 | 普通 Godot 找不到扩展类型；动画名/过渡不匹配 |
| 3D 模型或 Blender 渲染方案 | 按目标设计渲染进 2D 视觉节点/viewport，仍满足游戏接口 | 把 glTF 直接放进 Spine 路径，缺脚本/光照/相机/生命周期 |

Godot 能播放某个动画不等于 STS2 已接好角色生命周期。原版视觉使用 MegaSpine/MegaSprite 等包装，不要从方法名中推断 raw Spine API。引用该版本的 `CharacterModel.GenerateAnimator` 和类似原版角色，确认 idle、attack、cast、hit、dead 的名字、持续时间、回到 idle 的条件。

[BaseLib Creature Visuals](https://alchyr.github.io/BaseLib-Wiki/docs/scenes/creature-visuals.html) 提供静态图片、场景转换、自定义子类等方式；[The Engineer](https://github.com/r2Nexus/The-Engineer) 可作为非原版动画研究入口。不能从示例仓库名称推断它兼容当前版本。

## 用同条件实机截图对照角色比例

在相同视口、房间、渲染比例和机位分别截新角色与两三个原版角色。选人页看轮廓、文字区域和遮挡，战斗看头身比、脚底对齐和可见体量，同时量 `Bounds`，确认命中框、意图/说话锚点与实际立绘吻合。动作从同一场景观察待机、攻击、施法、受击、死亡及回到待机。若商店或休息点各用不同节点和比例，也分别观察。实测尺寸可帮助校准个案，最终以视口中与其他角色的相对大小为准。

参考原版和同类角色模组时，提取可复用的构图、对比度、细节密度和缩略图可读性。用授权角色参考固定脸、发型、服装轮廓与标志部件，并用同一角色规范核对卡图、Spine、选人背景和图标。先在实际卡面缩小检查读图，避免为单张插画的细节牺牲整套一致性。发布需要的来源、授权范围和署名见 [工坊素材与描述](workshop.md#素材与描述)。

## NCreatureVisuals 节点契约

下表对照 v0.114.0 的 `NCreatureVisuals._Ready`。直接构造视觉节点或使用库工厂时，都查最终场景实际提供哪些节点。

| unique 路径 | 类型 | 作用 |
| --- | --- | --- |
| `%Visuals` | Node2D | 视觉主体 |
| `%Bounds` | Control | 命中框/尺寸 |
| `%IntentPos` | Marker2D | 意图位置 |
| `%CenterPos` | Marker2D | 特效生成锚点 |
| `%OrbPos` | Marker2D，可选 | 充能球布局锚点，缺省使用 `%IntentPos` |
| `%TalkPos` | Marker2D，可选 | 说话位置 |
| `%PhobiaModeVisuals` / `%FormVfx` | Node2D / Control，均可选 | 替代视觉 / 形态特效 |

名称一致还不够：`%Name` 依赖 `unique_name_in_owner` 和正确 owner/scene 作用域。用代码创建节点时需要保持正确树结构；把一个 Sprite2D 改名为 Bounds 不能满足 `GetNode<Control>`。

DLL 中的自定义 C# scene 脚本需按工程注册到 Godot。编辑器看不到外部程序集脚本时，可以使用库的 NodeFactory 转换，或自己的 `[GlobalClass]` 子类；不要为修编辑器显示把原版整个 src 复制到模组里。参见 [开发入口](development.md)。

### 充能球的位置与交互

跟踪 `NCreatureVisuals.OrbPosition` 到 `NCreature` 设置管理器坐标的地方，再看 `NOrbManager.TweenLayout`。在 v0.114.0 中，管理器位置受立绘缩放影响，各槽按容量和本地或远端身份重新计算圆弧。单槽的球也相对锚点偏移。用实机截图调整场景坐标，尤其是采用宽大的手持物或不同的站姿时。

先看开局容量下的首个球及其提示，再用常见多槽和设计上限看整排。变更槽位、满槽再充能触发激发时，观察位置、焦点和动画。确认球、意图、血条与格挡、角色手持物和相邻角色的相对位置。支持联机时抽查远端布局。球在正确位置但图标缺失时，回查该球模型、预载路径与 PCK，分别保留位置和资源证据。

## 角色测试面

| 范围 | 实际观察 |
| --- | --- |
| 内容 | 初始手牌/遗物、奖励池、商店、移除/变化牌、升级、卡牌图鉴 |
| 视觉 | 角色选择、进入战斗、待机/攻击/施法/受击/死亡、地图/休息点/商店。攻击音画见[战斗音效与动效](resources.md#战斗音效与动效) |
| 输入 | 按项目承诺验证鼠标、纯键盘或手柄。确认目标切换、取消、回合结束与 Bounds |
| 多人 | 远端角色颜色/目标线/位置，多名同角色，随机选择、房主与客户端 |
| 持久化 | 开新局、保存退出、重启续局、历史/统计；新增字段的迁移 |
| 附加机制 | 自定义 orb/stance/召唤物/独有资源的状态和同步；角色专属先古互动 |

本机旧端口包含大量针对当时游戏与素材的补丁，适合研究原理和诊断路径；不能直接当当前通用角色模板。
