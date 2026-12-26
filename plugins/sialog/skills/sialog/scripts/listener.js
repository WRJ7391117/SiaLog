// JXA for Script Editor. State on disk contains only role, status and length.
'use strict';
var SETTLE_MS = 3000;
var MAX_LENGTH = 1000000;
var VOICE = 'com.apple.voice.compact.zh-CN.Tingting';
var containers = ['AXGroup', 'AXDocument', 'AXWebArea', 'AXScrollArea', 'AXLayoutArea', 'AXList', 'AXRow', 'AXCell', 'AXParagraph', 'AXHeading'];
var textRoles = ['AXTextArea', 'AXTextEntryArea', 'AXTextField', 'AXStaticText', 'AXText'];
var boundaries = ['AXTextArea', 'AXTextEntryArea', 'AXTextField', 'AXWebArea', 'AXScrollArea', 'AXDocument'];
function fail(status) { var error = new Error(status); error.status = status; throw error; }
function cleanText(value) { return value.replace(/\r\n?|[\u2028\u2029]/g, '\n'); }
function hasDialogue(value) {
    return /(?:^|\n)[ \t]*你[：:]/.test(value) && /(?:^|\n)[ \t]*我[：:]/.test(value);
}
function safeRole(role) { return /^AX[A-Za-z]{1,48}$/.test(role) ? role : 'unknown'; }

// Only a complete, text-only region is eligible. Never flatten a whole window.
function readRegion(node, ax) {
    var visited = 0, chars = 0;
    function visit(item, depth) {
        if (++visited > 1800 || depth > 36) fail('region-limit');
        var role = ax.role(item);
        if (depth > 0 && boundaries.indexOf(role) >= 0) fail('mixed-controls');
        if (role === 'AXScrollBar') return null;
        if (textRoles.indexOf(role) >= 0) {
            var text = ax.value(item);
            if (typeof text !== 'string') fail('missing-text');
            chars += text.length;
            if (chars > MAX_LENGTH) fail('region-limit');
            return cleanText(text);
        }
        if (containers.indexOf(role) < 0) fail('mixed-controls');
        var children = ax.children(item);
        if (children === null) fail('missing-children');
        var parts = [];
        for (var i = 0; i < children.length; i++) {
            var part = visit(children[i], depth + 1);
            if (part !== null) parts.push(part);
        }
        chars += Math.max(0, parts.length - 1);
        if (chars > MAX_LENGTH) fail('region-limit');
        return parts.join(role === 'AXParagraph' || role === 'AXHeading' ? '' : '\n');
    }
    return visit(node, 0);
}

function locate(leaf, ax) {
    var selected = null, el = leaf, last = {status:'no-dialogue-region', role:'unknown', length:0};
    for (var depth = 0; el && depth < 40; depth++, el = ax.parent(el)) {
        var role = ax.role(el);
        if (role === 'AXWindow' || role === 'AXApplication' || role === 'AXSplitGroup') break;
        if (containers.indexOf(role) < 0 && textRoles.indexOf(role) < 0) {
            last = {status:'unsupported-role', role:safeRole(role), length:0};
            break;
        }
        try {
            var value = readRegion(el, ax);
            last = {status:'no-dialogue-region', role:safeRole(role), length:value.length};
            if (hasDialogue(value)) selected = {node:el, role:role, value:value};
        } catch (e) {
            if (!e.status || ['mixed-controls','region-limit','missing-text','missing-children'].indexOf(e.status) < 0) throw e;
            last = {status:e.status, role:safeRole(role), length:0};
            break;
        }
        if (boundaries.indexOf(role) >= 0) break;
    }
    return selected || last;
}

function Listener(initial, time, speaker) {
    this.speaker = speaker;
    this.observed = initial;
    this.committed = null;
    this.changed = time;
    this.queue = [];
    this.status = 'baseline-settling';
    this.closed = false;
}
Listener.prototype.stop = function(status) {
    if (!this.closed) {
        this.closed = true;
        this.queue = [];
        this.observed = null;
        this.committed = null;
        this.status = status;
        this.speaker.stop();
    }
};
Listener.prototype.tick = function(value, now) {
    if (this.closed) return;
    if (typeof value !== 'string') { this.stop('target-lost'); return; }
    if (value !== this.observed) {
        this.observed = value;
        this.changed = now;
    }
    // Pause queued audio immediately on replacement, even within the debounce window.
    if (this.committed !== null && value.indexOf(this.committed) !== 0) {
        this.stop('changed-document-rebind');
        return;
    }
    if (now - this.changed >= SETTLE_MS && this.committed !== value) {
        if (this.committed !== null) {
            var extra = value.slice(this.committed.length);
            if (!this.committed.endsWith('\n')) {
                var firstBreak = extra.indexOf('\n');
                extra = firstBreak < 0 ? '' : extra.slice(firstBreak + 1);
            }
            var lines = extra.split('\n');
            for (var i = 0; i < lines.length; i++) {
                var m = lines[i].match(/^[ \t]*我[：:][ \t]*(.*)$/);
                if (m && m[1].trim()) this.queue.push(m[1].trim());
            }
        }
        this.committed = value;
        this.status = 'listening';
    }
    if (this.queue.length && !this.speaker.busy()) {
        if (!this.speaker.start(this.queue[0])) { this.stop('speech-rejected'); return; }
        this.queue.shift();
        this.status = 'speech-accepted';
    }
};

