"""Black-box tests: synthetic text, private temporary DBs, no speaker or network."""
import concurrent.futures
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "sialog"
SCRIPTS = PLUGIN / "scripts"

FAKE_AUDIO = '''#!/usr/bin/python3
import json, os, pathlib, sys, time, wave
tmp = pathlib.Path(os.environ["PV_TEST_DIR"])
def note(name, text=""):
    with (tmp/"audio.jsonl").open("a") as f:
        f.write(json.dumps([name, text]) + "\\n")
if pathlib.Path(sys.argv[0]).name == "say":
    body = sys.stdin.read().rstrip("\\n")
    note("synth", body)
    if body == "模拟命令错误":
        sys.exit(7)
    with wave.open(sys.argv[sys.argv.index("-o")+1], "wb") as wav:
        wav.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        if body != "模拟空音频":
            wav.writeframes(b"\\x21\\x02" * 12000)
else:
    note("player")
    if (tmp/"long-play").exists():
        time.sleep(15)
    note("finished")
'''


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.text.append(data)


class VoiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="page voice test ")
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.data = self.tmp / "private records"
        self.env = dict(os.environ, PV_TEST_DIR=str(self.tmp), SIALOG_DATA_DIR=str(self.data))
        self.entry = self.tmp / "isolated.py"
        self.entry.write_text(
            "import sys\nfrom pathlib import Path\nsys.path.insert(0,%r)\n"
            "import voice, speech\nvoice.ENTRY=Path(__file__)\n"
            "speech.SAY=%r\nspeech.PLAYER=%r\nsys.exit(voice.entrypoint())\n"
            % (str(SCRIPTS), str(self.tmp / "say"), str(self.tmp / "afplay")))
        for name in ("say", "afplay"):
            binary = self.tmp / name
            binary.write_text(FAKE_AUDIO)
            binary.chmod(0o700)

    def run_cli(self, *args, stdin="", rc=0, entry=None):
        argv = [sys.executable, "-B", str(entry or self.entry), *args]
        result = subprocess.run(argv, input=stdin, text=True, capture_output=True,
                                env=self.env, timeout=15)
        self.assertEqual(result.returncode, rc, (result.stdout, result.stderr))
        return result

    def info(self, task="A"):
        return json.loads(self.run_cli("status", task).stdout)

    def append(self, task, role, body, key, rc=0):
        return self.run_cli("append", task, role, "--id", key, stdin=body, rc=rc)

    def hook(self, kind, task, turn, **fields):
        obj = dict(session_id=task, hook_event_name=kind, turn_id=turn,
                   transcript_path="/not-read/rollout.jsonl", **fields)
        result = self.run_cli("hook", stdin=json.dumps(obj))
        self.assertEqual(result.stderr, "")
        if fields.get("prompt") in ("只记录沟通", "开启沟通播报", "关闭沟通播报"):
            self.assertIn("本地沟通记录", json.loads(result.stdout)["systemMessage"])
        else:
            self.assertEqual(result.stdout, "")

    def audio(self):
        log = self.tmp / "audio.jsonl"
        return [json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []

    def wait_for(self, predicate):
        deadline = time.monotonic() + 10
        while not predicate():
            if time.monotonic() > deadline:
                self.fail("timed out waiting for isolated playback")
            time.sleep(.04)

    def test_incremental_restart_and_roles(self):
        self.run_cli("start", "A", "--quiet")
        self.append("A", "assistant", "历史。", "old")
        self.run_cli("start", "A")
        self.run_cli("start", "A")
        self.append("A", "user", "我：这是用户输入。", "one")
        self.append("A", "assistant", "第一句。\n第二行。", "one")
        self.append("A", "assistant", "第一句。\n第二行。", "one")
        self.append("A", "assistant", "新的一句。", "two")
        self.wait_for(lambda: self.info()["speech"].get("played") == 2)
        self.run_cli("stop", "A")
        self.run_cli("stop", "A")
        self.append("A", "assistant", "关闭后。", "three", rc=1)
        self.run_cli("start", "A")
        self.assertEqual(self.info()["records"], 4)
        self.assertEqual([e[1] for e in self.audio() if e[0] == "synth"],
                         ["第一句。\n第二行。", "新的一句。"])
        self.assertEqual(self.audio().count(["finished", ""]), 2)

    def test_hook_gate_controls_and_late_events(self):
        p, s = "UserPromptSubmit", "Stop"
        self.hook(p, "A", "0", prompt="未开启")
        self.hook(s, "A", "0", last_assistant_message="未开启回复")
        self.assertFalse(self.data.exists())
        self.hook(p, "A", "on", prompt="开启沟通播报")
        self.hook(s, "A", "on", last_assistant_message="控制消息回复")
        self.hook(p, "B", "1", prompt="另一个任务")
        self.hook(s, "A", "0", last_assistant_message="晚到")
        self.hook(p, "A", "1", prompt="普通输入")
        self.hook(s, "A", "1", last_assistant_message=None)
        self.hook(s, "A", "1", last_assistant_message="助手回复")
        self.hook(s, "A", "1", last_assistant_message="助手回复")
        self.hook("SubagentStop", "A", "1", last_assistant_message="子任务")
        self.wait_for(lambda: self.info()["speech"].get("played") == 1)
        self.hook(p, "A", "2", prompt="未完成轮次")
        self.hook(p, "A", "off", prompt="关闭沟通播报")
        self.hook(p, "A", "on", prompt="开启沟通播报")
        self.assertEqual(self.info()["mode"], "off")
        self.hook(p, "A", "quiet", prompt="只记录沟通")
        self.hook(s, "A", "2", last_assistant_message="关闭前轮次的迟到回复")
        self.assertEqual(self.info()["records"], 3)
        self.assertEqual(self.info("B")["records"], 0)
        self.assertEqual(self.audio().count(["synth", "助手回复"]), 1)

    def test_page_commands_never_start_or_duplicate_local_capture(self):
        prompt, stop = "UserPromptSubmit", "Stop"
        self.hook(prompt, "A", "page", prompt="$sialog 开启沟通模式")
        self.hook(prompt, "A", "discuss", prompt="这句只是在解释开启沟通播报")
        self.hook(stop, "A", "discuss", last_assistant_message="不应落盘")
        self.assertFalse(self.data.exists())
        for name, end in (("A", "关闭沟通模式"), ("B", "$sialog:sialog 开启沟通模式")):
            self.hook(prompt, name, "quiet", prompt="只记录沟通")
            self.hook(prompt, name, "pending", prompt="已记录")
            self.hook(prompt, name, "end", prompt=end)
            self.hook(stop, name, "pending", last_assistant_message="晚到的回复")
            self.hook(prompt, name, "after", prompt="不应落盘")
            status = self.info(name)
            self.assertEqual((status["mode"], status["records"]), ("off", 1))
            self.assertNotIn("不应落盘", Path(status["page"]).read_text())
        self.assertEqual(self.audio(), [])

    def test_two_sessions_same_turn_reopen_and_no_cross_write(self):
        prompt, stop = "UserPromptSubmit", "Stop"
        for name in ("A", "B"):
            self.hook(prompt, name, "on", prompt="只记录沟通")
            self.hook(prompt, name, "1", prompt=name + "提问")
        for name in ("B", "A", "A"):
            self.hook(stop, name, "1", last_assistant_message=name + "答复")
        first = Path(self.info("A")["page"])
        other = Path(self.info("B")["page"])
        self.assertNotEqual(first, other)
        self.hook(prompt, "A", "off", prompt="关闭沟通模式")
        self.hook(prompt, "A", "gap", prompt="跳过此句")
        self.hook(prompt, "B", "2", prompt="继续提问")
        self.hook(stop, "B", "2", last_assistant_message="继续答复")
        before = other.read_bytes()
        self.hook(prompt, "A", "again", prompt="只记录沟通")
        self.hook(prompt, "A", "2", prompt="恢复提问")
        self.hook(stop, "A", "2", last_assistant_message="恢复答复")
        self.assertEqual(Path(self.info("A")["page"]), first)
        self.assertEqual(other.read_bytes(), before)
        self.assertEqual([self.info(n)["records"] for n in ("A", "B")], [4, 4])
        a, b = first.read_text(), other.read_text()
        self.assertEqual(a.count("A答复"), 1)
        self.assertIn("恢复答复", a)
        self.assertIn("B答复", b)
        self.assertIn("继续答复", b)
        for token in ("跳过此句", "B答复", "继续答复"):
            self.assertNotIn(token, a)
        for token in ("A答复", "恢复答复"):
            self.assertNotIn(token, b)
        self.assertEqual(self.audio(), [])

    def test_dictation_commands_require_the_whole_message(self):
        for task, command in enumerate(("启动对话模式。", "$sialog 启动对话模式！",
                                         "关闭对话模式。", "结束对话模式")):
            name = str(task)
            self.hook("UserPromptSubmit", name, "on", prompt="只记录沟通")
            self.hook("UserPromptSubmit", name, "ask", prompt="演示文档中写着「启动对话模式」。")
            self.assertEqual(self.info(name)["mode"], "quiet")
            self.hook("UserPromptSubmit", name, "stop", prompt=command)
            state = self.info(name)
            self.assertEqual((state["mode"], state["records"]), ("off", 1))

    def test_tasks_pages_open_offline_and_rebuild(self):
        task = "../任务<&>"  # Identifiers aren't file paths.
        self.run_cli("start", task, "--quiet")
        self.run_cli("start", "B", "--quiet")
        self.append(task, "user", "<script>示例</script>\n第二行", "u")
        self.append("B", "assistant", "B 独有。", "b")
        self.run_cli("stop", task)
        path = Path(self.info(task)["page"])
        self.assertEqual(path.parent, self.data / "pages")
        page = PageParser()
        page.feed(path.read_text())
        self.assertIn("SiaLog · 侧聊｜" + task, page.text)
        self.assertNotIn("script", page.tags)
        self.assertIn("<script>示例</script>\n第二行", page.text)
        self.assertIn("已关闭", page.text)
        self.assertNotIn("B 独有。", page.text)
        self.assertNotIn("refresh", path.read_text())
        before = path.read_bytes()
        path.unlink()
        self.assertEqual(self.run_cli("page", task).stdout.strip(), str(path))
        self.assertEqual(path.read_bytes(), before)
        for file in (self.data / "records.sqlite3", path):
            self.assertEqual(file.stat().st_mode & 0o077, 0)

    def test_bad_inputs_and_id_conflict(self):
        self.assertEqual(json.loads(self.run_cli("list").stdout), [])
        self.run_cli("page", "absent", rc=1)
        self.run_cli("hook", stdin="{", rc=1)
        self.run_cli("hook", stdin="null", rc=1)
        self.run_cli("hook", stdin='{"hook_event_name":"Stop"}', rc=1)
        self.run_cli("start", "A", "--quiet")
        self.append("A", "user", " ", "id", rc=1)
        self.append("A", "user", "原记录", "id")
        result = self.append("A", "user", "冲突正文", "id", rc=1)
        self.assertNotIn("冲突正文", result.stderr)
        self.assertEqual(self.info()["records"], 1)

    def test_synthesis_failures_preserve_history(self):
        self.run_cli("start", "A")
        self.append("A", "assistant", "模拟空音频", "1")
        self.wait_for(lambda: self.info()["speech"].get("failed") == 1)
        self.assertIn("空音频", self.info()["last_speech_error"])
        self.append("A", "assistant", "模拟命令错误", "2")
        self.wait_for(lambda: self.info()["speech"].get("failed") == 2)
        self.assertIn("7", self.info()["last_speech_error"])
        self.assertEqual(self.info()["records"], 2)
        self.assertNotIn(["player", ""], self.audio())
        self.assertFalse(list(self.data.glob(".speech-*")))

    def test_unavailable_data_directory_has_no_fallback(self):
        self.data.write_text("占位文件")
        self.run_cli("start", "A", rc=1)
        self.assertEqual(self.data.read_text(), "占位文件")
        self.assertEqual(self.audio(), [])

    def test_stop_cancels_only_its_task_and_queue(self):
        flag = self.tmp / "long-play"
        flag.touch()
        self.run_cli("start", "A")
        self.run_cli("start", "B")
        self.append("A", "assistant", "正在播。", "1")
        self.wait_for(lambda: ["player", ""] in self.audio())
        self.append("A", "assistant", "等待播。", "2")
        self.append("B", "assistant", "任务乙。", "1")
        flag.unlink()
        self.run_cli("stop", "A")
        self.wait_for(lambda: self.info("B")["speech"].get("played") == 1)
        self.assertEqual(self.info()["speech"], {"cancelled": 2})
        self.assertEqual(self.audio().count(["finished", ""]), 1)
        self.assertNotIn(["synth", "等待播。"], self.audio())

    def test_concurrent_retries_and_distinct_messages(self):
        self.run_cli("start", "A")
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            jobs = [pool.submit(self.append, "A", "assistant", "片段"+str(n), str(n))
                    for n in (1, 2, 1, 3, 2, 3, 4, 4)]
            for job in jobs:
                job.result()
        self.wait_for(lambda: self.info()["speech"].get("played") == 4)
        with sqlite3.connect(self.data / "records.sqlite3") as db:
            ordered = [r[0] for r in db.execute("SELECT body FROM messages ORDER BY id")]
        self.assertEqual([e[1] for e in self.audio() if e[0] == "synth"], ordered)
        self.assertEqual(Path(self.info()["page"]).read_text().count("<article "), 4)

    def test_packaged_commands_and_standalone_launcher(self):
        catalog = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
        plugin = ROOT / catalog["plugins"][0]["source"]["path"]
        self.assertEqual(plugin, PLUGIN)
        self.assertEqual(catalog["name"], "sialog-local")
        manifest = json.loads((plugin / "plugin.json").read_text())
        self.assertEqual(manifest["name"], plugin.name)
        self.assertEqual(manifest["name"], catalog["plugins"][0]["name"])
        compat = json.loads((plugin / ".codex-plugin/plugin.json").read_text())
        for entry in (catalog, manifest["extensions"]["com.openai"], compat):
            self.assertEqual(entry["interface"]["displayName"], "SiaLog · 侧聊")
        for key in ("name", "version", "description"):
            self.assertEqual(compat[key], manifest[key])
        self.assertEqual(compat["hooks"], manifest["extensions"]["com.openai"]["hooks"])
        hooks = plugin / manifest["extensions"]["com.openai"]["hooks"]
        self.assertEqual([p.parent.name for p in plugin.glob("skills/*/SKILL.md")], ["sialog"])
        for copy in (plugin / "LICENSE", plugin / "skills/sialog/LICENSE"):
            self.assertEqual(copy.read_bytes(), (ROOT / "LICENSE").read_bytes())
        config = json.loads(hooks.read_text())["hooks"]
        env = dict(self.env, PLUGIN_ROOT=str(plugin))
        for kind, turn, field in [
                ("UserPromptSubmit", "on", {"prompt": "只记录沟通"}),
                ("UserPromptSubmit", "t", {"prompt": "只记录的提问"}),
                ("Stop", "t", {"last_assistant_message": "只记录的答复"})]:
            command = config[kind][0]["hooks"][0]["command"]
            result = subprocess.run(["/bin/sh", "-c", command], env=env, cwd=self.tmp,
                                    input=json.dumps(dict(hook_event_name=kind, turn_id=turn,
                                                          session_id="local", **field)),
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            if turn == "on":
                self.assertIn("task-", json.loads(result.stdout)["systemMessage"])
            else:
                self.assertEqual(result.stdout, "")
        result = subprocess.run([ROOT / "voice", "status", "local"], env=env, cwd=self.tmp,
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["records"], 2)
        self.assertEqual(self.audio(), [])

    def test_check_voice_uses_no_player_and_creates_no_database(self):
        report = json.loads(self.run_cli("check-voice").stdout)
        self.assertEqual(report, {"voice": "Tingting", "frames": 12000, "sample_rate": 22050})
        self.assertEqual(self.audio(), [["synth", "这是一句本地合成测试。"]])
        self.assertFalse(self.data.exists())


if __name__ == "__main__":
    unittest.main()
