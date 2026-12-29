# 资源挂载、卡图与战斗音画

先按改动范围决定测试入口。只换卡图时，在卡册、手牌、放大图和先古框核对定位。有角色模型或骨骼资源时，再查选人、战斗、火堆及动画键。原版与重绘图用相同遮罩和缩小比例查动作、色块及人物识别点。外部参考见[手册的卡图对照](card-art.md#比较重绘前后还看不看得懂动作)。

## 先走一遍路径链

下列链路用于定位资源错误。普通换图复用已知映射，检查改动的资源与实际显示需求。只有挂载、缓存或载入顺序存疑时才需要重启对照。

```text
代码请求 res://... → PCK 中的虚拟路径
  → .import/.remap 或 .tres/.res → .ctex / atlas texture
  → Texture2D → NCard/inspect/图鉴等显示节点 → 运行时缓存
```

PCK 文件名只帮助 mod loader 找包，不给内部所有文件自动加前缀。`res://MyMod/images/a.png` 对应打包工程根下 `MyMod/images/a.png`，与磁盘安装在哪个 mods 子目录没有直接关系。常规资源放独立 mod ID 目录可以减少冲突；有意替换原版时才使用原版虚拟路径。

## 常见挂载方式与选择

| 方式 | 适合 | 主要检查点 |
| --- | --- | --- |
| 同路径 PCK 覆盖原版资源 | 全局外观替换、无代码卡图包 | 必须覆盖真正使用的 `.tres`/PNG；加载顺序及资源缓存会影响结果 |
| 新资源路径 + 模型属性/库 API | 新卡、指定卡替换、可配置多套卡图 | 卡牌 ID 映射、Portrait/Beta/HasPortrait/预加载路径要一致 |
| 补丁返回 Texture2D | 运行时切图、原始图片、用户自选文件 | 缓存失效、资源生命期、别的 mod 补丁、所有显示入口 |
| 自定义 PCK 打包器或 quick packer | 受控的简单资源集合、现有已验证管线 | 不能假定打入 PNG 就完成 Godot 导入；复杂场景/引擎版本需另验 |

没有唯一“标准卡图包结构”。从当前模组的真实请求路径、包条目和 loader 行为判断，而不是看到名字里有 `images` 就归类成功。

## 原版 atlas 路线

本机 `v0.111.0 CardModel` 的通常路径：

```text
PortraitPath:
res://images/atlases/card_atlas.sprites/<pool>/<entry>.tres
BetaPortraitPath:
res://images/atlases/card_atlas.sprites/<pool>/beta/<entry>.tres
PortraitPngPath（HasPortrait 使用）:
res://images/packed/card_portraits/<pool>/<entry>.png
```

`pool`/`entry` 由属性计算，一般转小写。特定模型/其他 mod 可覆写这些属性，不能对所有卡强行套这个公式。

取一张原版基础攻击的 atlas 条目验证这条路径。仅放一张同名 `packed/card_portraits/...png`，不一定改变读取 `.tres` 的画面。一个 `.tres` 可以是 AtlasTexture，引用大图和裁剪区域。恢复出的 PNG 和运行时取图入口分别核对。

常见做法是在原版 `.tres` 的位置提供一个 Texture2D 资源，指向自己的纹理。可以用编辑器创建 CompressedTexture2D 并设置实际导入 Load Path，或者用 AtlasTexture 指向新图。不要手工捏造 `.godot/imported/*.ctex` 的哈希名。尺寸从原资源 region、显示框和裁剪结果确认；旧教程的 500×380 是可参考比例，不是 loader 强制要求。[替换资源指南](https://github.com/Alchyr/ModTemplate-StS2/wiki/Replacing-Base-Game-Text-%26-Images)

v0.114.0 的 `scenes/cards/card.tscn` 中，普通 `Portrait` 布局为 250×190。同批抽查的原版常规图源是 1000×760，储君重绘包中的对应图源是 500×380，两套比例相同。比较构图时先按目标遮罩等比例缩小，再看实机框和特殊先古框。源图分辨率、显示尺寸和实际遮罩各自记录。 [储君重绘参考](case-sources.md#第三方案例来源与鸣谢)

不要为替换一张卡重新发布整个原版 card atlas。局部资源替换更容易确定覆盖范围，也减少与其他卡图包的冲突。

## 新卡与 BaseLib

当前核对的 BaseLib `CustomCardModel` 提供 `CustomPortraitPath` / `CustomPortrait`，并有对应 Portrait/HasPortrait 相关补丁。模板的卡基类还可能封装资源路径。先用当前库提供的完整路径，再决定是否需要 patch 原版属性；不要把 BaseLib 的属性名当作所有 `CardModel` 都有。[BaseLib 源码](https://github.com/Alchyr/BaseLib-StS2/blob/22757933ba10adc4322a628519a233a567507d87/Abstracts/CustomCardModel.cs)

若已有工程直接覆写原版 `PortraitPath/BetaPortraitPath/AllPortraitPaths`，要一起检查 `HasPortrait/HasBetaPortrait` 和预加载逻辑。测试普通卡面、大图查看、图鉴、升级预览、生成/选择界面；只 patch NCard 某个节点可能遗漏其他路径。

## 先古全画幅卡图

从目标版本的原版先古模型和 `NCard` 验证普通显示及查看大图时实际取用的纹理。v0.113.1 的案例按同版原版资源制作 250×351 和 500×702 两档竖幅纹理。实机在查看器中确认 `%AncientPortrait` 读取大纹理，普通 `%Portrait` 隐藏。还要看先古选项预览、升级状态，以及文字半透明底是否挡住构图关键处。先古图宜按全画幅另构图。

## 导入资源与原始图片

**Godot 导入路线：** 把图放入资源工程，用匹配的编辑器完成 import，再 export-pack；发布包包含需要的导入数据和映射。开发时可以重建本工程的 `.godot` 缓存；打包时不能简单排除所有 `.godot/imported` 而期待 ResourceLoader 正常工作。[Godot 导入流程](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/import_process.html)

**原始 PNG 路线：** 已有自定义包可能只包含 PNG 字节，没有 Godot 导入资源。此时用实际读取字节的路径加载 Image，再创建 ImageTexture。下面是 Godot C# 的方法体示意，须在 Godot 运行环境与合适线程调用，检查 Error 并做缓存：

```csharp
byte[] bytes = Godot.FileAccess.GetFileAsBytes(path); // 可读取包内 res:// 原始文件
var image = new Godot.Image();
Godot.Error error = image.LoadPngFromBuffer(bytes);
if (error != Godot.Error.Ok)
    throw new InvalidOperationException($"PNG decode failed: {path}, {error}");
Godot.Texture2D texture = Godot.ImageTexture.CreateFromImage(image);
```

外部文件可用 `Image.LoadFromFile`；包内路径不要交给 `System.IO.File` 直接当磁盘路径。`ResourceLoader.Exists` 与 `Godot.FileAccess.FileExists` 分别检查资源系统和虚拟文件，不能相互替代。[Image](https://docs.godotengine.org/en/stable/classes/class_image.html)、[ResourceLoader](https://docs.godotengine.org/en/stable/classes/class_resourceloader.html)

是否采用 raw 图片加载取决于现有格式和需求。它需要自己管理错误、GPU 对象和缓存，不该因为某个项目用过就要求所有模组绕过 Godot 导入。

## 打包与缓存陷阱

- 普通 `.png`、本地化 JSON、`.tscn/.tres`、自定义脚本是不同的导出依赖。按实际 preset 检查包含规则和传递依赖，特别是 JSON 等非场景依赖的文本。
- `.pck` 扩展名和文件大小正常只证明有文件。用 GDRE 列包，检查内部路径、PCK/引擎版本；再用游戏或独立匹配引擎 probe 执行 `LoadResourcePack`、`ResourceLoader.Load`/原始读取。
- `ProjectSettings.LoadResourcePack` 默认可替换既有路径，但已经缓存的 Resource/显示节点引用仍可能保留旧图。先用干净重启验证静态包。[Godot PCK 文档](https://docs.godotengine.org/en/stable/tutorials/export/exporting_pcks.html)
- “原图路径”在另一张 PCK 覆盖后也可能返回 mod 图。要同时展示原版和替换版，必须事先保留独立原图或在独立资源环境读取，不能靠同一路径取得两份来源。

从参考包拆路径时，分别看 manifest、PCK 目录和实际注册的入口。一个定位为卡图的包也可能在 DLL 中注册框、文字样式、预览或动画钩子。储君卡图包 v1.1.4 的静态核对就发现原生卡面刷新和放大图分别有接入。研究替换机制时按入口单独验证，从手牌悬停到卡册及放大查看各走一次。若同时支持两个外观包，再查两套补丁或资源路径是否处理了同一模型。 [案例与作者](case-sources.md#第三方案例来源与鸣谢)

详情页打开后仍可能重新选大图。v0.114.0 的 `NInspectCardScreen.UpdateCardDisplay` 可用 `BigPortrait` 覆盖 `NCard` 刚绘好的图。遇到卡册正确、详情回退到占位图时，在实际的原版图鉴入口跟踪两次写入。若界面仍应显示已生效的普通卡图，按适用场景沿用该纹理。历史牌或代理牌还要核对换图逻辑是否识别原卡类型或 ID。验证首次打开、切换升级和翻页。若承诺兼容只替换详情大图的外观包，为这一类另外留一个样本。

- 动态切图缓存要包含来源/变体等真正影响选择的键，明确清理正缓存与负缓存。复用已释放 GodotObject、每帧创建 ImageTexture、每个 getter 同步解码图片都会造成新问题。
- 低分辨率、宽高比、透明边缘、mipmap/filter 和裁剪是视觉问题；黑块/空图/紫图先看资源类型和导入路径。不要一开始反复调整 UI 尺寸。
- `resource_local_to_scene`、共享 Material/Texture 的修改会影响其他实例。只需实例化变化时复制相应资源，不盲目修改全局缓存对象。

## 最短卡图诊断记录

资源加载异常时按缺失证据记录具体卡的 `Id`、请求路径、`FileExists`、`ResourceLoader.Exists`、加载后的类型/尺寸、资源来源、是否选择 beta、界面入口，以及构建/安装 PCK 哈希。若这条链未闭合，不要用“补丁执行了”代替资源加载成功。

透明图边缘发白时，在实际使用的深浅底色和缩放下确认问题。图集素材先确认真实采样区域，再区分透明像素的 RGB 污染、裁片采样越界和素材本身的可见高光。对像素美术，修复后可按透明度和可见像素的 RGB 做差分，另用客户端确认边缘。小字号文字若经过贴图捕获或倾斜变换，先分别看字形捕获、采样和材质混合，用实际最小手牌尺寸及目标语言复验。

## 战斗音效与动效

1. **列出动作的反馈。** 按起手、受击、结算后分清角色动画、命中图、粒子与声音的时点。标明按出牌、按波次、按每击或按每目标播放。已有的格挡、受击、死亡等反馈优先沿用引擎。条件不满足时应静默的分支也要注明。
2. **核对资源和注册链。** 查实际动画触发名、场景、纹理或导入后的音频，从最终 PCK 验证可加载类型。沿模组初始化检查角色动画映射、命令配置或生命周期订阅，再追正常玩家操作是否到达。自有攻击优先用该版 `AttackCommand` 的反馈扩展点。修改共享的原生攻击时，限定角色或来源及对应的缺省反馈，保留其他角色和补丁的行为。跨代引擎的音效、特效名也要核实其真实取图、音源和回退。
3. **确认实际播放。** 先核对资源已加载、回调进入、动画或播放节点进入树，再在有画面和声音的客户端核对结果。使用 Godot 的自定义音频时，确认实际总线和音量链。例如 v0.114.0 的移植实现用 `AudioStreamPlayer` 将导入的 OGG 送到 `SFX` 再到 `Master`，可跟随音效/主音量与后台静音。信号已由总线调节时，避免在播放器再次乘对应的用户音量。使用引擎自带事件时另外查事件键和路由。
4. **验收边界与清理。** 取一次正常触发和一次应当无反馈的分支。相关时补多击或群体、快速模式、目标提前离场和离开房间。看非默认站位是否看得到落点，粒子是否遮住手牌或顶栏。等待、节点寿命与音频时长按实际用法控制，防止声音被提前截断或改演出时长改变结算。分别记录引擎结算、实际可见和实际可闻的证据。

变牌和出牌反馈还要分开验证数据与场景节点。一次批量变牌可能需要手牌在原位更新、抽牌堆和弃牌堆展示后返回，以及消耗堆静默。先保留目标版本的原生出牌、变牌和节点回收流程，再按牌堆选择演出。用每堆两张以上、夹有不受影响的牌做样本，核对相对顺序、变牌实例与实际动画。选牌生成后，再看原牌是否离开处理区、结果牌是否可以使用。压测触发节点回收警告时，用同种子对照立即离场和等演出结束再离场，记录差异。

## 原框与行内图标的实机比例

带突出装饰的原卡框要分别量牌身、插画开口和外侧装饰。用相同分辨率和相同放大状态并排三种牌型，按牌身定位，给插画单独遮罩。按整张非透明区域裁图会把装饰算进宽度，结果是图片放进去了，牌身却明显瘦了一圈。切回同一查看器里的原版牌，再确认卡框恢复。

正文能量图标与左上角费用球分别比较。在 v0.114.0，同一句话分别以 18 和 24 字号渲染，原版样本的行内图标都占 24×24，自定义图标占 32×32 才显得特别大。先量同版实机的占位、基线与连续符号间距，再决定改资源尺寸还是排版。截图上的大小会随窗口缩放，记录比较条件。

自定义界面要随状态变化及时更新，并在切换角色或复用节点时还原。参见[战斗界面的状态与入口](animation.md#战斗界面的状态与入口)。

## 实机卡表导出

从本次已加载的模组记录版本，并用实际载入路径或哈希区分本地开发包与同 ID 工坊缓存。隔离导出要带齐候选的依赖，确认语言、卡图、基础版和可升级版都从目标构建渲染。统计分别注明正常卡池、先古及额外收录的口径。若提供一键入口，按用户使用的启动方式实际跑一次，确保能看到进度和成品位置。审阅稿的卡面原文标准见[手册](tooltips.md#卡面导出与审阅稿)。