function imports() {
    ObjC.import('ApplicationServices');
    ObjC.import('AppKit');
    ObjC.bindFunction('flock', ['int', ['int','int']]);
}
function scalar(obj) { return obj && !obj.isNil() ? ObjC.unwrap(obj) : null; }
function attr(el, name) {
    var result = Ref();
    var err = $.AXUIElementCopyAttributeValue(el, $(name), result);
    if (err === -25205 || err === -25212) return null; // unsupported / no value
    if (err === -25204) fail('ax-busy'); // kAXErrorCannotComplete
    if (err === -25202) fail('ax-invalid-element');
    if (err === -25211) fail('ax-unavailable');
    if (err !== 0) fail('ax-read-failed');
    return ObjC.castRefToObject(result[0]);
}
var macAX = {
    role: function(el) { return scalar(attr(el, 'AXRole')); },
    parent: function(el) { return attr(el, 'AXParent'); },
    value: function(el) {
        var obj = attr(el, 'AXValue');
        if (!obj && this.role(el) === 'AXStaticText') obj = attr(el, 'AXTitle');
        if (!obj || !obj.isKindOfClass($.NSString)) return null;
        return ObjC.unwrap(obj);
    },
    children: function(el) {
        var array = attr(el, 'AXChildren');
        if (!array || array.count > 1800) return null;
        var result = [];
        for (var i = 0; i < array.count; i++) result.push(array.objectAtIndex(i));
        return result;
    }
};
function pointerHit(app) {
    var screens = $.NSScreen.screens;
    if (!screens.count) fail('display-unavailable');
    var p = $.NSEvent.mouseLocation;
    var top = screens.objectAtIndex(0).frame.size.height;
    var ref = Ref();
    if ($.AXUIElementCopyElementAtPosition(app, p.x, top - p.y, ref) !== 0) return null;
    return ObjC.castRefToObject(ref[0]);
}
function same(el, other) { return !!(el && other && $.CFEqual(el, other)); }
function documentKey(win) {
    var doc = attr(win, 'AXDocument');
    return doc ? ObjC.unwrap(doc.description) : null;
}
function belongsToWindow(node, win) {
    for (var n = node, i = 0; n && i < 55; i++, n = macAX.parent(n)) {
        if (same(n, win)) return true;
    }
    return false;
}
function nativeSpeaker() {
    var synth = $.NSSpeechSynthesizer.alloc.initWithVoice(VOICE);
    if (!synth || synth.isNil()) fail('voice-unavailable');
    return {
        busy:function() { return !!synth.isSpeaking; },
        start:function(line) { return !!synth.startSpeakingString(line); },
        stop:function() { synth.stopSpeaking; }
    };
}
function localState() {
    var fm = $.NSFileManager.defaultManager;
    var dir = ObjC.unwrap($.NSTemporaryDirectory().stringByStandardizingPath) + '/skydive-page-voice-recovery-v1';
    if (!fm.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(dir, true, $.NSDictionary.dictionary, null)) fail('state-unavailable');
    var path = dir + '/instance.lock';
    // Non-truncating creation. Flock is released by close or process exit.
    var url = $.NSURL.fileURLWithPath(path);
    if (!fm.fileExistsAtPath(path)) $('').writeToURLAtomicallyEncodingError(url, false, $.NSUTF8StringEncoding, null);
    var fd = $.NSFileHandle.fileHandleForUpdatingAtPath(path);
    if (!fd || fd.isNil()) fail('state-unavailable');
    if ($.flock(fd.fileDescriptor, 6) !== 0) { fd.closeFile; fail('copy-already-running'); }
    var stopFile = dir + '/stop', stateFile = dir + '/status.json';
    if (fm.fileExistsAtPath(stopFile) && !fm.removeItemAtPathError(stopFile, null)) {
        fd.closeFile;
        fail('state-unavailable');
    }
    var last = '';
    return {
        stopped:function() { return !!fm.fileExistsAtPath(stopFile); },
        write:function(status, role, length) {
            var line = JSON.stringify({status:status, role:safeRole(role), length:length});
            if (line !== last) {
                if (!$(line).writeToFileAtomicallyEncodingError(stateFile, true, $.NSUTF8StringEncoding, null)) fail('state-unavailable');
                last = line;
            }
        },
        close:function() { fd.closeFile; }
    };
}
function uptime() { return $.NSProcessInfo.processInfo.systemUptime * 1000; }
function shiftInChat() {
    var front = $.NSWorkspace.sharedWorkspace.frontmostApplication;
    var flags = Number($.NSEvent.modifierFlags);
    // Only Shift among Shift, Control, Option and Command.
    return front && !front.isNil() && scalar(front.bundleIdentifier) === 'com.openai.codex'
        && (flags & (15 << 17)) === (1 << 17);
}
function selectPage() {
    var front = $.NSWorkspace.sharedWorkspace.frontmostApplication;
    if (!front || front.isNil() || scalar(front.bundleIdentifier) !== 'com.openai.codex') fail('not-front');
    var app = $.AXUIElementCreateApplication(front.processIdentifier);
    $.AXUIElementSetMessagingTimeout(app, 1);
    var leaf = pointerHit(app);
    if (!leaf) fail('no-hit');
    var match = locate(leaf, macAX);
    if (!match.node) return match;
    var win = attr(app, 'AXFocusedWindow');
    if (!win || !belongsToWindow(match.node, win)) fail('window-mismatch');
    var key = documentKey(win), target = match.node;
    match.read = function() {
        if (!same(attr(app, 'AXFocusedWindow'), win)) fail('window-changed');
        if (documentKey(win) !== key) fail('document-changed');
        if (!belongsToWindow(target, win) || scalar(attr(target, 'AXHidden')) === true) fail('target-detached');
        if (macAX.role(target) !== match.role) fail('target-changed');
        return readRegion(target, macAX);
    };
    return match;
}
// A running session can lose its node or bind a replacement without relaunching.
function Session(choose, voice) {
    this.choose = choose;
    this.voice = voice;
    this.reader = null;
    this.listener = null;
    this.shiftAt = null;
    this.usedShift = false;
    this.retrySince = null;
    this.status = 'awaiting-page';
    this.role = 'unknown';
    this.length = 0;
}
Session.prototype.clear = function(status, retainReader) {
    if (this.listener) this.listener.stop(status);
    this.listener = null;
    if (!retainReader) { this.reader = null; this.retrySince = null; }
    this.status = status;
};
Session.prototype.baseline = function(value, now) {
    this.listener = new Listener(value, now, this.voice());
    this.length = value.length;
    this.retrySince = null;
    this.status = this.listener.status;
};
Session.prototype.step = function(now, shift) {
    if (!shift) { this.shiftAt = null; this.usedShift = false; }
    else if (this.shiftAt === null) this.shiftAt = now;
    var select = shift && !this.usedShift && now - this.shiftAt >= 500;
    try {
        if (select) {
            this.usedShift = true;
            this.clear('selecting', false);
            this.length = 0;
            this.role = 'unknown';
            var match = this.choose();
            this.role = match.role;
            if (!match.read) { this.length = match.length; this.status = 'rebind-' + match.status; return; }
            this.reader = match.read;
            this.baseline(match.value, now);
            return;
        }
        if (!this.reader) return;
        // Retry only the pinned object. Successful reads after a gap become history.
        if (this.retrySince !== null && now - this.retrySince > 5000) {
            this.clear('rebind-ax-timeout', false);
            return;
        }
        var current = this.reader();
        if (!this.listener) { this.baseline(current, now); return; }
        this.length = current.length;
        this.listener.tick(current, now);
        this.status = this.listener.status;
        if (this.listener.closed) this.clear('rebind-' + this.status, false);
    } catch (error) {
        if (!error.status || error.status === 'voice-unavailable' || error.status === 'ax-unavailable') throw error;
        if (error.status === 'ax-busy' && this.reader && !select) {
            if (this.retrySince === null) this.retrySince = now;
            this.clear('retrying-same-target', true);
        } else {
            this.clear('rebind-' + error.status, false);
        }
    }
};
function live(state) {
    var session = new Session(selectPage, nativeSpeaker);
    function publish() { state.write(session.status, session.role, session.length); }
    try {
        if (!$.AXIsProcessTrusted()) fail('access-unavailable');
        publish();
        while (!state.stopped()) {
            session.step(uptime(), shiftInChat());
            publish();
            $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.25));
        }
        session.clear('stopped', false);
    } catch (e) { session.clear(e.status || 'runtime-error', false); }
    finally { publish(); }
    return JSON.stringify({status:session.status, role:safeRole(session.role), length:session.length});
}
function run() {
    var state;
    try { imports(); state = localState(); return live(state); }
    catch (e) { return JSON.stringify({status:e.status || 'runtime-error', role:'unknown', length:0}); }
    finally { if (state) state.close(); }
}
if (typeof module !== 'undefined') module.exports = {Listener:Listener, Session:Session, locate:locate, readRegion:readRegion};
