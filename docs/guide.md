# SiaLog 使用指南

[返回首页](../README.md) · [安装](#requirements) · [本地记录](#local) · [数据管理](#privacy) · [更新与卸载](#upgrade) · [排错](#troubleshooting) · [开发验证](#maintainers)

<a id="requirements"></a>
## 1. 准备工作

先决定记录要放在哪里。右侧页跟着当前对话走，本地 HTML 只在指定电脑的数据目录里。选择一种方式试通后，再决定是否需要语音。

| 功能 | 怎么检查 | 缺少条件时怎么办 |
| --- | --- | --- |
| 安装完整插件 | 在终端运行 `codex --version` 和 `codex plugin --help`，后者应列出 `marketplace`、`add` 和 `list` | 查阅 [Codex CLI 官方说明](https://developers.openai.com/codex/cli/)，或只复制 Skill |
| 使用右侧页 | 客户端能为当前对话创建、编辑私有文本页并在右侧显示 | 选择本地 HTML，或请助手给出可手动粘贴的内容 |
| 本地 HTML | 运行 `/usr/bin/python3 --version`，需 3.9 或更高 | 检查系统 Python 与开发者工具是否可用。此发行版的启动脚本和钩子使用这个固定路径 |
| 自动记录本地 HTML | 宿主能向插件发送用户提问和轮末回复事件，并允许逐项审阅钩子 | 使用下方手动记录步骤 |
| 朗读本地 HTML 的新回复 | 在项目根目录运行 `./voice check-voice`，应显示 `frames` 大于 0 | 先用 `--quiet` 记录，稍后排查系统语音 |
| 朗读右侧页 | 桌面应用标识为 `com.openai.codex`，脚本编辑器有辅助功能访问，系统有 Tingting | 查看 [Mac 语音说明](../plugins/sialog/skills/sialog/voice.md)，不需要页面朗读时跳过 |

本地记录与语音工具只处理文字和系统合成语音，不使用麦克风。完整的本机功能以 macOS 为目标，未验证 Windows 或 Linux。请在自己信任的电脑上运行。

### 下载和核对

打开 [v1.0.0 发布页](https://github.com/WRJ7391117/SiaLog/releases/tag/v1.0.0)，在 Assets 下载 `SiaLog-1.0.0.zip`。要检查下载包是否完整，再下载同名的 `.sha256` 文件。将两个文件放在同一目录，在这个目录的终端执行校验。

```sh
shasum -a 256 -c SiaLog-1.0.0.zip.sha256
```

应显示 `SiaLog-1.0.0.zip: OK`。GitHub 自动生成的 Source code 压缩包有自己的打包方式，不能用这个校验文件核对。如果浏览器已经自动展开 ZIP，先保留原始压缩包再核对。

解压后把目录移到长期保留的位置。下面所有 `./voice` 命令都在含有 `voice`、`plugins` 和 `.agents` 的目录执行。在终端用 `pwd` 看当前位置，`ls -a` 可以显示隐藏目录。

熟悉 Git 的用户也可以直接取版本标签。两种下载方式选一种即可。

```sh
git clone --branch v1.0.0 --depth 1 https://github.com/WRJ7391117/SiaLog.git
cd SiaLog
```

### 安装完整插件

```sh
codex plugin marketplace add .
codex plugin add sialog@sialog-local
codex plugin list --marketplace sialog-local
```

第一步登记本地目录，第二步安装其中的插件，第三步核对结果。支持 JSON 输出的版本还可以运行 `codex plugin list --marketplace sialog-local --json`，核对 `installed` 和 `enabled`。

使用相同账号和配置打开新对话。输入 `$` 查找 SiaLog，或发送 `$sialog:sialog 开启沟通模式`。插件名与内置 Skill 名都叫 `sialog`，所以两者之间有一个冒号。看到右侧页后，完成一轮对话，确认页尾出现两种说话人，再试着关闭。

<a id="skill-only"></a>
### 只复制 Skill

如果只想用助手维护右侧页，可以跳过插件安装。

1. 在下载的项目中打开 `plugins/sialog/skills/`，复制里面整个 `sialog` 文件夹。选中正确的文件夹时，里面直接有 `SKILL.md`、`agents`、`scripts`、`voice.md` 和 `LICENSE`。
2. 在访达按 **Shift + Command + G**，输入 `~/.codex/skills/`。如果你配置了其他 `CODEX_HOME`，使用对应的 `skills/` 子目录。目录不存在时可在自己的 Codex 主目录中建立。
3. 将整个文件夹放入该目录。如果已经有同名目录，先保留旧版，不要直接覆盖。最终入口应为 `~/.codex/skills/sialog/SKILL.md`。
4. 在新对话中发送 `$sialog 开启沟通模式`。单独安装的调用名没有插件前缀。这个副本包含 Mac 页面监听器，不包含本地数据库工具和自动记录钩子。

同时安装完整插件和同名 Skill 可能产生两个候选项。保留其中一种，重新打开对话再检查。

## 2. 日常使用右侧页

- 开启时已有记录页会继续使用，新建页的正文为空。开关口令本身不写入记录。
- 每轮由助手追加可见的用户发言和最终答复。助手停下后没有独立后台抄录。需要补一轮时，明确说「请核对页尾，只补上刚才遗漏的那一轮」。
- 同一任务关闭后重开，保留之前的文字。切换任务后重新开启，不会自动导入另一任务的内容。
- 自己在页尾输入时使用普通文本，一行一个说话人。不要给前缀加粗或加项目符号。页面朗读依赖连续追加，尽量避免改写历史。
- 若要听声音，按 [右侧页朗读步骤](../plugins/sialog/skills/sialog/voice.md) 绑定。用于记录的口令不会替你启动或关闭脚本编辑器。

<a id="local"></a>
## 3. 把记录保存到 Mac

### 3.1 自动记录

选择此方式前请看 [钩子声明](../plugins/sialog/hooks/hooks.json) 和 [本地处理代码](../plugins/sialog/scripts/voice.py)。核对安装目录与你下载的版本一致。在提供 Hooks 管理的 Codex 客户端里，打开设置中的 Hooks 或钩子页面，分别检查 `UserPromptSubmit` 和 `Stop`。只有愿意让本机进程接收相应事件时才信任它们。没有这个设置、没有权限或无法核对来源时，跳到手动记录。

| 事件 | 本机脚本收到什么 | 保存规则 |
| --- | --- | --- |
| `UserPromptSubmit` | 会话与轮次标识、用户提问 | 独立口令切换模式，其余文字仅在本地记录已启用时保存 |
| `Stop` | 同一轮的最终助手回复 | 只接受对应提问已记录的回复，跳过空回复、子代理和关闭前迟到的回复 |

钩子有机会接收每一轮事件。**关闭保存和撤销钩子信任是两件事。** 如果不希望事件交给本机脚本，请停用相关钩子或仅安装 Skill。

先用无隐私内容试一次。下面每行都是一条独立消息。发送时不要加引号、句号、说明或代码围栏。

```text
只记录沟通
请只回答「第一轮」。
开启沟通播报
请只回答「第二轮」。
关闭沟通模式
请只回答「第三轮」。
```

预期第一轮静音保存，第二轮保存并尝试朗读助手回复，第三轮不再保存。控制消息及其回复不应进入记录。开启时注意是否收到助手或宿主返回的本地页面路径。如果没有，先查状态。

```sh
./voice list
```

列表包含任务标识、模式、条数、页面路径和播报统计。自动记录使用实际会话标识。只核对自己的目标会话，不要根据最近修改时间猜测。将下面的示例标识改为已确认的真实值。

```sh
./voice status '会话标识'
./voice page '会话标识'
```

`status` 显示状态，`page` 从数据库重建 HTML 并输出完整路径。复制路径，在访达按 **Shift + Command + G** 打开。记录开启时网页大约每 5 秒刷新一次，关闭后保留静态页。重开任务后，旧标签页可能需要手动刷新。

切回 `开启沟通模式` 会停止该会话由钩子管理的本地记录，然后由助手维护右侧页。`关闭沟通播报` 也能单独停止本地记录。若钩子不可用，不要仅凭发送了口令判断已经停止，使用实际标识查询并执行 `./voice stop '会话标识'`。

### 3.2 手动记录

适合没有钩子、希望逐条选择保存内容的用户。先在终端中为任务取一个独立名字。本例使用 `desk-test`。不要把它当成其他会话的编号。

```sh
./voice start desk-test --quiet
printf '%s' '是否完成装配？' | ./voice append desk-test user --id turn-01
printf '%s' '还需要检查螺丝。' | ./voice append desk-test assistant --id turn-01
./voice status desk-test
./voice page desk-test
./voice stop desk-test
```

第一次试用后，`records` 应为 2，`speech.silent` 应为 2，关闭后 `mode` 应为 `off`。同名任务重新开启会继续使用原记录。

需要实际播放时再执行下一组。使用合成示例，确保周围环境适合播放声音。

```sh
./voice check-voice
./voice start desk-test
printf '%s' '检查完成。' | ./voice append desk-test assistant --id turn-02
./voice status desk-test
```

播报是异步的。等到播放结束再执行 `./voice stop desk-test`。立即停止可能取消排队中的语音。手动记录以任务名为准，聊天口令无法可靠控制另取名字的手工任务。

| 参数或命令 | 含义 |
| --- | --- |
| `start 名称 --quiet` | 开启或切换为静音 |
| `start 名称` | 开启记录，之后新加入的助手内容才会朗读 |
| `append 名称 user` | 保存提问，始终静音 |
| `append 名称 assistant` | 保存回复，是否朗读取决于当前模式 |
| `--id 编号` | 同一轮的两种角色可共用编号。重试用原编号，新消息换新编号 |
| `stop 名称` | 仅停止这个任务，保留历史 |
| `page 名称` | 从数据库重建页面，手动改过的 HTML 会被覆盖 |

同一任务、来源、角色和编号下，相同正文重试只记一次，不同正文会报冲突。省略编号每次都会生成新的标识。不要让手动追加和自动钩子重复记录同一轮。

### 3.3 看懂语音状态

| 状态 | 含义 |
| --- | --- |
| `silent` | 无需播放，包括提问和静音模式下的回复 |
| `pending` / `playing` | 等待播放或正在处理 |
| `played` | 播放器成功退出，实际是否听到还要现场确认 |
| `cancelled` | 停止或静音时已取消 |
| `failed` | 合成或播放失败，原文字仍保留，可看 `last_speech_error` |

<a id="privacy"></a>
## 4. 数据、备份与清理

右侧页由宿主管理。删除本地 HTML、卸载插件或关闭记录不会删除右侧页。需要移除右侧页时在客户端管理对应页面。

本地模式默认使用 `~/Library/Application Support/SiaLog/`。在访达按 **Shift + Command + G**，粘贴目录即可打开。

| 内容 | 用途 |
| --- | --- |
| `records.sqlite3` | 原始提问、最终回复、时间、任务标识、模式与播放状态 |
| `pages/task-数字.html` | 浏览器可读的派生页面 |
| `speech.lock` | 协调语音工作进程 |

- 原文未加密。若会话中可能出现密码、密钥、个人健康信息或工作机密，应在输入之前关闭记录。不要把数据目录放进仓库、同步盘或共享文件夹。
- 数据目录优先级从高到低为命令行 `--data`、环境变量 `SIALOG_DATA_DIR`、默认目录。全局参数放在子命令前，例如 `./voice --data "$HOME/SiaLog-demo" list`。在终端中设置的环境变量不一定能传给从桌面启动的 Codex。
- 备份前停止相关任务，确认没有进程继续写入，再复制完整数据目录到受保护的位置。只复制 HTML 可以留一份只读快照，不能恢复任务状态。
- 仅删除 HTML 无法删除数据库中的文字。当前没有按任务清除数据库的命令。需要清空所有本地历史时，先核对实际路径、停止所有使用该目录的任务并备份，再用访达移走整个数据目录。其他备份或已分享的副本仍需分别处理。

<a id="upgrade"></a>
## 5. 更新或卸载

先关闭记录，检查本机任务状态，停止自己启动的监听器。更新前保留原安装目录和数据备份。以下两条命令分别移除插件和本地插件目录的注册信息。

```sh
codex plugin remove sialog@sialog-local
codex plugin marketplace remove sialog-local
```

要更新，进入新版本的解压目录再次执行安装步骤，核对版本号。插件内容改变后，按宿主提示重新审阅钩子。要卸载，到这里即可。原数据目录仍然存在。

只复制了 Skill 的用户可以移走自己的 `skills/sialog` 目录。不要移走整个 `skills` 目录。先验证没有其他同名副本，再打开新对话。

<a id="troubleshooting"></a>
## 6. 常见问题

| 现象 | 先检查什么 |
| --- | --- |
| `command not found: codex` | 安装并配置 CLI，重新打开终端。只有桌面应用时也可试试只复制 Skill |
| `marketplace add .` 找不到清单 | `ls -a` 是否有 `.agents`。只复制可见文件会漏掉隐藏目录，重新解压完整包 |
| 提示目录已注册 | 先运行 `codex plugin marketplace list` 查看来源。已有安装时按更新步骤处理，避免覆盖别的目录 |
| 插件已列出，口令无效 | 确认客户端和终端使用同一配置，在新对话显式调用 `$sialog:sialog 开启沟通模式`。单装 Skill 时用 `$sialog` |
| 右侧页没打开 | 核对客户端是否支持创建和侧边打开文本页。如果只返回排队状态，先回到发起指令的对话 |
| 页面打开但只有空白 | 发送一轮普通提问。开启口令不会作为记录写入。若仍无变化，请助手读回该页并检查页尾 |
| 右侧页有文字但没有朗读 | 检查是否已有两种说话人，重新绑定，等约 4 秒后再测试一条全新的「我：」行 |
| 出现两次声音 | 检查是否同时启用了脚本编辑器和本地语音，或另一个版本的监听器仍在运行 |
| 本地口令没有回执或文件 | 核对两个钩子是否被宿主支持、是否均受信任。确认会话标识和数据路径，先跑首页的静音演示 |
| 找不到以前的记录 | 检查任务名、环境变量、`--data` 以及终端和桌面应用的配置是否一致 |
| `./voice` 提示没有执行权限 | 在仓库根目录用 `/usr/bin/python3 -B plugins/sialog/scripts/voice.py list` 代替 `./voice list`。其他子命令同理 |
| 语音返回 0 帧或 `failed` | 在本机终端检查 `./voice check-voice` 和系统 Tingting 语音。受限环境可能无法合成，先改用静音记录 |

<a id="maintainers"></a>
## 7. 测试、打包和反馈

在项目根目录运行以下命令。开发验证用到 Node.js 18 以上，日常页面记录不需要 Node.js。

```sh
/usr/bin/python3 -B -m unittest discover -v -s tests
node tests/test_listener.js
/usr/bin/python3 -B tests/test_macos.py
/usr/bin/python3 -B release.py
```

第一项用临时数据库和模拟播放器测试记录、去重、停止和失败路径。第二项测试页面文字识别、排队和重新绑定。第三项在 macOS 的隔离临时目录中检查编译、单实例、重启和语音写文件请求。`no-confirmed-audio-data` 说明未确认有效音频，不能用来证明实际出声。

打包脚本使用 [文件清单](../release.py)，生成 `dist/SiaLog-版本号.zip` 和对应的 SHA-256 校验文件。手动验证时还应分别测试右侧页、真实钩子投递和实际听感。

[报告问题](https://github.com/WRJ7391117/SiaLog/issues/new) 时请写明 macOS、Codex 和插件版本、安装方式、用的是哪条路径、最小复现步骤及实际结果。用虚构文字代替对话内容。不要上传真实记录、数据库、凭据、家庭目录路径或包含私人信息的截图。
