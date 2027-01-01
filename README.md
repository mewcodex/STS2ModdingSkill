# 杀戮尖塔 2 · 让 Agent 和你一起爬塔

让能操作终端的 AI Agent 独自打完一局，或加入你的 Steam 好友房。Agent 读当前画面、选牌和出牌，游戏负责结算。工具包包含桥接模组、控制台和游玩技能。游戏、第三方模组和 AI 服务需自行准备。

**[下载游玩分支 ZIP](https://github.com/mewcodex/STS2ModdingSkill/archive/refs/heads/sts2-play.zip)** · [单人快速开始](#单人快速开始) · [加入好友房](#加入好友房) · [Agent 入口](#agent-入口)

## 单人快速开始

1. 准备 Windows、Steam 版游戏 **v0.115.0**、PowerShell 7.4+ 和 Python 3.10+。包内已有编译好的桥接，无需安装 .NET SDK。
2. 将完整 ZIP 解压到可写目录，让 Agent 打开含 `Start-Play.ps1` 的文件夹。每局用新副本。单人启动器建立独立运行目录和存档，无需把桥接装进平常玩的游戏。
3. 让 Agent 按下面的任务开始。换角色时改名字即可，想看画面就把“无窗口”换成“开窗口”。

> 读本目录的 sts2-play/SKILL.md，用轻量 Director 模式开一局静默猎手。标准单人 A10，无窗口，随机种子，少 SL。允许派一名 Director，由它串行派 Player，使用独立上下文，按需留任。允许原房间重打并记录原因。打完核对战绩，关闭本局，简评牌组和关键选择。

### 为什么推荐轻量 Director

一局常有数百次操作。轻量模式精简重复读屏，Director 让主对话只处理开局、阻塞和收尾。Player 负责实际游玩，需要换人时只交接牌组思路、风险和下一步计划。游戏保持运行，**同一时间只有一位 Player 操作**。

| 你的环境 | 建议用法 |
| --- | --- |
| 支持两级子代理，想省上下文 | **轻量 Director**。长幕按需交接，第三幕两场 boss 由同一人打完 |
| 想保留更完整的文字面板 | 普通 Director。也能启用相同的交接策略 |
| 只能派一层子代理 | 主对话按[单层接力](STS2-ActRelay/README.md#选择入口)逐段安排 |
| 没有子代理，或只想自己试操作 | 一位 Agent 用常驻轻量控制台打到底 |

子代理由 Agent 所在的平台派发。工具包不会自行创建代理。短局也可以直接用常驻控制台。实际耗时和额度取决于模型、牌组与工具调用方式。

## 加入好友房

由真人建房，每个席位使用自己的游戏客户端。先和队友确认可以读取同步手牌。Agent 只操作本机一席，使用正常 Steam 联机存档，难度跟随房间。

按[联机安装说明](coop/README.md#使用)启用联机桥，再告诉 Agent 房主显示名、角色与读档约定。**不要启动单人脚本，也不要混装两种桥接。**

> 读 sts2-play/references/coop.md，加入我指定的好友房，选铁甲战士。用轻量联机控制台，优先同一位 Player 打到底。只有预计上下文不够时，才允许在换幕入口交接。不要自动同意读档。

## Agent 入口

| 任务 | 直接读 |
| --- | --- |
| 主对话准备开局或续局 | [技能入口](sts2-play/SKILL.md) · [启动与恢复](sts2-play/references/runtime.md) |
| 单人 Director 和 Player | [调度与命令](STS2-ActRelay/README.md) · [Director](STS2-ActRelay/DIRECTOR.md) · [Player](STS2-ActRelay/PLAYER.md) |
| Steam 联机 | [安装与控制台](coop/README.md) · [配合与接手](sts2-play/references/coop.md) |
| 实战、复盘和评价 | [操作速查](sts2-play/references/turn.md) · [通用经验](sts2-play/references/general.md) · [模组上手](sts2-play/references/modded.md) · [评分](sts2-play/references/rating.md) |

可直接读取文件。在 Codex 长期使用时，也可把 `sts2-play` 复制到个人技能目录，保留完整工具包并将 `STS2_PLAY_HOME` 指向包根目录。

## 启动单人局

以下命令供手动启动或 Agent 查阅。已让 Agent 开局时，别重复启动。使用包根目录，保留启动终端。自动定位失败时用 `-GameDir` 或 `STS2_GAME_DIR` 指定游戏目录。

~~~powershell
./Start-Play.ps1 -CheckOnly
./Start-Play.ps1 -Character SILENT -Headless -AllowTacticalReload
~~~

默认标准单人 A10、全解锁。严格无 SL 时去掉 `-AllowTacticalReload`。模组角色把 `SILENT` 换成内部 ID，加 `-ModDir @('./addons/dependency','./addons/character')`，只传入可信的依赖和模组目录。启动器须能在 Steam 库所在分区建立硬链接和目录联接。

单人新局默认由游戏生成 12 位种子，第一幕按原版已发现全部区域的档案抽取，旺购历史积分为 0。复现时在新副本用同一角色、版本、模组和设置，加 `-Seed 'AB12CD34EF56'` 并替换成实际种子。仅重演旧接口时按原记录加 `-LegacyDefaultActs`（固定默认幕序）或 `-LegacyFirstVisit`（空档优先未见区域）。续局不传种子或选幕参数。见[种子和第一幕](sts2-play/references/runtime.md#种子和第一幕)。

等启动器打印已核对的种子和 PID，且 `client/trial.log` 显示 `Started ascension=10`，按选定模式**只开一个**操作终端。轻量 Director 的首位 Player 执行下行。后续由 Director 按回执交接，不能重用首段命令。

~~~powershell
python -X utf8 -B STS2-ActRelay/relay.py --client client --act 1 --director lean
~~~

独自游玩改用 `python -X utf8 -B client/quick.py --loop --lean`。两种入口都可加 `--reward-text` 查看奖励牌文。结算按[收尾流程](STS2-ActRelay/README.md#交接恢复和终局)核对原生战绩。单人实例上限 150 分钟，提前停止或续局见[恢复与退出](sts2-play/references/runtime.md#恢复与退出)。

常驻控制台默认跟进已结束的事件、空结算页和唯一地图点。要保留画面或指定停点，请提前 `auto off`。单次推进用 `go`，恢复跟进用 `auto on`。手选的路线、奖励、出牌、投药和治疗目标都以当前菜单为准。联机新命令见[回到原档](coop/README.md#回到原档)和[火堆愈合](coop/README.md#火堆愈合)。

本包适配单人桥接 **0.2.39** 和联机桥接 **0.5.2**。更新请将完整包解压到新目录。保留在玩局的原副本，切勿转发存档、轨迹、日志或连接文件。

[高级选项与构建](docs/single-player.md) · [回放制作](sts2-play/references/replay.md) · [来源说明](NOTICE.md) · [许可](LICENSE)
