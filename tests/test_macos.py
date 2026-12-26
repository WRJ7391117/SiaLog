"""Run private temp-directory JXA checks with synthetic text and no live AX calls."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parents[1] / "plugins/sialog/skills/sialog/scripts"
SOURCE = (HERE / "listener.js").read_text()
FIXTURE = r"""
function run(args) {
    imports();
    if (ObjC.unwrap($.NSTemporaryDirectory().stringByStandardizingPath) !== args[0])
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
            var synth = $.NSSpeechSynthesizer.alloc.initWithVoice(VOICE);
            if (!synth || synth.isNil()) return 'voice-unavailable';
            var url = $.NSURL.fileURLWithPath(args[0] + '/fixture.aiff');
            var calls = 0, accepted = false;
            var speaker = {busy:function(){return !!synth.isSpeaking;},
                start:function(line){calls++; accepted = !!synth.startSpeakingStringToURL(line,url); return accepted;},
                stop:function(){synth.stopSpeaking;}};
            var history = '你：甲\n我：乙';
            var watcher = new Listener(history, 0, speaker);
            watcher.tick(history, 3100);
            if (calls) return 'history-emitted';
            var next = history + '\n我：本机播报测试';
            watcher.tick(next, 3500); watcher.tick(next, 6600); watcher.tick(next, 7200);
            if (!accepted || calls !== 1) return 'speech-rejected';
            var deadline = uptime() + 4500;
            while (uptime() < deadline)
                $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.05));
            watcher.stop('stopped');
            return 'speech-file-accepted';
        }
        return 'unexpected-lock-acquisition';
    } catch(e) { return e.status || 'fixture-error'; }
    finally { if (state) state.close(); }
}
"""


def check(result, name):
    if not result:
        raise SystemExit("FAIL " + name)
    print("PASS", name, flush=True)


def main():
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        compiled = root / "SiaLog.scpt"
        subprocess.run(["osacompile", "-l", "JavaScript", "-o", compiled, HERE / "listener.js"], check=True)
        decompiled = subprocess.check_output(["osadecompile", compiled]).decode()
        check(decompiled.rstrip("\r\n") == SOURCE.rstrip("\r\n"), "compiled-copy-matches-source")
        runner = root / "fixture.js"
        runner.write_text(SOURCE + FIXTURE)
        runtime = root / "skydive-page-voice-recovery-v1"
        cmd = ["osascript", "-l", "JavaScript", str(runner), str(root)]
        env = dict(os.environ, TMPDIR=scratch + "/")

        def invoke(mode):
            result = subprocess.run(cmd + [mode], env=env, text=True, capture_output=True, timeout=10)
            return result.stdout.strip()

        with subprocess.Popen(cmd + ["hold"], env=env, text=True, stdout=subprocess.PIPE,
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
        check(voice == "speech-file-accepted", "one-native-speech-request-to-file")
        audio = root / "fixture.aiff"
        info = subprocess.run(["afinfo", audio], capture_output=True, text=True)
        size = re.search(r"audio bytes:\s*(\d+)", info.stdout)
        audio_bytes = int(size.group(1)) if size else 0
        print(json.dumps({"status":"audio-data-present" if audio_bytes else "no-confirmed-audio-data",
                          "role":"unknown", "length":audio_bytes}))


if __name__ == "__main__":
    main()
