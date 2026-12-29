# 环境、路径与版本

## 快速发现

目标安装已知且没有版本变化时直接沿用。新环境从技能根目录选一条命令。--brief 只输出安装与版本信息，跳过模组、工坊及用户目录。需要排查存档或重复模组时去掉它。

```powershell
python scripts/discover_sts2.py --brief
python scripts/discover_sts2.py --game-dir '<游戏安装目录>' --hash
python scripts/discover_sts2.py --steam-root '<Steam 客户端目录>'
```

参数路径是示例，脚本输出才是当前机器的发现。显式路径不可用时报告错误；没有找到 Steam 时不遍历所有磁盘。Steam 客户端“属性 → 已安装文件 → 浏览”是可靠的人工入口。库可能分布在多个盘，用 Steam 根下 `steamapps/libraryfolders.vdf` 找库，再读 `steamapps/appmanifest_2868840.acf` 的 `installdir`。

脚本不会替用户选择多个安装中的开发目标。发现零个或多个候选时，结合当前工程引用和 Steam 分支确定目标。Proton、容器、便携安装用显式参数补充，不从宿主系统默认路径推断其实际 `user://`。

如果 Windows 隔离实例用目录联接共享 `data_sts2_…`，发现脚本会跳过该联接，可能报告缺少 `sts2.dll`。对真实安装目录运行发现脚本，再分别核对联接实际指向的程序集哈希、隔离实例的 `--user-dir` 和本次启动日志。避免因为扫描结果缺一项就重新安装游戏。

## 位置表

`<game>` 指运行的游戏可执行文件所在目录；macOS 安装根和 bundle 内目录要区分。

| 内容 | 常见位置 / 查证方法 |
| --- | --- |
| Steam App ID | `2868840` |
| Windows/Linux 安装 | `<SteamLibrary>/steamapps/common/Slay the Spire 2`，最终读 appmanifest |
| Windows 主程序/资源包 | `<game>/SlayTheSpire2.exe`、`SlayTheSpire2.pck` |
| Windows C# 代码 | `<game>/data_sts2_windows_x86_64/sts2.dll` |
| 相邻依赖 | 同 data 目录的 `GodotSharp.dll`、`0Harmony.dll`、其他游戏依赖；仅在实际需要时引用 |
| Linux/macOS 程序集 | 搜索安装目录内的 `sts2.dll`；平台目录和应用 bundle 结构不同，不拼 Windows 后缀 |
| 本地模组 | Windows/Linux：`<game>/mods`；macOS：`SlayTheSpire2.app/Contents/MacOS/mods` |
| Workshop 下载 | `<SteamLibrary>/steamapps/workshop/content/2868840/<PublishedFileId>/...`，每个条目里可能再有一个模组目录 |
| Windows `user://` | `%APPDATA%\SlayTheSpire2` |
| 原生 Linux `user://` | 通常 `$XDG_DATA_HOME/SlayTheSpire2`，未设置时 `~/.local/share/SlayTheSpire2` |
| 原生 macOS `user://` | `~/Library/Application Support/SlayTheSpire2` |
| 游戏日志 | `user://logs/godot.log`，同目录还有轮换日志；运行时可用 `open logs` |
| 上传器日志 | 上传器运行工作目录的 `mod-uploader.log`，与游戏日志不同 |
| 模组自身配置 | 由该模组代码决定，可能在 `user://` 下，也可能走库的配置 API；不存在统一的 `mod_config` 标准目录 |

跨平台路径参考 [Modding Basics](https://github.com/Alchyr/ModTemplate-StS2/wiki/Modding-Basics) 和 [Testing and Debugging](https://github.com/Alchyr/ModTemplate-StS2/wiki/Testing-and-Debugging)。运行时最终答案是 `ProjectSettings.GlobalizePath("user://")`，特别适用于 Proton/Steam Deck。

## 存档的分层

本机 `v0.111.0` 的 `UserDataPathProvider.GetProfileScopedPath/GetProfileDir`：

```text
<user-root>/steam/<SteamID>/profileN/saves/           原版
<user-root>/steam/<SteamID>/modded/profileN/saves/    modded
<user-root>/steam/<SteamID>/.../profileN/replays/     对应 profile 的回放
<user-root>/logs/                                  日志不跟随账号迁移
```

非 Steam/编辑器运行可能改用 `default/<id>` 或 `editor/<id>`。活动 profile 不一定是 1；旧版本可能留下 `user://saves` 等迁移目录。先看启动日志中的 `Profile-scoped data path initialized` 与当前 profile 配置，再找 `current_run.save`、`progress.save`、历史记录。不要为“存档消失”把整个原版存档覆盖到 modded。

涉及改存档时先关闭正在写该存档的游戏并备份明确的目标。Steam Cloud 可能在启动/退出覆盖文件或恢复旧内容；核对账号、profile、modded 状态、mtime 与日志后再处理。开发调试优先使用测试 profile。详见 [状态与联机](state-and-multiplayer.md)。

## 记录版本的最小信息

新建或迁移时按需记录游戏 `release_info.json`（version/commit）、Steam buildid/BetaKey、`sts2.dll` 路径和必要时的 SHA-256；记录 .NET SDK、`sts2.runtimeconfig.json` 的 tfm、Godot/MegaDot、BaseLib/RitsuLib 实际版本。PCK 头或 GDRE 恢复日志可辅助识别引擎版本。

历史基础示例使用 `v0.111.0` / `41cef1ea` / `net9.0`。近期角色注册和兼容案例使用 `v0.114.0`，对应的本地发行文件曾记录 commit `a7b9a9c0`。同一游戏版本号下可能有不同热修，复用缓存前核对 commit 或程序集哈希。Steam 频道与游戏自身的 `branch` 字段分别记录。

- 工具：`dotnet --list-sdks`、`ilspycmd --version`、`gdre_tools --headless --gdre-version`、编辑器 `--version`。GDRE 的 `--version` 在某些版本显示的是所带 Godot 版本。
- 选择 [MegaDot](https://megadot.megacrit.com/) 或与目标兼容的 Godot .NET。带原生扩展的场景尤其需要匹配的引擎。普通 C# 编译未必需要启动编辑器。
- 旧教程常见 Godot 4.5.1/.NET 9；按目标和当前模板确认，不因网页“最新”就升级项目。见 [模板 Setup](https://github.com/Alchyr/ModTemplate-StS2/wiki/Setup)。

## 重复模组是优先排查项

`v0.111.0 ModManager` 递归发现本地 mods 和工坊条目。**放在 mods 子目录中的 backup/disabled 文件夹仍可能被扫描**；停用要用游戏开关，或移到扫描根之外。

该版本在本地/工坊相同 ID 时比较语义版本：较新者优先，相同或部分无法判定的情形偏向本地；其他重复情形还可能报错。不要依赖此实现永久不变。看 `DisabledDuplicate`、`Loading assembly DLL ...`、PCK 路径，证明此次使用了预期产物。只给文件夹重命名不等于改变 manifest ID。
