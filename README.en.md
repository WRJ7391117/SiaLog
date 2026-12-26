# SiaLog · 侧聊

[中文](README.md) · [Download v1.0.0](https://github.com/WRJ7391117/SiaLog/releases/download/v1.0.0/SiaLog-1.0.0.zip) · [Report a problem](https://github.com/WRJ7391117/SiaLog/issues/new)

SiaLog is a Codex plugin with one built-in Skill. Ask the assistant to keep a running record in a private Page beside the conversation. On a Mac, you can also listen to new replies or keep a separate local HTML record. Recording is off by default.

**The controls and the standard voice are in Chinese.** You can ask questions in English. Copy the Chinese commands below exactly, one message at a time.

## Which setup do I need?

| Goal | Requirements |
| --- | --- |
| Keep a record in a side panel | A client that can create, edit and open private text Pages. The assistant updates the Page on each turn. The terminal alone has no side panel. |
| Read new Page replies aloud | A compatible Mac desktop app, Script Editor with Accessibility access and the Tingting voice |
| Save an offline HTML file | macOS and Python 3.9+ at `/usr/bin/python3`. No third-party Python packages required. |
| Capture local turns automatically | The full plugin and a local Codex host that supports both trusted hooks described below |

The Page is subject to the host's storage and sharing rules. Local HTML is a separate record. They do not sync with each other or across conversations.

## Install the plugin

1. Download the [release ZIP and its SHA-256 file](https://github.com/WRJ7391117/SiaLog/releases/tag/v1.0.0). To check the ZIP, run `shasum -a 256 -c SiaLog-1.0.0.zip.sha256` in the folder containing both files. The expected result is `OK`. The checksum applies to the named release asset.
2. Extract the ZIP to a directory you will keep. In Terminal, type `cd` and a space, drag the extracted folder into the window, then press Return. Run `ls -a`. You should see `.agents`, `plugins`, `README.md` and `voice`.
3. Run `codex plugin --help`. If this command is missing, see the [Codex CLI guide](https://developers.openai.com/codex/cli/) or use the Skill-only option below.

Run these commands from the extracted folder, checking each result before proceeding.

```sh
codex plugin marketplace add .
codex plugin add sialog@sialog-local
codex plugin list --marketplace sialog-local
```

The final command should list `sialog` version `1.0.0` as installed. The dot in the first command registers the current directory as a local plugin marketplace. Keep the directory in place.

**Skill only.** For the side Page without local capture hooks, copy the entire [sialog Skill folder](plugins/sialog/skills/sialog/) into `~/.codex/skills/` or the `skills/` directory of your configured `CODEX_HOME`. Check that `skills/sialog/SKILL.md` exists. Use `$sialog 开启沟通模式` to invoke this copy. Choose one installation method to avoid duplicates.

## Try a first conversation

Open a new conversation in a client using the same Codex configuration. Send these as separate chat messages.

1. `开启沟通模式` opens or reuses the Page. A new Page starts empty.
2. `Please reply with just the word Ready.` The Page should gain a line starting with `你：` for your question and another starting with `我：` for the assistant.
3. `关闭沟通模式` stops future additions and retains the Page.
4. Ask another question and verify that the Page has not changed.

If the first instruction is missed, invoke the full plugin with `$sialog:sialog 开启沟通模式`. Reopening resumes at the end of the current Page. It does not backfill the gap. Start again in each new conversation. A client without Page tools can still use the HTML workflow.

## Read the side Page aloud on a Mac

The optional [listener](plugins/sialog/skills/sialog/scripts/listener.js) uses macOS Accessibility to read a selected region in the foreground app with bundle identifier `com.openai.codex`. Review the source and the permission before running it. Skip this feature if you do not want to grant that access.

1. Make sure no other reader is running. In Script Editor, create a new document, select **JavaScript**, paste the listener source, and run it once.
2. Complete one turn so the Page contains both `你：` and `我：`. Place the pointer over its body, hold **Shift alone for about 1.5 seconds**, release, then wait about 4 seconds.
3. Ask for a new reply, for example `请只回答「欢迎使用侧聊」。` Existing text is skipped. Only new assistant lines are queued after the text has been stable for 3 seconds.
4. After switching Pages or rewriting earlier text, bind again. Add the test line **after** binding. If the region mixes buttons with text, the reader may reject it.

From the extracted project root, run `/bin/zsh plugins/sialog/skills/sialog/scripts/control.zsh status` to check the reader. `lock-held/listening` means it last reported that it was listening. A `rebind-` status means that you should bind the target again. Use the Stop button in Script Editor to end the reader. Closing the Page log alone leaves this process running.

## Save local HTML

Run this isolated example from the project root before enabling any hooks. It uses sample text, produces no sound and writes to a temporary directory. The last line prints the HTML path. In Finder, press **Shift + Command + G** and paste the path.

```sh
(
  set -e
  demo_dir=$(mktemp -d)
  export SIALOG_DATA_DIR="$demo_dir"
  ./voice start demo --quiet
  printf '%s' 'How is the build?' | ./voice append demo user --id 1
  printf '%s' 'The build passed.' | ./voice append demo assistant --id 1
  ./voice stop demo
  ./voice page demo
)
```

Expect `"records": 2` and `"mode": "off"` in the stop result. To retain future records, run commands in your regular environment with a distinct task name. Reuse the ID when retrying a message. Use a new ID for a new turn. Reusing one ID with different text for the same role and source returns an error.

- `./voice list` lists task metadata. `./voice status demo` reports the mode, path and speech counts for one task.
- `./voice start demo` enables speech for new assistant entries. `./voice start demo --quiet` switches to silent recording.
- `./voice check-voice` synthesizes a temporary WAV without playback. A positive frame count confirms synthesis only.
- `./voice stop demo` stops the named task, cancels queued speech and keeps history. A manual task needs its own stop command.
- `./voice page demo` rebuilds the HTML from SQLite. Edits made directly to the HTML will be lost.

### Optional automatic capture

Review [the hooks](plugins/sialog/hooks/hooks.json) and [the handler](plugins/sialog/scripts/voice.py) before trusting them. The host must support `UserPromptSubmit` and `Stop` and supply session and turn IDs. Trusted hooks receive events even when storage is off. If you do not want a process to receive events, leave the hooks untrusted or install only the Skill.

| Send this exact message | Result in a supported host with both hooks trusted |
| --- | --- |
| `只记录沟通` | Start saving future turns locally without audio |
| `开启沟通播报` | Save turns locally and speak new assistant replies |
| `关闭沟通模式` | Stop local capture for this session and keep history |
| `开启沟通模式` | End automatic local capture for this session and switch back to the side Page |

Do not add punctuation to control messages. Check for a local path or verify the actual session using `./voice list`. If no events arrive, use manual recording. Do not combine manual and automatic capture for the same turn or run both speech methods at once.

## Privacy, updates and removal

Local capture stores raw prompts and final replies in plaintext under `~/Library/Application Support/SiaLog/`. The database is `records.sqlite3` and the HTML files are in `pages/`. Use `SIALOG_DATA_DIR` or `./voice --data "/path/to/folder" list` to select another directory. All related processes must use the same directory. Stop before entering sensitive content. Avoid shared or synchronized folders.

Deleting an HTML page does not remove the database entry. Stop active tasks before backing up the entire data folder. To remove all local history, verify the actual folder, stop all writers, make any needed backups, and move that folder to the Trash. Manage hosted Pages separately.

To update or remove the plugin, stop the reader and recording first.

```sh
codex plugin remove sialog@sialog-local
codex plugin marketplace remove sialog-local
```

To update, run the installation steps from the new release folder and review the hooks again. Uninstalling leaves your local history intact. For a Skill-only install, move only the `sialog` folder out of your personal skills directory.

For a bug report, include the OS and Codex versions, installation method, a minimal example using invented text, and what you observed. Remove transcripts, tokens, personal paths and screenshots of private content.

## License

[MIT + NO CLAUDE 1.0](LICENSE) (`LicenseRef-MITNC-1.0`). This is a source-available license with an explicit exclusion for Anthropic and other parties defined in Section 2. It does not meet the [OSI Open Source Definition](https://opensource.org/osd). Keep the full license and restrictions with redistributed copies.
