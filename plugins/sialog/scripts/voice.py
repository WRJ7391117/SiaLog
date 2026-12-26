"""Local task records, static pages and on-demand macOS speech."""
import argparse
import fcntl
import json
import os
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import records
import speech

ENTRY = Path(__file__).resolve()
DEFAULT_ROOT = Path.home() / "Library/Application Support/SiaLog"
COMMANDS = {"开启沟通播报": "voice", "只记录沟通": "quiet", "关闭沟通播报": "off"}
PAGE_COMMANDS = {"开启沟通模式", "关闭沟通模式", "启动对话模式", "关闭对话模式", "结束对话模式"}


def identifier(value):
    if (not isinstance(value, str) or not value.strip() or len(value) > 160
            or not value.isprintable()):
        raise ValueError("任务或事件编号须为 1 至 160 个可打印字符")
    return value


def message_text(body):
    if not isinstance(body, str) or not body.strip():
        raise ValueError("记录正文须为非空文本")
    body.encode("utf-8")  # Reject invalid Unicode before persisting.
    return body


def dispatch(db, root):
    with (root / "speech.lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # The current consumer will see this committed row.
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM messages WHERE speech='pending' LIMIT 1").fetchone():
                fcntl.flock(lock, fcntl.LOCK_UN)
                return
        try:
            fd = lock.fileno()
            subprocess.Popen([sys.executable, "-B", str(ENTRY), "--data", str(root),
                              "_drain", str(fd)], pass_fds=(fd,), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError:
            with db:
                db.execute("""UPDATE messages SET speech='failed',fault='播报进程未启动'
                              WHERE speech='pending'""")
                fcntl.flock(lock, fcntl.LOCK_UN)
            raise ValueError("记录已保存，播报进程未启动")


def execute(root, name, mode=None, *, source="manual", event=None, role=None, body=None):
    name = identifier(name)
    db = records.connect(root, create=mode in ("voice", "quiet"))
    if db is None:
        if mode == "off" or source == "hook":
            return records.status(None, root, name)
        raise ValueError("请先开启当前任务")
    wake = False
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if mode is not None:
                records.set_mode(db, name, mode, event if source == "hook" else None)
            else:
                task = records.task_row(db, name)
                if not task or task["mode"] == "off":
                    if source == "hook":
                        return None
                    raise ValueError("当前任务已关闭，未追加记录")
                if source == "hook" and role == "assistant":
                    prompt = db.execute("""SELECT 1 FROM messages WHERE task=? AND source='hook'
                                           AND event=? AND role='user' AND epoch=?""",
                                        (task["id"], event, task["epoch"])).fetchone()
                    if prompt is None:
                        return None
                wake = records.add_message(db, task, source, event, role, message_text(body))
        # Speech can still run if the derived HTML needs to be rebuilt later.
        try:
            if wake:
                dispatch(db, root)
        finally:
            if records.task_row(db, name):
                records.render(db, root, name)
        return records.status(db, root, name)
    finally:
        db.close()


def hook(root, payload):
    if not isinstance(payload, dict):
        raise ValueError("hook 输入须为 JSON 对象")
    kind = payload.get("hook_event_name")
    if kind not in ("UserPromptSubmit", "Stop") or payload.get("agent_id"):
        return
    name = identifier(payload.get("session_id"))
    event = identifier(payload.get("turn_id"))
    if kind == "UserPromptSubmit":
        body = message_text(payload.get("prompt"))
        command = body.strip()
        for prefix in ("$sialog ", "$sialog:sialog "):
            if command.startswith(prefix):
                command = command[len(prefix):].strip()
                break
        # Page controls must never opt a session into local storage.
        if command.rstrip("。.!！").strip() in PAGE_COMMANDS:
            execute(root, name, "off", source="hook", event=event)
            return
        mode = COMMANDS.get(command)
        state = execute(root, name, mode, source="hook", event=event, role="user", body=body)
        if mode is not None:
            notice = {"voice": "已开启本地沟通记录与播报", "quiet": "本地沟通记录已开启，语音已静音",
                      "off": "本地沟通记录与播报已关闭"}[state["mode"]]
            if state["page"]:
                notice += "。页面位于 " + state["page"]
            print(json.dumps({"systemMessage": notice}, ensure_ascii=False))
    else:
        body = payload.get("last_assistant_message")
        if body is None or isinstance(body, str) and not body.strip():
            return
        execute(root, name, source="hook", event=event, role="assistant", body=body)


def make_parser():
    parser = argparse.ArgumentParser(description="SiaLog · 侧聊｜本地沟通记录与中文播报")
    parser.add_argument("--data", type=Path, default=os.environ.get("SIALOG_DATA_DIR", DEFAULT_ROOT),
                        help="此实例的数据目录，所有入口须一致")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("start", "stop", "status", "page", "append"):
        sub = commands.add_parser(command)
        sub.add_argument("task", help="任务名或宿主 session_id")
        if command == "start":
            sub.add_argument("--quiet", action="store_true", help="只记录")
        if command == "append":
            sub.add_argument("role", choices=["user", "assistant"])
            sub.add_argument("--id", help="此角色消息的稳定编号，重试时复用；正文从标准输入读取")
    commands.add_parser("list", help="列出本地记录的任务")
    commands.add_parser("check-voice", help="用固定测试句检查本地合成，不播放、不保存记录")
    commands.add_parser("hook", help="从标准输入接收 Codex 生命周期事件")
    commands.add_parser("_drain", help=argparse.SUPPRESS).add_argument("lock_fd", type=int)
    return parser


def main():
    os.umask(0o077)
    args = make_parser().parse_args()
    root = args.data.expanduser().absolute()
    cmd = args.command
    if cmd == "hook":
        hook(root, json.load(sys.stdin))
        return
    if cmd == "check-voice":
        result = speech.check_voice()
    elif cmd in ("start", "stop"):
        mode = "off" if cmd == "stop" else "quiet" if args.quiet else "voice"
        result = execute(root, args.task, mode)
    elif cmd == "append":
        event = identifier(args.id) if args.id is not None else str(uuid.uuid4())
        result = execute(root, args.task, event=event, role=args.role, body=sys.stdin.read())
    else:
        db = records.connect(root)
        try:
            if cmd == "_drain":
                if db is not None:
                    speech.drain(db, root, args.lock_fd)
                return
            if cmd == "list":
                result = [] if db is None else [
                    records.status(db, root, row["name"]) for row in
                    db.execute("SELECT name FROM tasks ORDER BY id")]
            else:
                name = identifier(args.task)
                result = records.status(db, root, name)
                if cmd == "page":
                    if result["page"] is None:
                        raise ValueError("此任务尚无页面")
                    print(records.render(db, root, name))
                    return
        finally:
            if db is not None:
                db.close()
    print(json.dumps(result, ensure_ascii=False))


def entrypoint():
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as exc:
        # Never echo hook payloads, stdin or transcript contents, even on parse errors.
        if isinstance(exc, UnicodeError):
            detail = "输入文本编码无效"
        else:
            detail = str(exc)
        print("SiaLog · 侧聊｜" + detail, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(entrypoint())
