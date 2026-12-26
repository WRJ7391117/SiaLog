import html
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS tasks(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL CHECK(mode IN ('off','quiet','voice')),
    epoch INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS controls(
    task INTEGER NOT NULL, turn TEXT NOT NULL, PRIMARY KEY(task,turn)
);
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY,
    task INTEGER NOT NULL REFERENCES tasks(id),
    source TEXT NOT NULL, event TEXT NOT NULL, role TEXT NOT NULL,
    epoch INTEGER NOT NULL, body TEXT NOT NULL, stamp TEXT NOT NULL,
    speech TEXT NOT NULL, fault TEXT,
    UNIQUE(task,source,event,role)
);
CREATE INDEX IF NOT EXISTS task_history ON messages(task,id);
CREATE INDEX IF NOT EXISTS play_queue ON messages(speech,id);
PRAGMA user_version=1;
COMMIT;
"""


def connect(root, create=False):
    path = root / "records.sqlite3"
    if not create and not path.exists():
        return None
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or path.is_symlink():
        raise ValueError("数据目录或数据库是符号链接，请选用独立本地目录")
    db = sqlite3.connect(str(path), timeout=15)
    db.row_factory = sqlite3.Row
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        db.executescript(SCHEMA)
    elif version != 1:
        db.close()
        raise ValueError("无法识别记录库版本")
    return db


def task_row(db, name):
    return db.execute("SELECT * FROM tasks WHERE name=?", (name,)).fetchone()


def set_mode(db, name, mode, control_turn=None):
    task = task_row(db, name)
    if task is None:
        if mode == "off":
            return
        db.execute("INSERT INTO tasks(name,mode) VALUES(?, 'off')", (name,))
        task = task_row(db, name)
    if control_turn is not None:
        cursor = db.execute("INSERT OR IGNORE INTO controls VALUES(?,?)",
                            (task["id"], control_turn))
        if not cursor.rowcount:
            return
    if mode == task["mode"]:
        return
    db.execute("UPDATE tasks SET mode=?,epoch=epoch+? WHERE id=?",
               (mode, int(mode == "off"), task["id"]))
    if mode != "voice":
        db.execute("""UPDATE messages SET speech='cancelled'
                      WHERE task=? AND speech IN ('pending','playing')""", (task["id"],))


def add_message(db, task, source, event, role, body):
    previous = db.execute("""SELECT id,body,speech FROM messages
                             WHERE task=? AND source=? AND event=? AND role=?""",
                          (task["id"], source, event, role)).fetchone()
    if previous:
        if previous["body"] != body:
            raise ValueError("事件编号已用于另一条内容，原记录已保留")
        return previous["speech"] == "pending"
    speech = "pending" if role == "assistant" and task["mode"] == "voice" else "silent"
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    db.execute("""INSERT INTO messages(task,source,event,role,epoch,body,stamp,speech)
                  VALUES(?,?,?,?,?,?,?,?)""",
               (task["id"], source, event, role, task["epoch"], body, stamp, speech))
    return speech == "pending"


MODES = {"off": "已关闭", "quiet": "仅记录", "voice": "记录与播报"}
STYLE = """
:root { color-scheme: light dark; font: 17px/1.65 system-ui, sans-serif }
body { margin: 0 auto; max-width: 48rem; padding: 3rem 1.3rem 5rem }
header { border-bottom: 2px solid #608579; margin-bottom: 2rem }
h1 { font-size: 1.7rem; line-height: 1.3; overflow-wrap: anywhere }
article { margin: 1.4rem 0; padding-left: 1rem; border-left: 3px solid #a2b5b0 }
article.assistant { border-color: #368871 }
time { font-size: .82rem; font-weight: normal; margin-left: .6rem }
p.content { white-space: pre-wrap; overflow-wrap: anywhere; margin: .3rem 0 }
"""


def page_path(root, task):
    return root / "pages" / ("task-%d.html" % task["id"])


def render(db, root, name):
    # Re-read after committing the record. Serialize projections including the rename
    # so an older writer cannot replace a newer page. The DB can always rebuild it.
    with db:
        db.execute("BEGIN IMMEDIATE")
        task = task_row(db, name)
        path = page_path(root, task)
        if path.parent.is_symlink():
            raise ValueError("页面目录是符号链接，请检查本地数据目录")
        path.parent.mkdir(mode=0o700, exist_ok=True)
        title = "SiaLog · 侧聊｜" + html.escape(name)
        mode = task["mode"]
        refresh = '<meta http-equiv="refresh" content="5">' if mode != "off" else ""
        rows = db.execute("""SELECT role,body,stamp FROM messages
                             WHERE task=? ORDER BY id""", (task["id"],))
        tmp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                             delete=False) as out:
                tmp = Path(out.name)
                out.write('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                          '<meta name="viewport" content="width=device-width, initial-scale=1">'
                          '<meta http-equiv="Content-Security-Policy" '
                          'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">')
                out.write(f'{refresh}<title>{title}</title><style>{STYLE}</style><main>'
                          f'<header><h1>{title}</h1><p>{MODES[mode]}</p></header>')
                count = 0
                for row in rows:
                    role = row["role"]
                    label = "我：" if role == "assistant" else "你："
                    out.write(f'<article class="{role}"><b>{label}</b><time>{row["stamp"]}</time>'
                              f'<p class="content">{html.escape(row["body"])}</p></article>')
                    count += 1
                if not count:
                    out.write("<p>本任务还没有记录。</p>")
                out.write("</main></html>\n")
            os.replace(tmp, path)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
    return path


def status(db, root, name):
    result = {"task": name, "mode": "off", "records": 0, "page": None, "speech": {}}
    task = task_row(db, name) if db is not None else None
    if task:
        counts = db.execute("""SELECT speech,count(*) AS n FROM messages
                               WHERE task=? GROUP BY speech""", (task["id"],))
        stats = {row["speech"]: row["n"] for row in counts}
        result.update(mode=task["mode"], records=sum(stats.values()),
                      page=str(page_path(root, task)), speech=stats)
        last = db.execute("""SELECT fault FROM messages WHERE task=? AND fault IS NOT NULL
                             ORDER BY id DESC LIMIT 1""", (task["id"],)).fetchone()
        if last:
            result["last_speech_error"] = last["fault"]
    return result
