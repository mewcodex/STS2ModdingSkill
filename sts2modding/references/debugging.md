# 调试：先证明测的是正确版本

## 按层缩小问题

| 层 | 首先证明 | 常见根因 |
| --- | --- | --- |
| 编译 | 引用了目标版本 DLL/库，当前配置成功 | stale HintPath、SDK 不匹配、公共化配置、旧签名 |
| 包 | manifest 与 DLL/PCK 一致，文件非空 | 只 build 没 export，忽略了导出 warning，名字不一致 |
| 加载 | 新进程日志中出现预期绝对路径/版本/initializer | 没启用、未接受游戏 mod 提示、依赖失败、重复 ID |
| 注册 | 运行时模型 ID/卡池/角色存在 | 注册过晚、懒缓存提前初始化、只加载 DLL 没注册内容 |
| 行为 | 触发了预期 hook，来源/owner/context 正确 | 错 overload、跳过了原方法副作用、异步顺序错误 |
| 显示 | 实际模型值、动态描述、Texture/Node 都正确 | 文本/资源缓存、预览实例、只改了一个 UI 入口 |
| 状态 | 退出重进与多人仍一致 | 只写静态字段、复制共享对象、RNG/注册顺序不同 |

不要连续试补丁而不验证层级。一个有效循环是：写清可复现步骤和预期 → 看第一处异常及上下文 → 加一条能区分两种解释的探针 → 改一处 → 对同一步骤复测。

## 日志

默认位置看 [环境](environment.md)。游戏内 `open logs` 打开目录，`godot.log` 通常是当前文件。先保留包含启动头、mod 列表、出错前后完整调用栈的一段；重启会轮换日志，别只盯着旧文件。

```powershell
$LogPath = Join-Path $env:APPDATA 'SlayTheSpire2\logs\godot.log'
Get-Content -LiteralPath $LogPath -Tail 180
Select-String -LiteralPath $LogPath -Pattern 'Loading assembly|Loading Godot PCK|Exception|ERROR|DisabledDuplicate' -Context 2,8
# 本地交互式终端持续查看时才用：
# Get-Content -LiteralPath $LogPath -Tail 80 -Wait
```

agent 不应把无限 `-Wait` 当作普通工具调用而停止反馈。一次读最新片段通常足够，只有需要观察具体操作时再持续跟踪。

日志用现有 `Logger` 或 `MegaCrit.Sts2.Core.Logging.Log`。给关键事件带 mod ID、版本、模型 ID、owner/player、回合/房间、阶段与输入值；不要每帧打印或吞掉异常。`TargetInvocationException` 要展开 inner exception；`ReflectionTypeLoadException` 看 LoaderExceptions。原版堆栈中的 `OnPlay` 异常也可能由另一个模组的 Harmony hook 引发。

## 开发控制台

