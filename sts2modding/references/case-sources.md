# 资料索引与历史案例

用于追溯示例和鸣谢。历史版本、具体作品和旧接口只说明当时观察到的行为。

## 14 参考入口

以下链接分别用于核对游戏、技术入口和参考作品。软件兼容和上传方式随版本变化，开工时以目标分支和维护者文档重新确认。

- **原版与界面美术。** 核对当前分支的游戏机制，观察角色关键图、菜单构图和官方发布口径。 [Mega Crit 的 STS2 资料包](https://www.megacrit.com/press-kits/slay-the-spire-2/) · [STS2 官方公告](https://store.steampowered.com/news/app/2868840)
- **STS2 工程。** 项目模板、安装、角色模型、先古升级、动态文本和视觉接入。 [Alchyr 的角色模板](https://github.com/Alchyr/ModTemplate-StS2) · [安装说明](https://github.com/Alchyr/ModTemplate-StS2/wiki/Setup) · [BaseLib 源码](https://github.com/Alchyr/BaseLib-StS2) · [BaseLib 文档](https://alchyr.github.io/BaseLib-Wiki/)
- **STS1 工程。** 模组加载、卡牌和角色注册、可选的扩展接口。 [ModTheSpire](https://github.com/kiooeht/ModTheSpire) · [BaseMod Wiki](https://github.com/daviscook477/BaseMod/wiki) · [StSLib](https://github.com/kiooeht/StSLib)
- **骨骼与资源。** 动画版本兼容、数据和图集导出、引擎接入与资源包。 [Spine 导出](https://esotericsoftware.com/spine-export) · [spine-godot](https://esotericsoftware.com/spine-godot) · [Godot 的 PCK 导出](https://docs.godotengine.org/en/stable/tutorials/export/exporting_pcks.html)
- **卡池与构筑参考。** 一代《崩坠》的开发者页面可了解角色扩展的范围。二代普通版图鉴用于比较卡牌、遗物和获取条件。 [一代项目](https://store.steampowered.com/app/1865780/Downfall__A_Slay_the_Spire_Fan_Expansion/) · [二代崩坠图鉴（普通版）](https://mewcodex.github.io/DownfallConpendium2/?lang=zh&catfall=0)
- **公开发布。** 以目标代际的官方流程和工具支持为准。 [Mega Crit 的 STS2 工坊上传器](https://github.com/megacrit/sts2-mod-uploader)

### 第三方案例来源与鸣谢

#### 《崩坠》二代普通版

感谢 lamali、Blue Guy 与 Downfall 开发及贡献团队。卡池计数用 v0.1.28 的普通版图鉴，与同版发布包在 STS2 v0.114.0 运行时的铜人卡池对照。编译牌堆案例查同版的 `NEncodePile`，在原生引擎用文本提交手选操作，对照固定 A10 遭遇里的两个选项。强度一段引用工坊玩家反馈。 [v0.1.28 发布包](https://github.com/lamali292/Downfall/releases/tag/v0.1.28) · [同版源码](https://github.com/lamali292/Downfall/tree/v0.1.28) · [普通版图鉴](https://mewcodex.github.io/DownfallConpendium2/?lang=zh&catfall=0) · [工坊强度反馈](https://steamcommunity.com/sharedfiles/filedetails/comments/3747508091#comment_570428645101950340)
#### 小黑

感谢 LigHear。2026-09-29 作者演示中约 00:20 至 01:00 的部分展示了起手费用、序列、回费和动态耗能。人物原设出自《さくら、もゆ。》。工坊页另列选人视频作者与素材来历。 [B 站作者演示](https://www.bilibili.com/video/BV1XQaW6qEJE/) · [发布页](https://steamcommunity.com/sharedfiles/filedetails/?id=3810234441)
#### 女王

感谢 ComicChess。2026-06-04 发布演示开头先展示魂灯，随后展示以怪物牌培养召唤物。用于观察如何用两个片段说明不同构筑的第一步。 [B 站作者演示](https://www.bilibili.com/video/BV1hb7R6XE8D/) · [作者发布页](https://www.nexusmods.com/slaythespire2/mods/1104)
#### 高松灯

感谢 Asriter。早期公开演示约 00:15 至 00:45 有材料选择和衍生牌。当前案例另读 v0.4.2 的 `ComposeCmd`，对应提交 `6c8c60e`。 [B 站作者演示](https://www.bilibili.com/video/BV1cVD2BZEuX/) · [对应源码](https://github.com/Asriter/STS2_Tomorin_Mod/blob/6c8c60e79a68ee3255277dc8a6b120037e8df059/Scripts/Commands/ComposeCmd.cs)
#### The Engineer

感谢 lovecMC（r2Nexus）。比较 1.5.1 中的 `EngineerMaterialCounter` 与 `MaterialHelper`，提交为 `91da559`。 [作者说明](https://www.reddit.com/r/slaythespire/comments/1wksf34/made_a_character_for_sts2_the_engineer/) · [对应源码](https://github.com/r2Nexus/The-Engineer/tree/91da559ccbca09c268dd8bf8161ddeec3c419bdf/TheEngineerCode)
#### 卡图重绘

感谢失地骑士Hatk，形象授权 anaertailin，程序绫末LingEnd，视频言的小惑星_Official。另感谢 Xpp__ 的静默猎手卡图与演示、绫末LingEnd 的模组编写，以及 DoublePigeon 的储君卡图包与 anaertailin 的角色形象。储君条目另核对了 v1.1.4 工坊包中的清单与图片资源。 [亡灵契约师重绘对照](https://www.bilibili.com/video/BV1m7Lu62ERx/) · [静默猎手卡图](https://www.bilibili.com/video/BV1LXXDBeEAG/) · [储君卡图工坊页](https://steamcommunity.com/sharedfiles/filedetails/?id=3747626664)
#### 《影之诗：超凡世界》龙族

感谢羽悯SaMa 与该视频列出的策划、设计和制作团队。2026-06-06 的开发中演示用于观察战斗内反馈和全画面演出的取舍。 [B 站开发演示及团队署名](https://www.bilibili.com/video/BV1h5726cEhG/)
#### 观者与先知

感谢 Boninall 的玩法移植、扩展和发布说明，感谢 anaertailin 的美化版本立绘和动画、Oh_这只是一只鸭嘴兽的早期美化版演示。用于比较玩法依赖、联机一致性与视觉资源，以及不同界面中的人物比例。 [B 站作者原视频](https://www.bilibili.com/video/BV1B8NuzHEfe/) · [美化版演示](https://www.bilibili.com/video/BV1B3DMByEi1/) · [观者工坊页](https://steamcommunity.com/workshop/filedetails/?id=3747526116) · [先知工坊页](https://steamcommunity.com/sharedfiles/filedetails/?id=3750213428)
#### CardFlow

感谢 RainRise。2026-07-15 演示 00:05 至 00:45 展示构筑标签筛选和奖励、商店里的胜率参考。 [B 站作者演示](https://www.bilibili.com/video/BV1X8NY6bEpQ/) · [工坊发布页](https://steamcommunity.com/sharedfiles/filedetails/?id=3763793340)
#### The Tailor

感谢 hex3（工坊名 hex3desu）。参考工坊对缝合、重放和反复升级的说明，查 0.8.2 的关联处理和自动打出钩子。 [工坊发布页](https://steamcommunity.com/workshop/filedetails/?id=3791212235) · [0.8.2 源码](https://github.com/hex3gc/TheTailor/tree/0.8.2)
#### 《天才作家》（The AwfulAuthor）

感谢 BeySynal。牌效和遗物按本地 `AwfulAuthor.jar` v0.0.1 的简中资源与字节码静态核对。移植复盘另参考二代移植项目的实际实现、分版本差异和定向验证记录。作者署名、创作意图与隐藏效果设置来自原工坊说明的历史索引。索引中 Steam 已标记该条目移除，此处保留其出处。 [Steam 工坊历史出处](https://steamcommunity.com/sharedfiles/filedetails/?id=3678507736)
#### Blue archive Yuzu mod

原作与素材作者 0v0。临时生命显示沿用 StSLib 的表现，移植工程注明盾牌素材的 MIT 许可。二代移植署名 Alriph（移植）。移植案例来自提供的原包 `BlueArchive_yuzu_Mod.jar` 1.0、二代移植版 0.1.30 的差异记录及该项目的分版本验收记录，目标游戏为 v0.114.0。文中的匿名片段仅保留说明差异所需的规则。

#### 公开路线样本

感谢 MilesTailsPrower 的观者全精英 A10 挑战记录，以及 Redoner红一标明版本和种子的原版角色运营复盘。用于判断公开视频证据的适用范围。 [观者挑战](https://www.bilibili.com/video/BV1Hyw2zdELz/) · [储君种子复盘](https://www.bilibili.com/video/BV1E1aD64ESL/)
