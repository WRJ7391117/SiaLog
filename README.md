# SiaLog · 侧聊

[English](README.en.md) · [下载 1.1.0](https://github.com/WRJ7391117/SiaLog/releases/download/v1.1.0/SiaLog-1.1.0.zip) · [完整使用指南](docs/guide.md) · [故障排查](docs/guide.md#troubleshooting) · [许可](LICENSE)

**想一边做事一边听回复？** 在支持右侧页面的 Mac 客户端中，口述或输入 **「启动对话模式」** 并发送。结束时说 **「关闭对话模式」**。助手把每轮提问和回答留在当前对话的右侧页，电脑只朗读新回复。

只想记录文字，继续使用「开启沟通模式」和「关闭沟通模式」。默认关闭记录。语音输入由客户端或系统听写完成，SiaLog 不会在后台监听麦克风。

例如，你在调试一块开发板，希望一边动手一边听回答。右侧会留下这样的文字。

> 你：下一步先检查哪里？
>
> 我：先断开电源，再检查排线有没有插反。
>
> 你：方向正确。接下来呢？
>
> 我：检查排线两端的锁扣有没有扣紧。

这里的 **你** 是提问者，**我** 是助手。右侧页由助手逐轮更新。SiaLog 默认不记录，也不会把其他会话的历史自动搬过来。

## 先选你要的功能

| 我想做什么 | 需要什么 | 从哪开始 |
| --- | --- | --- |
| 在对话右侧看记录 | 支持读写私有文本页并能打开右侧面板的客户端 | [安装插件](#install)，也可[只装 Skill](docs/guide.md#skill-only) |
| 听右侧页的新回复 | 兼容的 Mac 桌面应用、已有辅助功能访问、Python 3 和 Tingting 语音 | [绑定右侧页](#listen) |
| 把记录保存在 Mac 上 | 本机 Python 3.9 以上。自动写入还需受信任的 Codex 钩子 | [本地记录](docs/guide.md#local) |
| 没有右侧页，先试试看 | Mac、Python 3.9 以上，无需连接 Codex | [静音演示](#demo) |

这是一款包含一个 Skill 的 Codex 插件。只使用右侧页时，无需启动语音、安装 Python 包或信任本地记录钩子。**终端里的 Codex CLI 本身不提供右侧页面。**

<a id="install"></a>
## 安装插件

1. [下载 SiaLog-1.1.0.zip](https://github.com/WRJ7391117/SiaLog/releases/download/v1.1.0/SiaLog-1.1.0.zip)，解压到准备长期保留的目录。安装后不要随意移动该目录。
2. 在 Mac 打开「终端」，输入 `cd` 和一个空格，把解压后的 `SiaLog-1.1.0` 文件夹拖进终端，按回车。运行 `ls -a`，应能看到 `.agents`、`plugins`、`README.md` 和 `voice`。
3. 确认 `codex plugin --help` 能显示插件命令。如果找不到 `codex`，请先查看[准备工作](docs/guide.md#requirements)。已有该插件的用户请看[更新步骤](docs/guide.md#upgrade)。

在刚才的终端中逐行执行。每条成功后再继续。

```sh
codex plugin marketplace add .
codex plugin add sialog@sialog-local
codex plugin list --marketplace sialog-local
```

最后一条应列出已安装的 `sialog`，版本为 `1.1.0`。第一条命令最后的点代表当前目录。`sialog-local` 是本地插件目录的注册名，`sialog` 是其中的插件。

## 第一次使用

在能打开右侧文本页、使用相同 Codex 配置的客户端里新建对话。下面的文字发给助手，**不要粘进终端**。

| 顺序 | 逐条发送 | 预期结果 |
| --- | --- | --- |
| 1 | `开启沟通模式` | 打开一张空页，或继续使用当前对话已有的页 |
| 2 | `请只回答「测试通过」。` | 页尾新增你的提问和一行「我：测试通过」 |
| 3 | `关闭沟通模式` | 保留页面，停止追加 |
| 4 | `请只回答「第二次测试」。` | 聊天里有回复，右侧记录不再增加 |

没有识别第一句时，改发 `$sialog:sialog 开启沟通模式`。再次开启会在原页继续，跳过关闭期间的内容。切换任务后要在新对话中重新开启。

如果客户端只有聊天和命令行，安装成功后仍可能缺少建页工具。此时可使用下方的本地演示。**右侧页面和本地 HTML 是两份独立的记录**，两者不会自动同步。

<a id="listen"></a>
## 在 Mac 上听右侧页

### 日常只要两句话

1. 在安装或加载本版 Skill 的对话里，单独发送 **「启动对话模式」**。用听写时，先确认文字已作为一条消息发出。等助手确认页面和监听器都已就绪。首次使用还需要客户端允许执行本地命令。
2. 正常提问。例如发送「请只回复『第一步已完成』」。等新回复写到右侧页并稳定约 3 秒，应听到一次。再提一次问题，应继续播放。
3. 单独发送 **「关闭对话模式」** 或「结束对话模式」。停止本页的记录与播报，历史保留。切换任务后，在目标对话重新说「启动对话模式」。

当 Skill 未被识别时，完整插件可发送 `$sialog:sialog 启动对话模式`，单独复制的 Skill 可发送 `$sialog 启动对话模式`。正在讨论或引用口令时不会开启记录。

### 第一次使用和遇到问题时

需要兼容的 Mac 客户端、已有辅助功能访问的运行宿主、系统中文语音 Tingting 和 `/usr/bin/python3`。请先读[权限、口令和故障说明](plugins/sialog/skills/sialog/voice.md)。只用右侧页朗读不需要信任本地 HTML 钩子。

- 宿主允许持续运行时，Skill 可以直接启动监听器。若宿主会在回复结束时回收进程，在已有权限的脚本编辑器里运行一次新版 [listener.js](plugins/sialog/skills/sialog/scripts/listener.js)，保持文稿运行。以后可直接用口令选页。
- 看到提示等待选页时，先回到本任务的右侧页，重新发送「启动对话模式」。遇到不兼容的页面布局时才需要[手动用 Shift 选页](plugins/sialog/skills/sialog/voice.md#manual)。
- 从 1.0.0 升级时，先停旧监听器。先前已打开的脚本文稿仍是旧代码。请按[更新步骤](docs/guide.md#upgrade)换用新版本，避免两个版本同时发声。

<a id="demo"></a>
## 不用右侧页也能试

在解压目录的终端里运行。此示例只使用虚构文字，保存到单独的临时目录，不播放声音。

```sh
(
  set -e
  demo_dir=$(mktemp -d)
  export SIALOG_DATA_DIR="$demo_dir"
  ./voice start demo --quiet
  printf '%s' '进展如何？' | ./voice append demo user --id 1
  printf '%s' '已完成。' | ./voice append demo assistant --id 1
  ./voice stop demo
  ./voice page demo
)
```

停止时输出应含 `"mode": "off"` 和 `"records": 2`。最后一行是 HTML 文件的绝对路径。在访达中按 **Shift + Command + G**，粘贴该路径并打开，就能看到两条记录。临时目录可能被系统清理，请勿用它保存正式记录。

## 继续使用

- [选择安装方式、核对下载包、只装 Skill](docs/guide.md#requirements)
- [设置自动本地记录、手动追加和语音检查](docs/guide.md#local)
- [找到记录、备份、清理和保护隐私](docs/guide.md#privacy)
- [更新、卸载与常见问题](docs/guide.md#upgrade)
- [运行测试、构建发布包、报告问题](docs/guide.md#maintainers)

**隐私提醒**　右侧页遵循客户端的保存与同步规则。本地模式把原始提问和最终回复以明文保存在 Mac。不要记录密码、密钥或不应保留的内容。卸载插件会保留数据。

## 许可

[MIT + NO CLAUDE 1.0](LICENSE) · `LicenseRef-MITNC-1.0`。本项目提供可查看、修改和再分发的源码。许可第 2 条排除 Anthropic、其关联方及条款列明的其他主体，不符合 [OSI 开源定义第 5 条](https://opensource.org/osd)。独立用户可为自己的目的选择工具，这不会授予 Anthropic 保留、训练或评估本作品的权利。请保留完整许可及其限制，以英文许可原文为准。

许可文本取自 [the-shop/mitnc v1.0](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE)，仅替换版权行。