mods 启用时常用 `~`/反引号打开，键盘布局不同还可能用 `*`、`'`、Shift+8。先 `help` 与 `help <命令>`，用 Tab completion 确认 ID。BaseLib 的 `showlog` 是库扩展，不是保证存在的原生命令。[控制台与调试文档](https://github.com/Alchyr/ModTemplate-StS2/wiki/Testing-and-Debugging)

`v0.111.0` 已从 ConsoleCommands 核对的入口：

| 入口 | 用法方向 |
| --- | --- |
| `card` | `card STRIKE_IRONCLAD`；`help card` 显示可选 pile。通常需要进行中的 run；hand 需要战斗手牌环境 |
| `relic` / `potion` / `power` | 先查各自 help 和自动补全，不套用 STS1 参数格式 |
| `fight` / `event` / `room` / `travel` | 快速进入复现场景，参数与限制看对应命令 |
| `energy` / `draw` / `gold` / `heal` / `win` | 缩短步骤；改变局面后记录这些操作，不冒充正常整局测试 |
| `open logs` / `getlogs` | 打开或收集日志，具体名称/输出由实际 help 核对 |

除了示例 `card` 外，以上以命令帮助为执行依据。中文卡名、类名 PascalCase 和 `ModelId.Entry` 不是同一个字符串。动态生成内容还需确认生成规则/注册 ID，不能只照 `ToString()` 猜。

## 断点与运行时探针

Rider/Visual Studio/.NET 调试器 attach 到**真正的游戏进程**，不是 Godot 编辑器或 ModUploader。模组 DLL 旁部署同一次构建的 PDB，在 Modules/Symbols 中看实际加载路径及符号状态。断点不命中先排除旧 DLL、错误分支、Release 优化和未执行代码，再怀疑调试器。

需要启动配置时设置游戏 exe 和其工作目录；直接启动绕过 Steam 的调试方式可能需要游戏目录里 `steam_appid.txt` 内容为 `2868840`。保留已有文件，不把这个文件当成所有玩家必需产物。Rider external source debugging 或 VS 关闭 Just My Code 可辅助进入反编译代码，见同页调试文档。

对于资源/节点问题，临时探针可打印：

- `Assembly.Location`、版本与关键资源路径。
- 模型 `Id/IsMutable`、owner、牌堆和是否战斗中；不要让探针过早触发全库初始化。
- `ResourceLoader.Exists`、`Godot.FileAccess.FileExists`、加载类型/尺寸。
- 节点路径、实际 GetClass/GetType、`IsInsideTree`、`GodotObject.IsInstanceValid`。
- `Harmony.GetPatchInfo` 的 owner 列表及 patch 类型，确认是否重复安装或被其他补丁改写。

探针应能移除/关闭；遇到期望内缺失时有限次记录，避免建立一个永久“所有 getter 多次 fallback”的补丁网。

## 挂起与异常的区别

日志最后一行不是必然的根因。卡住时查看等待中的 Task/游戏 action、选择 UI、取消令牌和线程调用栈：

- 游戏选择 UI 等待玩家输入，却没有创建/显示可响应的选择节点。
- `Task.Result/Wait()` 在主线程上阻塞一个需要主线程继续的任务。
- fire-and-forget 让效果先返回，后续状态已经换房/死亡/战斗结束。
- 补丁自己的日志/getter 又调用被 patch 的 getter，发生递归。
- 运行时枚举时修改集合，或事件/信号被重复订阅。

首轮手牌为空时，先核对原版模式、地区、首领附加规则和已启用模组。v0.114.0 有首领领域会在 `BeforeHandDraw` 等待原生选择。两组对照都停在抽牌前，说明应查选择入口；无界面实测还需要补查窗口是否显示且可确认。报告异常时区分等待玩家选择、界面不可操作和引擎任务停滞。未复现原反馈时，把另外查出的加载或补丁错误单独记录。

Godot 节点操作遵循主线程和节点生命期。后台线程适合纯计算/I/O，不在未经验证的线程直接操作 SceneTree。

## 二次选目标和测试输入

卡牌要求连续两个目标时，分别走鼠标和纯键盘路径。先确认首段操作的原生目标管理器已经复位，再启动第二次选择。验证开启、方向键切换、空格确认、取消后的约定效果、恢复战斗输入、再次 Esc 正常暂停，以及战斗结束时的退出路径。联机同一选择走原生玩家选择同步，并检查退出时解除限制。

v0.113.1 的实际复现是第二次目标选择在 Esc 按下时已取消，释放时又经 `NInputManager._UnhandledKeyInput` 被转换为暂停。在该输入层只记录自定义选择活跃时对应的取消按键，并消费同一物理键和设备的释放事件。用真实界面验证一次 Esc 回到战斗，再按一次打开暂停。只改鼠标路径或只在目标管理器里拦截合成事件，可能遗漏键盘释放阶段。

在 Windows 上，测试邮箱的读者短时持有状态文件可导致原子重命名失败。保持整份临时文件替换，针对确认为短暂的争用做有次数上限的重试。把持续失败连同路径与阶段留在日志，重放已记录的决策即可恢复进度。

## 选牌、高亮与兼容性异常

- 手牌顺序会影响邻接时，选第一和第三张做变化，等确认动画结束，再依次核对模型顺序、屏幕从左到右的牌、点击与快捷键实际命中的牌。最后打一张邻牌或结束回合看保留对象。脚本直接回填所选模型会绕过原生选择收尾，可能遮住只在界面里出现的错位。控件放入手牌的特殊设计还需在满手混排后点一次，查邻牌遮挡和控件离手后的原入口恢复。
- 一张实战牌能升到 +4，高亮界面却报升级上限异常时，分别查两条路径。关闭高亮，把原实例做一次[存档与联机数据重建](state-and-multiplayer.md#存储不能只靠加一个字段)，看额外上限是否还在。再开高亮，查比较副本是否从只支持 +1 的基础模板逐级升级。两处可以同时出错。修好存档后，仍要单独复查预览。
- 承伤数字不一致时，从同一局面分别记原生预览、界面扩展的预测和结算后的实际生命。按效果范围选单段攻击、持续伤害或主动失去生命作对照。v0.115 的预览时点和重复计算见[战斗钩子迁移](version-migration.md#代码模组与战斗钩子)。
- 进战后没有起手时，先查[是否在等待玩家选择](character-manual.md#起手没有牌时先查在等谁)。用无界面工具完成一次选择后，还要按问题范围核对实际界面的焦点、可见性和提交按钮。

## 最小依赖复现与测试范围

先目标 mod + 必需库；再逐个或二分加入冲突 mod。记录确实启用的 mod 和加载顺序，本地/工坊两份都查。停用时不要把备份留在递归扫描的 mods 里。

按变更选择验证：

- 纯资源：资源能载入 + 相关 UI 入口/分辨率/重启。
- 卡牌/能力：基础/升级、正常/异常目标、重复触发、战斗结束边界；改变状态持久化时再加复制/续局。
- 角色/系统机制：奖励/商店/房间流转、保存重载和承诺的联机场景。
- 库更新：优先测试触及的 ABI、注册/序列化与关键扩展点，而不是无条件重跑所有历史测试。

Python 解析表成功、C# 编译成功、headless 节点创建成功、GUI 游戏正常游玩，是不同证据。纯单元测试不用模拟整个 Godot；依赖引擎 native binding/生命周期的代码也不能仅靠 `dotnet test` 加载 DLL 证明正确。
