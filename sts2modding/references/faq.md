# FAQ 与按症状定位

已有异常堆栈时从[日志与调试](debugging.md)开始。只有现象时按下列问题定位。

## 版本、工具与依赖

| 问题 | 最先检查 / 下一步 |
| --- | --- |
| 用 GDRE 还是 ILSpy？ | 看 C# 行为/签名用 ILSpy；图片/场景/导入/本地化用 GDRE。可组合，见 [反编译](reverse-engineering.md) |
| 解包后没有易读 PNG？ | 可能只做了 extract，得到 `.ctex` 等导入产物。用 recover 或读取资源转换；检查原始包与恢复目录的区别 |
| GDRE 说 PCK 不支持？ | 工具可能早于包格式；查 PCK 头/引擎版本和兼容 GDRE release，不改游戏 PCK 头伪装版本 |
| 解包工程无法编译/打开很多扩展报错？ | 恢复不是完整官方构建环境；单个 mod 只需相关代码/资源和匹配编辑器。先不要重建原版 |
| 一定要装 BaseLib/BepInEx 吗？ | 原生 loader 可以加载 mod；BaseLib 是内容便利库，BepInEx 不是 STS2 标配，按实际依赖选择 |
| 编译找不到 `Game.Cards` / `CardRegistry`？ | 很可能在使用示意/错误 API。查实际 `MegaCrit.Sts2.Core.Models`，不要新造一套同名 shim 掩盖问题 |
| 引用的 DLL 就在根目录，为什么还是错？ | 根目录副本可能旧；用游戏安装中的 DLL + release_info + 哈希核对 HintPath/实际引用 |
| initializer 属性为什么报错？ | 属性加在 class 上；指定的方法须 static/无参数。拥有 initializer 后自己调用 PatchAll，见 [开发](development.md) |

## 构建、加载与本地部署

| 问题 | 最先检查 / 下一步 |
| --- | --- |
| C# build 成功，文本和图片没变？ | 查看 export 是否运行/成功、新 PCK 是否部署，及导出 warning。当前模板的 build 与 publish 不等价 |
| 模组出现在列表但没效果？ | 看 Loaded/Disabled/Failed 状态、initializer 与错误；确认新进程实际装载的 DLL/PCK 路径 |
| 为什么测试时加载了工坊版？ | 同 ID 版本比较可能使工坊版胜出。按启动日志核对，见 [重复模组](environment.md) |
| 放进 mods/disabled 就停用了？ | 不一定，0.111 递归扫描子目录。用游戏停用或将特定备份移到扫描根之外 |
| 改 DLL 后能热加载吗？ | 已授权且 PCK 未变时[立即更新磁盘文件](development.md#构建到真正生效)，游戏可以继续运行。新 DLL 通常要下次启动才加载。 |
| 换 PCK 后回主菜单继续游戏黑屏？ | 看资源预加载日志。重新启动进程，用同一旧档和已校验的安装包在隔离环境复现，见 [构建到真正生效](development.md#构建到真正生效) |
| Skill 的检查器返回 ok，能直接宣布可玩？ | 只能证明其静态检查通过；未验证 DLL 可加载、PCK 依赖闭包、游戏行为或 Steam 远端状态 |

## 卡牌、资源与角色场景

| 问题 | 最先检查 / 下一步 |
| --- | --- |
| 卡类已存在却找不到卡？ | 反射类型发现、ModelDb、卡池/初始卡组、控制台候选是不同层。核对注册时点和懒缓存 |
| 能控制台生成，却不在奖励/商店/图鉴？ | 各入口筛选不同，检查池/rarity/unlock/特殊卡；控制台通常绕过正常获得条件 |
| 卡牌数值正确但描述/升级预览错？ | 核对 DynamicVars、升级应用和预览实例；不要把当前最终伤害直接写成固定文本 |
| 原版卡图换了 PNG 仍没变？ | 当前卡面可能加载 atlas `.tres`，不是那张 PNG。打印 PortraitPath 并追资源引用链 |
| res:// 文件存在，Load<Texture2D> 却失败？ | 原始 PNG 与 Godot 导入纹理不同；检查 `.import/.remap/.ctex`，必要时用明确的 raw Image 路线 |
| 切图后只有大图变、手牌没变？ | 不同 UI 入口/缓存/HasPortrait 或 beta 判定未统一；不要只 patch 单个 NCard 节点 |
| 原版与替换版预览都是同一张图？ | 同路径 PCK 已覆盖原图，再读原路径还是替换图；需要独立原图来源 |
| 角色战斗 visual 报 Bounds/CenterPos 找不到？ | 查 NCreatureVisuals `_Ready` 的 unique node 名称、类型、owner；能创建 Sprite2D 不代表满足视觉契约 |
| 角色只有立绘，必须买 Spine 才能继续？ | 可选静态、Godot 动画、3D/viewport 等；关键是接好游戏视觉和动作状态接口，见 [角色](characters.md) |

## 存档、复制与联机

| 问题 | 最先检查 / 下一步 |
| --- | --- |
| 复制一张牌后两张一起变？ | 检查 canonical 被修改和引用型字段浅复制；不只看 `CreateMutableCopy` 调没调用 |
| 退出后自定义字段消失？ | 普通字段不自动保存。确认支持的 serializer/schema、稳定字段名和恢复逻辑 |
| 同种子联机仍不同步？ | 对比 RNG stream、消费次数、候选/模型注册排序、配置与两端哈希，见 [状态与联机](state-and-multiplayer.md) |
| 把 affects_gameplay=false 就能兼容？ | 它跳过某些 mod 匹配，不提供同步能力。任何玩法变化都必须先实现确定性并正确声明 |
| 更新后存档“没了”？ | 先核对 Steam 账号、profile、modded/default 路径、迁移和 Cloud，不直接复制覆盖 |

## 调试与卡死

| 问题 | 最先检查 / 下一步 |
| --- | --- |
| 断点一直空心？ | 看进程、Modules 中 DLL 路径与 PDB 匹配，再看 Release 优化/代码是否执行 |
| 画面卡住但没异常？ | 排查 Task 等待、主线程阻塞、未完成的选择 UI、递归/重复订阅，见 [调试](debugging.md) |

## 创意工坊

| 问题 | 最先检查 / 下一步 |
| --- | --- |
| Workshop dependencies 填 BaseLib 不行？ | uploader 要数字 PublishedFileId；运行时 manifest 才填 BaseLib 等 mod ID |
| 只改 changelog 会动工坊其他内容吗？ | upload 仍设置 content/封面/分支等；省略字段有例外，读 [上传语义表](workshop.md) |
| 为什么空 workshop.json 上传失败？ | 0 字节不是合法 JSON；`{}` 才是对象。某个 GUI 接受空文件不代表官方接受 |
| 为什么更新多出了新条目？ | 检查 mod_id.txt 丢失/错误或命令 ID。先查上传结果，别在不确定时反复 create |
| 上传成功后是否要查工坊？ | 默认到成功回执为止。审核和分发有延迟，旧版仍可见也不要重传。用户明确要求时再查[审核或分发](workshop.md#提交与审核的验收) |

交接时记录目标版本和分支、实际加载的模组与依赖、复现步骤、第一条异常及上下文、DLL/PCK 哈希和已验证的范围。
