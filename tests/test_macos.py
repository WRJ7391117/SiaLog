"""Run private temp-directory JXA checks with synthetic text and no live AX calls."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parents[1] / "plugins/sialog/skills/sialog/scripts"
SOURCE = (HERE / "listener.js").read_text()
FIXTURE = r"""
function run(args) {
    imports();
    if (ObjC.unwrap(testDirectory.stringByStandardizingPath) !== args[0])
        return 'temp-isolation-failed';
    var state, type = args[1];
    try {
        state = localState();
        if (type === 'hold') {
            state.write('fixture-ready', 'AXGroup', 0);
            var until = uptime() + 6000;
            while (!state.stopped() && uptime() < until)
                $.NSThread.sleepForTimeInterval(0.04);
            if (!state.stopped()) return 'stop-timeout';
            state.write('stopped', 'AXGroup', 0);
            return 'stopped';
        }
        if (type === 'restart') return state.stopped() ? 'stale-stop' : 'restart-ok';
        if (type === 'voice') {
            var calls = 0, speaker = nativeSpeaker(function(){calls++;});
            var history = '你：甲\n我：乙';
            var watcher = new Listener(history, 0, speaker);
            watcher.tick(history, 3100);
            if (speaker.status) return 'history-emitted';
            var next = history + '\n我：本机播报测试';
            try {
                watcher.tick(next, 3500); watcher.tick(next, 6600);
                if (speaker.status !== 'synthesizing') return 'speech-rejected';
                var deadline = uptime() + 7000;
                while (!calls && uptime() < deadline) {
                    $.NSThread.sleepForTimeInterval(0.05);
                    watcher.tick(next, 7200);
                }
                return calls === 1 && watcher.status === 'played' ? 'audio-data-present' : 'player-error';
            } finally { watcher.stop('stopped'); }
        }
        return 'unexpected-lock-acquisition';
    } catch(e) { return e.status || 'fixture-error'; }
    finally { if (state) state.close(); }
}
"""

# Keep the real controller, lock, command exchange and session. This fixture
# selects an in-memory editor and never contacts an app or a loudspeaker.
CONTROL_FIXTURE = r"""
function run(args) {
    imports();
    var state = localState();
    try {
        var session = new Session(function(request) {
            var value = request.empty ? '' : '你：旧\n我：旧';
            return {role:'AXTextArea',value:value,read:function(){return value;}};
        }, function(){return {busy:function(){return false;},stop:function(){}};});
        var receipt = null, until = uptime() + 15000;
        session.command({op:args[0],owner:args[1],title:args[2],empty:args[3]==='empty'},0);
        while (!state.stopped() && uptime() < until) {
            var request = state.request();
            if (request) {
                session.command(request,0);
                receipt = request.id;
            }
            session.step(3100,false);
            state.write(session.status,session.role,session.length,0,session.owner,receipt);
            $.NSThread.sleepForTimeInterval(0.04);
        }
    } finally {state.close();}
}
"""


def check(result, name):
    if not result:
        raise SystemExit("FAIL " + name)
    print("PASS", name, flush=True)


def test_control(root, runtime, fixture):
    (root / "listener.js").write_text(fixture + CONTROL_FIXTURE)
    script = root / "control.py"
    script.write_bytes((HERE / "control.py").read_bytes())
    args = ["/usr/bin/python3", "-B", str(script), str(runtime)]
    def invoke(*parts):
        return subprocess.run(args + list(parts), text=True, capture_output=True, timeout=8)

    with subprocess.Popen(args + ["dialogue", "page_A", "沟通记录", "empty"]) as proc:
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                result = json.loads(invoke("status", "page_A").stdout)
                if result["matches"]:
                    break
                time.sleep(0.05)
            check(result["status"] == "lock-held/listening" and result["length"] == 0,
                  "cold-start-confirmed-empty-page")
            again = invoke("dialogue", "page_A", "沟通记录")
            check(again.returncode == 0 and json.loads(again.stdout)["length"] == 0,
                  "same-page-reuses-reader")
            check(invoke("end", "page_B").returncode != 0 and
                  invoke("dialogue", "page_B", "沟通记录").returncode != 0,
                  "other-page-cannot-stop-or-take-over")
            ended = json.loads(invoke("end", "page_A").stdout)
            check(ended["status"] == "lock-held/awaiting-page" and not ended["matches"],
                  "end-keeps-reader-idle")
            bound = json.loads(invoke("dialogue", "page_B", "SiaLog · 侧聊｜测试").stdout)
            check(bound["matches"] and bound["length"] > 0 and proc.poll() is None,
                  "new-page-binds-without-shift")
            data = (runtime / "status.json").read_text()
            check(not (runtime / "request.json").exists() and
                  all(s not in data for s in ("page_A", "page_B", "我：旧", "侧聊")),
                  "no-raw-page-id-title-or-text-in-status")
        finally:
            (runtime / "stop").touch()
            proc.wait(timeout=3)


def main():
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        compiled = root / "SiaLog.scpt"
        subprocess.run(["osacompile", "-l", "JavaScript", "-o", compiled, HERE / "listener.js"], check=True)
        decompiled = subprocess.check_output(["osadecompile", compiled]).decode()
        check(decompiled.rstrip("\r\n") == SOURCE.rstrip("\r\n"), "compiled-copy-matches-source")
        runner = root / "fixture.js"
        # macOS can ignore TMPDIR. Pin both file locations in the isolated fixture.
        fixture = SOURCE.replace("$.NSTemporaryDirectory()", "testDirectory")
        fixture = fixture.replace("'/usr/bin/afplay'", "'/usr/bin/true'")
        runner.write_text(fixture + "\nvar testDirectory = $(" + json.dumps(scratch + "/") + ");\n" + FIXTURE)
        runtime = root / "skydive-page-voice-recovery-v1"
        cmd = ["osascript", "-l", "JavaScript", str(runner), str(root)]

        def invoke(mode):
            result = subprocess.run(cmd + [mode], text=True, capture_output=True, timeout=10)
            return result.stdout.strip()

        with subprocess.Popen(cmd + ["hold"], text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as running:
            status = runtime / "status.json"
            deadline = time.monotonic() + 4
            while not status.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            check(status.exists() and json.loads(status.read_text()) ==
                  {"status":"fixture-ready", "role":"AXGroup", "length":0}, "isolated-start")
            check(invoke("another") == "copy-already-running", "second-copy-refused")
            (runtime / "stop").touch()
            check(running.communicate(timeout=3)[0].strip() == "stopped", "cooperative-stop")
        check(invoke("restart") == "restart-ok", "restart-clears-stop-and-releases-lock")
        voice = invoke("voice")
        check(voice in ("audio-data-present", "empty-audio"), "native-synthesis-or-explicit-empty-audio")
        check(not list(root.glob("*.wav")), "temporary-audio-cleaned")
        print(json.dumps({"status":voice, "player":"stub"}))
        test_control(root, runtime, fixture + "\nvar testDirectory = $(" + json.dumps(scratch + "/") + ");\n")


if __name__ == "__main__":
    main()
