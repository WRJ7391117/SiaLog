# Mac 语音与本地记录

## 朗读右侧页面

这是一种独立的页面朗读方式。它通过 macOS 辅助功能读取所选文字区域，在本机调用中文语音 Tingting。它只匹配应用标识 `com.openai.codex`，不支持浏览器里的聊天页面。

**使用前先了解权限。** 辅助功能权限授予运行脚本的应用，范围比单张页面更广。先阅读 [源代码](scripts/listener.js)。只使用已有权限，未授权时停在说明步骤。用户可在「系统设置 → 隐私与安全性 → 辅助功能」查看自己的设置。日常记录和离线 HTML 都不需要这项权限。

### 第一次启动

1. 在当前对话发送「开启沟通模式」，再发送一条测试问题，检查右侧页已有「你：」和「我：」两种行。此时不要测试声音。
2. 确认没有其他播报脚本运行。在 Mac 上按 Command + 空格，搜索「脚本编辑器」并打开。已有实例时直接跳到下方的绑定步骤。
3. 新建文稿，在文稿顶部的语言选择框中将 AppleScript 切换为 **JavaScript**。打开 [listener.js](scripts/listener.js) 并复制完整文件内容。在 GitHub 上可使用文件右上角的复制原始文件按钮，避免把网页、行号和说明一起粘贴进来。
4. 粘贴后点一次三角形运行按钮。保持文稿打开。此时脚本等待你选定正文，不会回读旧消息。

### 绑定和试听

1. 回到目标窗口。把鼠标停在右侧页的文字上，避开标题、空白、按钮和聊天输入框。只按住 Shift 约 1.5 秒，松开并等待约 4 秒。绑定时已经显示的内容会被跳过。
2. 在无敏感内容的测试页末尾先追加「你：这行静音」，等待 4 秒。再另起一行追加「我：播报测试一」，等待 4 秒。预期只听到一次“播报测试一”。系统接受语音请求不等于实际听到。
3. 如切换页面、布局变化、改写旧文字或失联，回到目标页重复第 1 步，再追加新句。只朗读稳定至少 3 秒的新增行。失联期间的文字、行内续写和无前缀续行可能跳过。

**注意 Shift 的位置。** 脚本运行时，在目标应用中单独按住 Shift 会尝试按当前鼠标位置重新绑定。意外切换后请重新选择目标内容。窗口复用时旧节点也可能未及时失效，处理敏感内容前先点脚本编辑器的方形停止按钮。

### 检查状态与停止

从解压后的项目根目录运行下方命令。控制工具需要 Python 3。只复制了 Skill 时，在该副本目录内运行 `/bin/zsh scripts/control.zsh status`。

```sh
/bin/zsh plugins/sialog/skills/sialog/scripts/control.zsh status
```

| 状态或关键词 | 处理方式 |
| --- | --- |
| `awaiting-page` | 回到正文并按住 Shift 绑定 |
| `baseline-settling` | 等正文不再变化，暂时不要追加 |
| `lock-held/listening` | 最近检查时已监听，另起一行测试 |
| `rebind-…` | 重新选择目标正文。检查两种说话人是否都在，避免混有按钮等控件的区域 |
| `speech-accepted` | 系统已接受一次请求，仍需确认听感 |
| `voice-unavailable` / `access-unavailable` | 检查语音是否可用、脚本编辑器是否拥有访问权限 |
| `lock-free` | 当前未持有实例锁，旧状态可能过时 |

优先在脚本编辑器停止当前文稿。核实是目标实例后，也可将上方命令的 `status` 改为 `stop`，随后再查一次 `status`。如果控制工具与脚本编辑器使用不同的临时目录，两者可能看不到同一把锁。此时以脚本编辑器为准，不要反复启动。

诊断只记录状态、控件角色和文本长度，比较中的正文和待播语句保留在进程内。为兼容旧版，临时目录沿用 `skydive-page-voice-recovery-v1` 这把实例锁的目录名。

## 直接保存本地 HTML

这一选项需要完整插件、Mac 和 Python 3.9 以上。它与右侧页面相互独立。仅在用户选择本地存储时启用。默认明文目录为 `~/Library/Application Support/SiaLog`。命令关闭后仍保留历史。开启自动钩子后会原样记录普通提问和最终回复，输入敏感内容前应关闭。

在插件根目录执行以下示例。手动记录时为每个任务使用唯一名称。把正文作为标准输入传入，不拼进命令。每轮使用新编号，重试复用同一编号。

```sh
/usr/bin/python3 -B scripts/voice.py start demo --quiet
printf '%s' '完成了吗？' | /usr/bin/python3 -B scripts/voice.py append demo user --id 1
printf '%s' '已完成。' | /usr/bin/python3 -B scripts/voice.py append demo assistant --id 1
/usr/bin/python3 -B scripts/voice.py status demo
/usr/bin/python3 -B scripts/voice.py stop demo
```

仅在需要播放时省略 `--quiet`。语音合成失败仍保留文本。播放状态 `played` 只代表播放器成功退出。自动钩子使用实际会话标识，手工示例中的 `demo` 不能替代它。
