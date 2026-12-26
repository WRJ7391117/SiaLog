# Run with /bin/zsh control.zsh status|stop. Controls only this recovery copy.
emulate -L zsh
base=$(/usr/bin/getconf DARWIN_USER_TEMP_DIR) || exit 1
runtime=${base%/}/skydive-page-voice-recovery-v1
case "${1:-status}" in
    status)
        python3 - "$runtime" <<'PYSTATUS'
import fcntl
import json
import re
import sys
from pathlib import Path

folder = Path(sys.argv[1])
status, role, length = "unavailable", "unknown", 0
try:
    with (folder / "instance.lock").open("rb") as descriptor:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
            lock = "lock-free"
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        except BlockingIOError:
            lock = "lock-held"
    data = json.loads((folder / "status.json").read_text())
    if re.fullmatch(r"[a-z-]{1,80}", data.get("status", "")):
        status = data["status"]
    if re.fullmatch(r"AX[A-Za-z]{1,48}|unknown", data.get("role", "")):
        role = data["role"]
    if isinstance(data.get("length"), int):
        length = data["length"]
except (OSError, ValueError, TypeError, AttributeError):
    lock = "unavailable"
print(json.dumps(dict(status=lock + "/" + status, role=role, length=length)))
PYSTATUS
        ;;
    stop)
        if [[ -d "$runtime" ]]; then
            : > "$runtime/stop" || exit 1
            print '{"status":"stop-requested","role":"unknown","length":0}'
        else
            print '{"status":"no-runtime-in-this-temp-directory","role":"unknown","length":0}'
        fi
        ;;
    *) exit 2 ;;
esac
