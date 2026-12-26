"""Control one Page reader. The Page key scopes requests and never selects a window."""
import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path

folder = Path(sys.argv[1])
listener = Path(__file__).with_name("listener.js")
args = sys.argv[2:] or ["status"]
command, page, title, empty = (args + ["", "", ""])[:4]
if command not in ("dialogue", "end", "status") or len(args) > {"dialogue": 4, "end": 2, "status": 2}[command]:
    sys.exit("用法为 dialogue PAGE_ID TITLE [empty]、end PAGE_ID 或 status [PAGE_ID]")
owner = hashlib.sha256(page.encode()).hexdigest() if page else None
state_file = folder / "status.json"
lock, data = "lock-free", {}
status, role, length, played = "unavailable", "unknown", 0, None
try:
    with (folder / "instance.lock").open("rb") as descriptor:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
            lock = "lock-free"
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        except BlockingIOError:
            lock = "lock-held"
except FileNotFoundError:
    pass
except OSError:
    lock = "unavailable"

if command in ("dialogue", "end"):
    if not re.fullmatch(r"page_[A-Za-z0-9_-]+", page):
        sys.exit("需要当前对话已核实的 Page ID")
    if command == "dialogue" and (empty not in ("", "empty") or not re.fullmatch(
            r"(沟通记录|SiaLog · 侧聊)(?:[｜|].+)?", title)):
        sys.exit("请核对右侧页的完整标题和空页状态")
    if lock == "lock-free":
        if command == "end":
            print('{"status":"already-inactive"}')
            sys.exit()
        os.execv("/usr/bin/osascript", ["osascript", "-l", "JavaScript", str(listener),
                                        "dialogue", owner, title, empty])
    if lock != "lock-held":
        sys.exit("无法核实监听器状态")

try:
    data = json.loads(state_file.read_text())
    if not isinstance(data, dict):
        raise ValueError("state")
    if command in ("dialogue", "end"):
        if "owner" not in data or "receipt" not in data:
            sys.exit("已有旧监听器运行，无法接收口令")
        idle = data.get("status") == "awaiting-page" or data.get("status", "").startswith("rebind-")
        if data["owner"] != owner and (command == "end" or not idle):
            sys.exit("当前监听器不属于本页，未更改")
        request = dict(id=uuid.uuid4().hex, op=command, owner=owner, title=title, empty=empty == "empty")
        with tempfile.NamedTemporaryFile(dir=folder, mode="w") as tmp:
            json.dump(request, tmp)
            tmp.flush()
            try:
                os.link(tmp.name, folder / "request.json")
            except FileExistsError:
                sys.exit("已有口令待处理，未重复发送")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            time.sleep(0.1)
            data = json.loads(state_file.read_text())
            if data.get("receipt") == request["id"]:
                break
        else:
            sys.exit("尚未确认口令执行结果，请核对监听状态")
    if re.fullmatch(r"[a-z-]{1,80}", data.get("status", "")):
        status = data["status"]
    if re.fullmatch(r"AX[A-Za-z]{1,48}|unknown", data.get("role", "")):
        role = data["role"]
    if isinstance(data.get("length"), int):
        length = data["length"]
    if isinstance(data.get("played"), int):
        played = data["played"]
except (OSError, ValueError, TypeError, AttributeError):
    data = {}
    if command != "status":
        sys.exit("无法确认监听状态")
    if lock != "lock-held":
        lock = "unavailable"
result = dict(status=lock + "/" + status, role=role, length=length)
if owner:
    result["matches"] = lock == "lock-held" and data.get("owner") == owner
if played is not None:
    result["played"] = played
if lock == "unavailable":
    result["hint"] = "当前临时目录看不到监听器状态，请检查脚本编辑器或启动终端。"
elif status in ("access-unavailable", "ax-unavailable"):
    result["hint"] = "当前宿主无法读取辅助功能，请使用已有权限的宿主。"
elif lock == "lock-free":
    result["hint"] = "实例锁已释放，所示为上次状态。"
elif status == "awaiting-page" or status.startswith("rebind-"):
    result["hint"] = "已暂停。回到目标页，发送「启动对话模式」。也可在正文上按住 Shift 约 1.5 秒。"
    if status.endswith(("empty-audio","synthesis-failed","playback-failed","speech-timeout")):
        result["hint"] = "语音失败，请检查本机 Tingting 和音频输出。" + result["hint"]
    elif status.endswith(("no-page-editor","ambiguous-page","no-dialogue-region")):
        result["hint"] = "检查右侧页标题和说话人标记，确保只有一个目标。" + result["hint"]
print(json.dumps(result, ensure_ascii=False))
