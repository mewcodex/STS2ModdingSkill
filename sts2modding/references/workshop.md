# Steam 创意工坊上传与更新

## 官方工具和 workspace

使用 [Mega Crit 官方 sts2-mod-uploader](https://github.com/megacrit/sts2-mod-uploader)，不要把本机 GUI/批处理当成官方要求。命令行和模板字段用当前工具的 help/模板校验。本文源代码语义核对于 commit `d7b7e6b16c413d5a124f474f9e5104ef01f76ab1`，本机旧 exe 未必包含所有修复。

```text
<uploader>/
  ModUploader.exe
  steam_appid.txt / 对应平台 Steam API 文件
  MyWorkshopWorkspace/
    workshop.json       工坊元数据，不是运行时 manifest
    image.png           封面，少于 1 MB
    mod_id.txt          首次成功后保存工坊数字 ID
    content/
      MyMod/
        MyMod.json
        MyMod.dll       如有代码
        MyMod.pck       如有资源
    previews/           可选额外预览图，各少于 1 MB
```

`content` 里也能直接放一套 DLL/PCK/JSON；额外 MyMod 子目录是组织方式。官方上传的是 content 目录内容，不会替你编译、检查行为或自动收集依赖。

双击官方程序可生成 NewModWorkspace，之后重命名。已有发布继续用它的 workspace 与 `mod_id.txt`，不要把“目录名字”与工坊条目身份混淆。官方操作说明见 [README](https://github.com/megacrit/sts2-mod-uploader/blob/main/README.md)。

## 工坊分发规则

工坊会在提交后、向玩家分发前审核上传内容。工坊允许可检查的 C# 托管代码、GDScript，以及常规 Harmony 前置、后置、Transpiler 和在源码声明桩方法的反向补丁。原生程序或库、GDExtension、P/Invoke、模组启动或终止外部程序、动态编译或载入代码，以及隐藏代码或无法检查的文件不符合工坊分发规则。联网获取 JSON、图片等数据可以保留；运行时所需代码须随提交提供。辅助 DLL 与 PCK 交给清单装载。构建机运行的脚本和玩家游戏内执行的代码分开审查。 [官方规则](https://megacrit.com/sts2-mod-rules/) · [115 清单与存储迁移](version-migration.md)

规则页在这次核对时将全局文件访问列作尚未强制执行的限制，建议迁往专属存储。旧条目按官方列出的过渡条件处理；发布时以现行规则为准。 [官方规则与既有条款](https://megacrit.com/sts2-mod-rules/)

## 首次发布

1. 完成目标版本构建、资源导出和本地游戏验证，整理 content；仅含需要分发的模组产物。排除原版 DLL/PCK、publicized DLL、源工程缓存、备份、用户存档和调试日志。
2. 准备能审阅的 title、description、封面、tags、可见性、依赖与 changeNote。第一次可先按用户要求设 private/unlisted 测试；不要无视已要求的 public，也不要擅自将已有公开条目改成 private。
3. 区分两套依赖：`MyMod.json` 写 runtime mod ID（如 BaseLib）；`workshop.json` 的 dependencies 写对应**工坊数字 PublishedFileId**。需要的库仍要能被玩家订阅/安装。
4. 运行只读检查器并检查上传内容清单：

```powershell
python '<skill>/scripts/check_package.py' '<workspace>' --workshop
```

5. 用户明确要求上传时，在 Steam 已登录正确账号、workspace 和目标条目确认后执行：

```powershell
# 当前目录为上传器目录
.\ModUploader.exe upload -w '.\MyWorkshopWorkspace'
```

用户只要求“写指南/准备发布包”不等于实际上传授权。需要确认时先把可审阅包和元数据做好；已有授权直接执行，不再重复问。

6. 按[提交与审核的验收](#提交与审核的验收)记录本次回执和目标条目 ID。首次成功时核对本地 `mod_id.txt`。常规上传到此结束。

首次可能需用户在 Steam 接受 Workshop 协议；工具会提示，私密条目/审核状态也会影响可见性。遵从实际提示处理，不为文档任务执行任何发布动作。

## 素材与描述

- 封面为列表小尺寸构图，检查角色轮廓与标题的缩略可读性。页面预览优先用实机截图展示玩家能看到的机制、卡池、特殊卡框、选人或场景。需要说明复杂效果时，可在截图旁标注实际发生的步骤。制作后检查格式、文件大小、字体缺字和顺序。
- 参考合适的社区模组页面组织信息。开头用一次可见的出牌决定解释机制，预览用实际构建展示选择前后。接着说明内容、目标分支、已验证的版本、依赖、语言和联机条件。最后列出原设、实际使用的资产与许可、参考页面，以及作者、美术、程序和上传者的实际分工。生成式 AI 披露按项目和平台要求填写。 [第三方发布案例](case-sources.md#第三方案例来源与鸣谢)
- 公开正文可用工坊 BBCode。含 Unicode 的 title 和 description 应按当前 Steamworks 文档验证 UTF-8 字节数。语言用实际支持的语言标签，兼容信息在正文里也应能看到。[Steamworks ISteamUGC 文档](https://partner.steamgames.com/doc/api/ISteamUGC)

## 元数据示例

下面是新建一个无依赖普通卡牌 mod 的语法示例。若模组使用 BaseLib 等必须填入真实依赖数字 ID；标题、正文、tags 按内容替换。

```json
{
  "title": "My Card Mod",
  "description": "Adds a set of new cards. See the tested game version and dependencies below.",
  "visibility": "private",
  "changeNote": "Initial release.",
  "tags": ["Cards"],
  "dependencies": [],
  "contentDescriptors": []
}
```

常见 tags 包括 Cards、Characters、Relics、QoL、Cosmetics、Tools & APIs 等；选当前工具/Workshop 支持且描述准确的标签，Tools & APIs 仅给真正的工具/接口库。当前模板的可见性包括 `private/public/unlisted/friends_only`；内容分级值见 [官方 template](https://github.com/megacrit/sts2-mod-uploader/blob/d7b7e6b16c413d5a124f474f9e5104ef01f76ab1/template/README.md)，不要机械填满。

JSON 用序列化器编码实际换行。使用 BBCode 时，提交前检查源文、标记和语言标签。仅在用户明确要求检查线上展示时，再按[提交与审核的验收](#提交与审核的验收)核对。

## 更新：省略、null、空数组不是一回事

复用既有工作区的 `mod_id.txt`。若为每个版本生成新目录，用当前上传器帮助确认 `upload -w <workspace> -i <PublishedFileId>`，显式指定已知条目。只改内容而保留既有额外预览时，使用没有 `previews/` 的工作区。

仅更新 DLL/PCK 时，提交前核对上传工具对条目元数据和兼容分支的处理，按已确认的发布范围配置。

在上述官方 commit 的 [UploadCommand.cs](https://github.com/megacrit/sts2-mod-uploader/blob/d7b7e6b16c413d5a124f474f9e5104ef01f76ab1/src/UploadCommand.cs) 中：

| 字段/文件 | 更新行为 |
| --- | --- |
| title、description、visibility、tags、contentDescriptors | 省略/null 通常保留；给值则调用对应 Setter |
| dependencies | 此 commit 仅在非 null 时同步工坊 Required Items；`[]` 表示移除已有依赖。旧版工具可能有省略依赖仍被清空的问题 |
| changeNote | 本次更新说明；省略时以空字符串提交，不负责替你保留本地完整 changelog |
| minBranch/maxBranch | **例外：每次都会 SetRequiredGameVersions，省略/null 也传空字符串**，可能清除网页已设范围；不能称为“省略就不动” |
| content 与 image.png | 每次 upload 都设置；`{}` 不是无操作，也不是只更新 changeNote |
| previews 目录不存在 | 保留既有额外预览 |
| previews 目录存在 | 按文件名对账；缺少的旧预览会被移除，空目录可能清空全部额外预览 |

因此，仅更新说明可以写 `{"changeNote":"..."}`，上传器仍会上传 content/封面并执行分支逻辑。官方模板提示分支字段在 Steam 后端表现不稳定。更新之前记录需要保留的分支值。如果任务要求核对远端分支配置，用已登录的作者管理入口查看，按授权修正差异。

`workshop.json` 必须是合法 JSON 对象。**0 字节空文件不能替代 `{}`**；本机某 GUI 对空文件的宽容是自定义兼容逻辑，官方 parser 会失败。中文正文也不要带注释、尾逗号或重复键。

不要在更新时删除 `mod_id.txt`。上传结果不确定、首次创建后失败但未写 ID 时，先查 log/作者工坊是否已有条目，再决定重试；盲目“重新创建”可能产生重复条目。依赖更新发生在内容提交之后，存在内容已成功、依赖同步失败的部分成功状态。

## 提交与审核的验收

**常规上传拿到本次成功回执即结束。** 新发布和更新都要经过后台审核。用上传器返回结果和本次 `mod-uploader.log` 中的 Steam 结果核对提交，记录目标 `PublishedFileId`。确认成功就报告「已提交」，不要写成「已过审」或「玩家已收到」。`public` 仅表示配置的可见性。

默认不运行 `status`，不查工坊页面或 Web API，不比对线上 manifest，不下载订阅包，也不等待或轮询审核。审核和分发有延迟，即使仍显示旧版或查不到新版，也不要据此判定失败或重传。用户明确要求检查审核状态、公开页或订阅版本时，只查指定项。

用户明确要求查看本次审核状态或拒绝原因时，用支持该命令的官方上传器运行 `ModUploader.exe status -w <workspace>`。保留与 `mod_id.txt` 同目录的 `uploaded_content.txt`。条目 ID 与本次上传记录用途不同，缺少记录时不要为查询而重传。 [官方上传器说明](https://github.com/megacrit/sts2-mod-uploader#checking-whether-your-upload-was-approved)

v0.3.0 的 `status` 有独立的退出码。先确认执行的是查询命令，再解释返回值。 [查询实现](https://github.com/megacrit/sts2-mod-uploader/blob/v0.3.0/src/StatusCommand.cs) · [状态与退出码](https://github.com/megacrit/sts2-mod-uploader/blob/v0.3.0/src/ReviewStatus.cs)

| 查询结果 | 可以报告什么 |
| --- | --- |
| `Not seen yet`（4） | 状态服务对本次内容返回 404，暂查不到记录。保留原回执，核对条目 ID 与上传记录。无法由此判断排队进度或推断 Steam 提交失败 |
| `waiting`（2） | 服务已登记，等待检查 |
| `approved`（0） | 本次内容通过检查。订阅端收到的版本另查 |
| `not-approved`（3） | 本次内容未通过，按服务实际给出的规则编号和原因记录 |

网络错误、请求失败或解析异常单独记为查询失败。仅为查询状态，无需重新提交内容。

用户另行要求验证玩家可见性或订阅版本时，待条目可公开访问再查同一 ID。验证订阅加载时排除本地同 ID 开发版的遮蔽。

验证订阅版本时，按目标分支比对实际下载包与候选包的关键文件或哈希。条目更新记录、服务端 manifest 和实际下载可能不同步。

## 超时与部分成功

仅有进度提示、上传超时或回执矛盾时，保留本次日志和已有条目 ID，报告「提交结果未确认」。先查本地记录，避免重复提交或新建条目。公开页面不能替代本次上传回执。曾有 v0.2.0 在 `CommittingChanges` 后超时但 Steam 已保存内容的情况，缺少 `mod_id.txt` 也不足以证明未提交。

部分成功时，按本次工具日志分别报告内容、依赖和预览的结果。只处理确认缺失且已获授权的部分。
