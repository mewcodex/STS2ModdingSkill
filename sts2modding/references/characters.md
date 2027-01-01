# 角色 mod 与视觉实现

本页处理选人设置、角色场景、Spine、命中框和充能球。选人列表缺角色、图鉴打不开或结局异常时，直接查[注册与事件接入](character-integration.md)。

## 从角色的核心玩法开始

确定首战要展示的[核心动作](character-design.md#先写玩家的动词)，用初始遗物或起始牌演示。常驻状态显示当前输入，牌面、高亮或选择界面显示下一步能兑现的结果。给玩家一个能触发和一个外观相近却不能触发的局面，请他们先预测再出牌。首批奖励展示不同的抓取理由。见[首次接触验收](character-design.md#首次接触验收)。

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

先看项目所用框架接管了哪些入口。角色能出现在选人页时，图鉴筛选和原版进度仍有各自的注册与触发点。

- 选不到、开局失败或局内图鉴打不开，查[角色列表与图鉴筛选](character-integration.md#注册角色与独立卡牌图鉴页)。
- 精英、首领或通关时卡住，查[缺少 Epoch 或结局对白](character-integration.md#缺少专属-epoch-与事件台词时的处理)。
- 选人有文字，其他界面缺称谓或台词，查[角色文本与语言回退](tooltips.md#角色文本与语言回退)。

## 从选人页进入角色设置

先按参考界面走一次打开、修改、返回。若目标是可容纳多组设置的整页菜单，v0.115.0 可从选人页所在的 `NSubmenuStack` 压入一个 `NSubmenu`。全屏布局、滚动区域和返回键由这一页管理。确认弹窗适用于需要立即作答的单个问题。

- 在 `NCharacterSelectScreen.SelectCharacter` 更新后按实际角色重建入口。切换到无设置、未解锁或随机角色时移除旧入口。把按钮锚在信息面板上，验证长名称和窄画幅。
- 代码创建的子菜单加入当前栈节点，设置全屏锚点。在 `_Ready` 中放入名为 `BackButton` 的原生返回按钮，调用 `ConnectSignals()`。用 `Push` 和 `Pop` 往返。返回会重新显示原选人页，再次初始化选人大厅可能重置选择。
- 可借用原版设置行的标签样式和 `settings_tickbox.tscn` 视觉节点。勾选行为绑定自己的配置。直接复制整行可能连同原版设置写入、悬停说明和指向相邻行的焦点路径一起带过来。
- 以模组、角色和稳定选项键保存本地偏好。保存失败时恢复控件原值。会影响战斗的规则要明确何时生效，随本局保存，并按项目的联机协议同步。纯显示选项可独立生效。

最小复验从选中角色开始。打开设置，折叠再展开一组，修改开关，返回后检查选中角色和原版偏好，再次打开核对勾选值。长列表另测滚动到末项后用键盘返回。若验证只发出了控件信号，报告里注明尚未覆盖鼠标命中或物理按键。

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

此表供新角色验收或定位具体问题。日常维护按[验证选择表](verification.md#验证选择表)挑选受影响的一项或几项。已有同条件记录就复用，未声明的输入模式和多人支持不会自动成为交付项。

| 范围 | 实际观察 |
| --- | --- |
| 内容 | 初始手牌/遗物、奖励池、商店、移除/变化牌、升级、卡牌图鉴 |
| 视觉 | 角色选择、进入战斗、待机/攻击/施法/受击/死亡、地图/休息点/商店。攻击音画见[战斗音效与动效](resources.md#战斗音效与动效) |
| 输入 | 按项目承诺验证鼠标、纯键盘或手柄。确认目标切换、取消、回合结束与 Bounds |
| 多人 | 远端角色颜色/目标线/位置，多名同角色，随机选择、房主与客户端 |
| 持久化 | 开新局、保存退出、重启续局、历史/统计；新增字段的迁移 |
| 附加机制 | 自定义 orb/stance/召唤物/独有资源的状态和同步；角色专属先古互动 |

本机旧端口包含大量针对当时游戏与素材的补丁，适合研究原理和诊断路径；不能直接当当前通用角色模板。
