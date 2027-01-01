# 杀戮尖塔角色模组设计与制作手册

这是角色项目的分章手册。按手头问题选一章，分发时保留整个技能目录。维护已有模组可直接从[技能入口](../SKILL.md#按需读取)定位改动，测试范围见[验证选择表](verification.md#验证选择表)。

## 目录

| 章节 | 要回答的问题 | 查阅位置 |
| --- | --- | --- |
| 1 接手项目 | 哪些规则、界面或输入需要专门实现？ | [立项与移植](project-scope.md) · [特殊机制任务单](templates.md#特殊机制任务单) |
| 2 调研 | 设计稿、旧版实现和玩家理解有冲突怎么办？ | [参考与取证](project-scope.md#2-调研与参考) · [移植裁定](project-scope.md#移植时怎样裁定原文与实装的分歧) |
| 3 核心机制 | 玩家首战能做什么，成型后还会改变打法吗？ | [核心玩法](character-design.md) · [首次接触验收](character-design.md#首次接触验收) |
| 4 卡池与单卡 | 牌池缺什么，奖励为什么雷同？ | [流派供给](pool-design.md) · [成分统计](card-pools.md#卡池成分分析) · [单卡职责](card-design.md) |
| 5 卡名 | 怎样命名，让玩家能区分、记住和检索？ | [卡名与风味](localization.md#5-卡名与风味) |
| 6 卡面 | 哪些信息写在正文，哪些放进提示？ | [描述与耗能](localization.md#6-卡面文案术语与提示) · [匿名改写](wording-examples.md) · [提示与预览](tooltips.md) |
| 7 美术 | 缩到卡面还能看出人物和动作吗？ | [人设与卡图](card-art.md) · [图集与资源](resources.md) |
| 8 角色表现 | 选人、Spine、战斗节点与音画如何配合？ | [角色场景](characters.md) · [动作与交互](animation.md) · [战斗音画](resources.md#战斗音效与动效) |
| 9 实现 | 模型怎样注册，牌效和状态归谁管理？ | [角色接入](character-integration.md) · [单卡结构](card-implementation.md) · [结算](combat-mechanics.md) · [存档与联机](state-and-multiplayer.md) |
| 10 验证与试玩 | 这份证据能证明结算正确、构筑成立还是强度足够？ | [试玩与战报分析](playtesting.md) · [测试器与证据](playtest-evidence.md) |
| 11 设计冲突 | 玩家反馈与设计目标不一致时怎么判断？ | [设计取舍](design-review.md) |
| 12 发布 | 怎样安装、提交并交代验证范围？ | [构建与部署](development.md#构建到真正生效) · [工坊](workshop.md) · [交接](handoff.md) |
| 13 模板 | 如何记录任务、卡牌、测试和候选版本？ | [按需取用模板](templates.md) · [候选自检](templates.md#候选交付自检) |
| 14 参考 | 哪些是可用的库，哪些是特定版本的案例？ | [依赖与来源](sources-and-libraries.md) · [案例与鸣谢](case-sources.md) |

## 原手册章节

<details>
<summary>展开分节直达链接，兼容旧版书签</summary>

### 角色立项与移植索引

- <a id="1-接手项目"></a>[1 接手项目](project-scope.md#1-接手项目)
- <a id="开工前确认模组的特殊性"></a>[开工前确认模组的特殊性](project-scope.md#开工前确认模组的特殊性)
- <a id="2-调研与参考"></a>[2 调研与参考](project-scope.md#2-调研与参考)
- <a id="怎么读演示实况和模组包"></a>[怎么读演示、实况和模组包](project-scope.md#怎么读演示实况和模组包)
- <a id="移植与重制的规则基线"></a>[移植与重制的规则基线](project-scope.md#移植与重制的规则基线)
- <a id="深度移植先验证哪些旧规则会丢"></a>[深度移植先验证哪些旧规则会丢](project-scope.md#深度移植先验证哪些旧规则会丢)
- <a id="移植时怎样裁定原文与实装的分歧"></a>[移植时怎样裁定原文与实装的分歧](project-scope.md#移植时怎样裁定原文与实装的分歧)


### 核心玩法与成型体验索引

- <a id="3-核心机制"></a>[3 核心机制](character-design.md#3-核心机制)
- <a id="先写玩家的动词"></a>[先写玩家的动词](character-design.md#先写玩家的动词)
- <a id="先分清强度和玩法"></a>[先分清强度和玩法](character-design.md#先分清强度和玩法)
- <a id="用起始牌试出玩法"></a>[用起始牌试出玩法](character-design.md#用起始牌试出玩法)
- <a id="资源用尽以后怎么接回去"></a>[资源用尽以后怎么接回去](character-design.md#资源用尽以后怎么接回去) · [同一份资源能兑现几次](character-design.md#同一份资源能兑现几次)
- <a id="成型后还要决定什么"></a>[成型后还要决定什么](character-design.md#成型后还要决定什么)
- <a id="让规则能被玩家预测"></a>[让规则能被玩家预测](character-design.md#让规则能被玩家预测)
- <a id="自动出牌会挤掉什么"></a>[自动出牌会挤掉什么](character-design.md#自动出牌会挤掉什么)
- <a id="记录与回滚类机制的边界"></a>[记录与回滚类机制的边界](character-design.md#记录与回滚类机制的边界)
- <a id="分清队伍状态与事件的结算单位"></a>[分清队伍状态与事件的结算单位](character-design.md#分清队伍状态与事件的结算单位)
- <a id="验证可扩展性"></a>[验证可扩展性](character-design.md#验证可扩展性)
- <a id="首次接触验收"></a>[首次接触验收](character-design.md#首次接触验收)
- <a id="让机制在操作前可见"></a>[让机制在操作前可见](character-design.md#让机制在操作前可见)


### 卡池结构与流派供给索引

- <a id="4-卡池与数值"></a>[4 卡池与数值](pool-design.md#4-卡池与数值) · [初始牌组](pool-design.md#初始牌组)
- <a id="卡牌身份候选入口与卡池改动"></a>[卡牌身份与候选入口](card-pools.md#卡牌分类与真实候选入口) · [变更已有卡池](card-pools.md#变更已有卡池)
- <a id="卡池成分分析"></a>[卡池成分分析](card-pools.md#卡池成分分析) · [奖励雷同怎么查](pool-design.md#奖励雷同怎么查) · [费用对照案例](pool-design.md#费用与奖励的对照案例)
- <a id="从图鉴到实际奖励"></a>[从图鉴到实际奖励](pool-design.md#从图鉴到实际奖励)
- <a id="判断流派供给与生成卡池的出率"></a>[判断流派供给与生成卡池的出率](pool-design.md#判断流派供给与生成卡池的出率)
- <a id="用过渡牌连接流派"></a>[用过渡牌连接流派](pool-design.md#用过渡牌连接流派)
- <a id="同一组奖励何时会换选"></a>[同一组奖励何时会换选](pool-design.md#同一组奖励何时会换选) · [第二张还值得拿吗](pool-design.md#第二张还值得拿吗)
- <a id="借用另一种打法的组件"></a>[借用另一种打法的组件](pool-design.md#借用另一种打法的组件)
- <a id="成长能让哪些旧牌变强"></a>[成长能让哪些旧牌变强](pool-design.md#成长能让哪些旧牌变强)


### 单卡职责与组合风险索引

- <a id="先定单卡职责"></a>[先定单卡职责](card-design.md#先定单卡职责)
- <a id="卡位重复时怎样改"></a>[卡位重复时怎样改](card-design.md#卡位重复时怎样改)
- <a id="同一资源怎样支撑不同的牌"></a>[同一资源怎样支撑不同的牌](card-design.md#同一资源怎样支撑不同的牌)
- <a id="用讽刺牌做反向审查"></a>[用讽刺牌做反向审查](card-design.md#用讽刺牌做反向审查)
- <a id="按实际用途检验卡位"></a>[按实际用途检验卡位](card-design.md#按实际用途检验卡位) · [整手收益](card-design.md#一张牌实际能省多少生命)
- <a id="用同一手牌比较最近的原版效果"></a>[用同一手牌比较最近的原版效果](card-design.md#用同一手牌比较最近的原版效果)
- <a id="检查一张牌包办了什么"></a>[检查一张牌包办了什么](card-design.md#检查一张牌包办了什么)
- <a id="检查可重复的出牌循环"></a>[检查可重复的出牌循环](card-design.md#检查可重复的出牌循环)


### 卡名、卡面正文与耗能索引

- <a id="5-卡名与风味"></a>[5 卡名与风味](localization.md#5-卡名与风味)
- <a id="6-卡面文案术语与提示"></a>[6 卡面文案、术语与提示](localization.md#6-卡面文案术语与提示)
- <a id="教学案例匿名"></a>[教学案例匿名](localization.md#教学案例匿名)
- <a id="先找同类原版句式"></a>[先找同类原版句式](localization.md#先找同类原版句式)
- <a id="卡面正文"></a>[卡面正文](localization.md#卡面正文) · [简中卡面正文的空格](localization.md#简中卡面正文的空格)
- <a id="能量与耗能的写法"></a>[能量与耗能的写法](localization.md#能量与耗能的写法)
- <a id="二代原版的临时耗能与免费打出"></a>[二代原版的临时耗能与免费打出](localization.md#二代原版的临时耗能与免费打出)


### 卡面含义与改写案例索引

- <a id="用最小局面检验正文含义"></a>[用最小局面检验正文含义](wording-examples.md#用最小局面检验正文含义)
- <a id="资源不足时还能做什么"></a>[资源不足时还能做什么](wording-examples.md#资源不足时还能做什么)
- <a id="盲审校准的正反例"></a>[盲审校准的正反例](wording-examples.md#盲审校准的正反例)
- <a id="复杂效果的改写片段"></a>[复杂效果的改写片段](wording-examples.md#复杂效果的改写片段)


### 提示、预览与卡面导出索引

- <a id="术语表与悬浮提示"></a>[术语表与悬浮提示](tooltips.md#术语表与悬浮提示)
- <a id="区分规则正文战斗提示与实时预览"></a>[区分规则正文、战斗提示与实时预览](tooltips.md#区分规则正文战斗提示与实时预览)
- <a id="角色文本与语言回退"></a>[角色文本与语言回退](tooltips.md#角色文本与语言回退)
- <a id="卡面导出与审阅稿"></a>[卡面导出与审阅稿](tooltips.md#卡面导出与审阅稿)
- <a id="可编辑设计稿"></a>[可编辑设计稿](tooltips.md#可编辑设计稿)
- <a id="用混排盲审找风格问题"></a>[用混排盲审找风格问题](tooltips.md#用混排盲审找风格问题)


### 角色与卡图设计索引

- <a id="7-人设卡图与界面美术"></a>[7 人设、卡图与界面美术](card-art.md#7-人设卡图与界面美术)
- <a id="锁定人物识别要素"></a>[锁定人物识别要素](card-art.md#锁定人物识别要素)
- <a id="从缩略图倒推构图"></a>[从缩略图倒推构图](card-art.md#从缩略图倒推构图)
- <a id="比较重绘前后还看不看得懂动作"></a>[比较重绘前后还看不看得懂动作](card-art.md#比较重绘前后还看不看得懂动作)


### 动画与战斗界面索引

- <a id="8-spine-与战斗表现"></a>[8 Spine 与战斗表现](animation.md#8-spine-与战斗表现)
- <a id="战斗界面的状态与入口"></a>[战斗界面的状态与入口](animation.md#战斗界面的状态与入口)
- <a id="选人设置与手牌交互"></a>[选人设置与手牌交互](animation.md#选人设置与手牌交互)


### 单卡实现与共享机制索引

- <a id="9-实现兼容与打包"></a>[9 实现、兼容与打包](card-implementation.md#9-实现兼容与打包)
- <a id="单卡独立实现与共享机制"></a>[单卡独立实现与共享机制](card-implementation.md#单卡独立实现与共享机制)
- <a id="改一张牌要看哪些地方"></a>[改一张牌要看哪些地方](card-implementation.md#改一张牌要看哪些地方)
- <a id="哪些逻辑值得共用"></a>[哪些逻辑值得共用](card-implementation.md#哪些逻辑值得共用)
- <a id="单卡示例"></a>[单卡示例](card-implementation.md#单卡示例)
- <a id="拆分已有卡池时保留行为"></a>[拆分已有卡池时保留行为](card-implementation.md#拆分已有卡池时保留行为)
- <a id="原生入口与状态归属"></a>[原生入口与状态归属](card-implementation.md#原生入口与状态归属)


### 结算时点与复杂效果索引

- <a id="按语义实现并验证复杂效果"></a>[按语义实现并验证复杂效果](combat-mechanics.md#按语义实现并验证复杂效果)
- <a id="跨代引擎中容易看错的触发条件"></a>[跨代引擎中容易看错的触发条件](combat-mechanics.md#跨代引擎中容易看错的触发条件)
- <a id="连续抽牌选取与复制的顺序"></a>[连续抽牌、选取与复制的顺序](combat-mechanics.md#连续抽牌选取与复制的顺序)
- <a id="同名状态出牌次数与命中次数"></a>[同名状态、出牌次数与命中次数](combat-mechanics.md#同名状态出牌次数与命中次数)
- <a id="伤害临时生命与非胜利结算"></a>[伤害、临时生命与非胜利结算](combat-mechanics.md#伤害临时生命与非胜利结算)


### 图鉴、先古、事件与兼容索引

- <a id="注册角色与独立卡牌图鉴页"></a>[注册角色与独立卡牌图鉴页](character-integration.md#注册角色与独立卡牌图鉴页)
- <a id="先古奖励与初始遗物升级"></a>[先古奖励与初始遗物升级](character-integration.md#先古奖励与初始遗物升级)
- [先古之民与建筑师对话](character-integration.md#先古之民与建筑师对话)
- [色彩哲学家](character-integration.md#色彩哲学家) · [美味饼干、海玻璃与巨大扭蛋](character-integration.md#美味饼干海玻璃与巨大扭蛋)
- <a id="缺少专属-epoch-与事件台词时的处理"></a>[缺少专属 Epoch 与事件台词时的处理](character-integration.md#缺少专属-epoch-与事件台词时的处理)
- <a id="游戏升级与安装后复验"></a>[游戏升级与安装后复验](character-integration.md#游戏升级与安装后复验)
- <a id="移除一项机制"></a>[移除一项机制](character-integration.md#移除一项机制)


### 实战夹具与战报可信度索引

- <a id="10-分级验证与试玩"></a>[10 分级验证与试玩](playtest-evidence.md#10-分级验证与试玩)
- <a id="验收测试器的玩家操作限制"></a>[验收测试器的玩家操作限制](playtest-evidence.md#验收测试器的玩家操作限制)
- <a id="起手没有牌时先查在等谁"></a>[起手没有牌时先查在等谁](playtest-evidence.md#起手没有牌时先查在等谁)
- <a id="预览与实际承伤不一致"></a>[预览与实际承伤不一致](playtest-evidence.md#预览与实际承伤不一致)
- <a id="三种实战回答不同的问题"></a>[三种实战回答不同的问题](playtest-evidence.md#三种实战回答不同的问题)
- <a id="验证独立流派"></a>[验证独立流派](playtest-evidence.md#验证独立流派)
- [多局都拿的牌该不该改](playtesting.md#多局都拿的牌该不该改) · [从失守定位改动](playtesting.md#从第一次失守查到改牌理由)
- <a id="记录验证证据"></a>[记录验证证据](playtest-evidence.md#记录验证证据)


### 处理角色设计冲突索引

- <a id="11-处理设计冲突"></a>[11 处理设计冲突](design-review.md#11-处理设计冲突)
- <a id="对照玩家实际做的决定"></a>[对照玩家实际做的决定](design-review.md#对照玩家实际做的决定)
- <a id="一个把复杂度收回去的案例"></a>[一个把复杂度收回去的案例](design-review.md#一个把复杂度收回去的案例)


### 角色发布与交接索引

- <a id="12-发布与交接"></a>[12 发布与交接](handoff.md#12-发布与交接)


### 项目模板与候选自检索引

- <a id="13-可复制模板"></a>[13 可复制模板](templates.md#13-可复制模板)
- <a id="角色任务单"></a>[角色任务单](templates.md#角色任务单)
- <a id="特殊机制任务单"></a>[特殊机制任务单](templates.md#特殊机制任务单)
- <a id="逐牌记录"></a>[逐牌记录](templates.md#逐牌记录)
- <a id="规则术语与验证记录"></a>[规则、术语与验证记录](templates.md#规则术语与验证记录)
- <a id="卡面文案审阅单"></a>[卡面文案审阅单](templates.md#卡面文案审阅单)
- <a id="卡图与参考记录"></a>[卡图与参考记录](templates.md#卡图与参考记录)
- <a id="外部样本记录"></a>[外部样本记录](templates.md#外部样本记录)
- <a id="测试与战报记录"></a>[测试与战报记录](templates.md#测试与战报记录)
- <a id="候选交付自检"></a>[候选交付自检](templates.md#候选交付自检)


### 资料索引与历史案例索引

- <a id="14-参考入口"></a>[14 参考入口](case-sources.md#14-参考入口)
- <a id="第三方案例来源与鸣谢"></a>[第三方案例来源与鸣谢](case-sources.md#第三方案例来源与鸣谢)
- <a id="崩坠二代普通版"></a>[《崩坠》二代普通版](case-sources.md#崩坠二代普通版)
- <a id="小黑"></a>[小黑](case-sources.md#小黑)
- <a id="女王"></a>[女王](case-sources.md#女王)
- <a id="高松灯"></a>[高松灯](case-sources.md#高松灯)
- <a id="the-engineer"></a>[The Engineer](case-sources.md#the-engineer)
- <a id="卡图重绘"></a>[卡图重绘](case-sources.md#卡图重绘)
- <a id="影之诗超凡世界龙族"></a>[《影之诗：超凡世界》龙族](case-sources.md#影之诗超凡世界龙族)
- <a id="观者与先知"></a>[观者与先知](case-sources.md#观者与先知)
- <a id="cardflow"></a>[CardFlow](case-sources.md#cardflow)
- <a id="the-tailor"></a>[The Tailor](case-sources.md#the-tailor)
- <a id="天才作家the-awfulauthor"></a>[《天才作家》（The AwfulAuthor）](case-sources.md#天才作家the-awfulauthor)
- <a id="blue-archive-yuzu-mod"></a>[Blue archive Yuzu mod](case-sources.md#blue-archive-yuzu-mod)
- <a id="公开路线样本"></a>[公开路线样本](case-sources.md#公开路线样本)

</details>
