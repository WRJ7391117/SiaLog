import fcntl
import os
import sqlite3
import subprocess
import tempfile
import time
import wave
from pathlib import Path

# Use only these OS binaries. Dialogue never appears in their command-line arguments.
SAY = "/usr/bin/say"
PLAYER = "/usr/bin/afplay"


class Cancelled(Exception):
    pass


def active(db, message):
    row = db.execute("SELECT speech FROM messages WHERE id=?", (message,)).fetchone()
    return row and row["speech"] == "playing"


def run_stage(args, *, stdin, timeout, is_active):
    if not is_active():
        raise Cancelled()
    deadline = time.monotonic() + timeout
    with subprocess.Popen(args, stdin=stdin, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            while proc.poll() is None:
                if not is_active():
                    raise Cancelled()
                if time.monotonic() >= deadline:
                    raise ValueError("系统语音超时")
                try:
                    proc.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    pass
            if proc.returncode != 0:
                raise ValueError("系统语音命令退出码 %d" % proc.returncode)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()


def synthesize(folder, body, is_active):
    audio = Path(folder) / "speech.wav"
    with tempfile.TemporaryFile(dir=folder) as source:
        source.write(body.encode("utf-8") + b"\n")
        source.seek(0)
        run_stage([SAY, "-v", "Tingting", "--file-format=WAVE", "--data-format=LEI16@22050",
                   "-o", str(audio), "-f", "-"], stdin=source, timeout=180, is_active=is_active)
    try:
        with wave.open(str(audio), "rb") as wav:
            if wav.getnframes() == 0 or not wav.readframes(1):
                raise ValueError("系统语音返回空音频（0 帧或无采样数据）")
            return audio, wav.getnframes(), wav.getframerate()
    except (wave.Error, EOFError, FileNotFoundError) as exc:
        raise ValueError("系统语音未生成有效 WAV") from exc


def check_voice():
    with tempfile.TemporaryDirectory(prefix="sialog-check-") as folder:
        _, frames, rate = synthesize(folder, "这是一句本地合成测试。", lambda: True)
        return {"voice": "Tingting", "frames": frames, "sample_rate": rate}


def speak(db, root, row):
    def is_active():
        return active(db, row["id"])

    with tempfile.TemporaryDirectory(prefix=".speech-", dir=root) as folder:
        audio, frames, rate = synthesize(folder, row["body"], is_active)
        run_stage([PLAYER, str(audio)], stdin=subprocess.DEVNULL, timeout=frames / rate + 20,
                  is_active=is_active)


def drain(db, root, lock_fd):
    with os.fdopen(lock_fd, "ab") as lock:
        if not os.path.samestat(os.fstat(lock.fileno()), (root / "speech.lock").stat()):
            raise ValueError("无效的播报锁")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with db:
            db.execute("""UPDATE messages SET speech='failed',fault='上次播报中断'
                          WHERE speech='playing'""")
        while True:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("""SELECT id,body FROM messages WHERE speech='pending'
                                    ORDER BY id LIMIT 1""").fetchone()
                if row is None:
                    # Release while the DB still excludes writers. The next enqueue
                    # must either reach this consumer or start its successor.
                    fcntl.flock(lock, fcntl.LOCK_UN)
                    return
                db.execute("UPDATE messages SET speech='playing' WHERE id=?", (row["id"],))
            fault = None
            try:
                speak(db, root, row)
                outcome = "played"
            except Cancelled:
                outcome = "cancelled"
            except (OSError, ValueError, sqlite3.Error) as exc:
                outcome = "failed"
                fault = str(exc)
            with db:
                db.execute("""UPDATE messages SET speech=?,fault=?
                              WHERE id=? AND speech='playing'""", (outcome, fault, row["id"]))
