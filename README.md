# SiaLog · 侧聊

[English](README.en.md) · [下载 1.0.0](https://github.com/WRJ7391117/SiaLog/releases/download/v1.0.0/SiaLog-1.0.0.zip) · [完整使用指南](docs/guide.md) · [故障排查](docs/guide.md#troubleshooting) · [许可](LICENSE)

**在 Codex 对话右边留一份可回看的记录。** 发送「开启沟通模式」，助手就会从下一轮起把提问和回答写到右侧页面。发送「关闭沟通模式」后，记录停在原处，随时可以回看。Mac 用户还可以让电脑只朗读新回复。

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
| 听右侧页的新回复 | 兼容的 Mac 桌面应用、脚本编辑器、辅助功能访问、Tingting 语音 | [绑定右侧页](#listen) |
| 把记录保存在 Mac 上 | 本机 Python 3.9 以上。自动写入还需受信任的 Codex 钩子 | [本地记录](docs/guide.md#local) |
| 没有右侧页，先试试看 | Mac、Python 3.9 以上，无需连接 Codex | [静音演示](#demo) |

这是一款包含一个 Skill 的 Codex 插件。只使用右侧页时，无需启动语音、安装 Python 包或信任本地记录钩子。**终端里的 Codex CLI 本身不提供右侧页面。**

<a id="install"></a>
## 安装插件

1. [下载 SiaLog-1.0.0.zip](https://github.com/WRJ7391117/SiaLog/releases/download/v1.0.0/SiaLog-1.0.0.zip)，解压到准备长期保留的目录。安装后不要随意移动该目录。
2. 在 Mac 打开「终端」，输入 `cd` 和一个空格，把解压后的 `SiaLog-1.0.0` 文件夹拖进终端，按回车。运行 `ls -a`，应能看到 `.agents`、`plugins`、`README.md` 和 `voice`。
3. 确认 `codex plugin --help` 能显示插件命令。如果找不到 `codex`，请先查看[准备工作](docs/guide.md#requirements)。已有该插件的用户请看[更新步骤](docs/guide.md#upgrade)。

在刚才的终端中逐行执行。每条成功后再继续。

```sh
codex plugin marketplace add .
codex plugin add sialog@sialog-local
codex plugin list --marketplace sialog-local
```

最后一条应列出已安装的 `sialog`，版本为 `1.0.0`。第一条命令最后的点代表当前目录。`sialog-local` 是本地插件目录的注册名，`sialog` 是其中的插件。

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

1. 先按上面的方法开启沟通模式，完成一轮普通对话。页面里要同时有「你：」和「我：」两种行。
2. 确认没有其他播报脚本正在运行。打开 Mac 的「脚本编辑器」，选择「新建」，把语言切换为 **JavaScript**，粘贴 [listener.js](plugins/sialog/skills/sialog/scripts/listener.js) 的完整源码，运行一次。先阅读[权限与操作说明](plugins/sialog/skills/sialog/voice.md)。
3. 回到对话窗口。把鼠标停在右侧正文上，只按住 **Shift 约 1.5 秒**，松开后等待约 **4 秒**。绑定时已经显示的内容不会朗读。
4. 发送 `请只回答「欢迎使用侧聊」。` 等文字稳定后，应只听到新回复一次。切页返回时重复第 3 步。要停止监听，点脚本编辑器里的停止按钮。

「关闭沟通模式」控制记录。独立运行的脚本编辑器仍在监听，处理敏感内容前应单独停止。请勿同时开启本地语音和页面朗读。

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
