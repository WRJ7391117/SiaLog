// JXA for Script Editor or osascript. No dialogue in diagnostics.
'use strict';
var SETTLE_MS = 3000;
var MAX_LENGTH = 1000000;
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

function inside(box, point) {
    return box && point.x >= box.x && point.x < box.x + box.w &&
        point.y >= box.y && point.y < box.y + box.h;
}
// The desktop Page can sit behind an empty window-sized AXGroup. Inspect
// geometry first. Never concatenate the window, toolbars or chat composer.
function locatePage(win, ax, point, expectedTitle, confirmedEmpty) {
    var bounds = ax.frame(win), matches = [], visited = 0;
    if (!bounds || bounds.w <= 0 || bounds.h <= 0) fail('missing-frame');
    var right = bounds.x + bounds.w * 0.85;
    function findTitle(el, depth) {
        if (++visited > 300) fail('region-limit');
        if (!el || depth > 3) return null;
        var role = ax.role(el);
        if (role === 'AXTextField') {
            var name = ax.value(el);
            return (!expectedTitle || name === expectedTitle) &&
                /^(沟通记录|SiaLog · 侧聊)(?:[｜|].+)?$/.test(name) ? el : null;
        }
        if (role !== 'AXGroup') return null;
        var items = ax.children(el) || [];
        for (var i = 0; i < items.length; i++) {
            var title = findTitle(items[i], depth + 1);
            if (title) return title;
        }
        return null;
    }
    function visit(el, depth) {
        if (++visited > 300 || depth > 48) fail('region-limit');
        var box = ax.frame(el);
        if (!box || box.x + box.w < right || box.x >= bounds.x + bounds.w ||
            box.h <= 0 || box.y >= bounds.y + bounds.h || box.y + box.h <= bounds.y ||
            (point && !inside(box, point)) || ax.hidden(el)) return;
        var items = ax.children(el) || [];
        for (var i = 0; i < items.length; i++) {
            var item = items[i], role = ax.role(item);
            if (role === 'AXTextArea' && i && box.x > bounds.x + bounds.w * 0.25) {
                var rect = ax.frame(item);
                if (!rect || rect.w <= 0 || rect.h <= 0 || ax.hidden(item) ||
                    (point && !inside(rect, point))) continue;
                var title = findTitle(items[i - 1], 0);
                if (title) matches.push({node:item, role:role, title:title, scope:el});
            } else if (['AXGroup','AXWebArea','AXScrollArea','AXSplitGroup'].indexOf(role) >= 0) {
                visit(item, depth + 1);
            }
        }
    }
    visit(win, 0);
    if (matches.length !== 1)
        return {status:matches.length ? 'ambiguous-page' : 'no-page-editor', role:'unknown', length:0};
    var match = matches[0];
    match.value = readRegion(match.node, ax);
    if (confirmedEmpty && expectedTitle) {
        if (match.value.trim()) fail('page-not-empty');
        return match;
    }
    if (!/(?:^|\n)[ \t]*[你我][：:]/.test(match.value))
        return {status:'no-dialogue-region',role:match.role,length:match.value.length};
    return match;
}

// Pages can add or remove an empty paragraph after the last visible line.
function withoutTrailingBreaks(value) {
    var end = value.length;
    while (end && value[end-1] === '\n') end--;
    return value.slice(0,end);
}
function Listener(initial, time, speaker) {
    this.speaker = speaker;
    this.observed = withoutTrailingBreaks(initial);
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
    value = withoutTrailingBreaks(value);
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
            if (this.committed) {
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
    // Poll through synthesis AND playback, including the last item in the queue.
    var busy = this.speaker.busy();
    if (this.speaker.status) this.status = this.speaker.status;
    if (this.queue.length && !busy) {
        if (!this.speaker.start(this.queue[0])) { this.stop('speech-rejected'); return; }
        this.queue.shift();
        this.status = this.speaker.status || 'speech-accepted';
    }
};

function imports() {
    ObjC.import('ApplicationServices');
    ObjC.import('AppKit');
    ObjC.import('AVFoundation');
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
    hidden: function(el) { return scalar(attr(el, 'AXHidden')) === true; },
    frame: function(el) {
        var raw = attr(el, 'AXFrame'), kind = Number($.kAXValueTypeCGRect);
        if (!raw || $.AXValueGetType(raw) !== kind) return null;
        // AXValueGetValue writes a CGRect (four CGFloats) into caller-owned storage.
        var data = $.NSMutableData.dataWithLength(32);
        if (!$.AXValueGetValue(raw, kind, data.mutableBytes)) return null;
        var rect = $.NSValue.valueWithBytesObjCType(data.bytes, $.NSValue.valueWithRect($.NSZeroRect).objCType).rectValue;
        return {x:rect.origin.x, y:rect.origin.y, w:rect.size.width, h:rect.size.height};
    },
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
function pointerPosition() {
    var screens = $.NSScreen.screens;
    if (!screens.count) fail('display-unavailable');
    var p = $.NSEvent.mouseLocation;
    var top = screens.objectAtIndex(0).frame.size.height;
    return {x:p.x, y:top-p.y};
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
function nativeSpeaker(onPlayed) {
    // Same local pipeline as the HTML reader, without appending to its database.
    var fm = $.NSFileManager.defaultManager, task = null, deadline;
    var audio = ObjC.unwrap($.NSTemporaryDirectory()) + ObjC.unwrap($.NSUUID.UUID.UUIDString) + '.wav';
    function launch(path, args, input, timeout) {
        var process = $.NSTask.alloc.init;
        process.executableURL = $.NSURL.fileURLWithPath(path);
        process.arguments = args;
        process.standardInput = input || $.NSFileHandle.fileHandleWithNullDevice;
        process.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;
        process.standardError = $.NSFileHandle.fileHandleWithNullDevice;
        if (!process.launchAndReturnError(null)) fail('voice-unavailable');
        task = process;
        deadline = uptime() + timeout;
    }
    function removeAudio() {
        if (fm.fileExistsAtPath(audio) && !fm.removeItemAtPathError(audio,null)) fail('audio-cleanup');
    }
    return {
        status:null,
        start:function(line) {
            var pipe = $.NSPipe.pipe;
            launch('/usr/bin/say',['-v','Tingting','--file-format=WAVE','--data-format=LEI16@22050',
                '-o',audio,'-f','-'],pipe,180000);
            try { pipe.fileHandleForWriting.writeData($(line + '\n').dataUsingEncoding($.NSUTF8StringEncoding)); }
            finally { pipe.fileHandleForWriting.closeFile; }
            this.status = 'synthesizing';
            return true;
        },
        busy:function() {
            if (!task) { this.status = null; return false; }
            if (task.isRunning) {
                if (uptime() > deadline) fail('speech-timeout');
                return true;
            }
            var exit = Number(task.terminationStatus);
            task = null;
            if (this.status === 'synthesizing') {
                if (exit) fail('synthesis-failed');
                var file = $.AVAudioFile.alloc.initForReadingError($.NSURL.fileURLWithPath(audio),null);
                if (!file || file.isNil() || !Number(file.length)) fail('empty-audio');
                var duration = Number(file.length) / file.fileFormat.sampleRate;
                launch('/usr/bin/afplay',[audio],null,(duration + 20) * 1000);
                this.status = 'playing';
                return true;
            }
            removeAudio();
            if (exit) fail('playback-failed');
            this.status = 'played';
            if (onPlayed) onPlayed();
            return false;
        },
        stop:function() {
            if (task && task.isRunning) task.terminate;
            task = null;
            removeAudio();
        }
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
    var stopFile = dir + '/stop', stateFile = dir + '/status.json', requestFile = dir + '/request.json';
    if ([stopFile,requestFile].some(function(file) {
        return fm.fileExistsAtPath(file) && !fm.removeItemAtPathError(file, null);
    })) {
        fd.closeFile;
        fail('state-unavailable');
    }
    var last = '';
    return {
        stopped:function() { return !!fm.fileExistsAtPath(stopFile); },
        request:function() {
            if (!fm.fileExistsAtPath(requestFile)) return null;
            var raw = $.NSString.stringWithContentsOfFileEncodingError(requestFile,$.NSUTF8StringEncoding,null);
            if (!fm.removeItemAtPathError(requestFile,null)) fail('state-unavailable');
            var request;
            try { request = JSON.parse(scalar(raw)); }
            catch (e) { return null; }
            if (!request || !/^[a-f0-9]{64}$/.test(request.owner) || !/^[a-f0-9]{32}$/.test(request.id))
                return null;
            return request;
        },
        write:function(status, role, length, played, owner, receipt) {
            var line = JSON.stringify({status:status, role:safeRole(role), length:length,
                played:played, owner:owner, receipt:receipt});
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
function selectPage(current) {
    var apps = $.NSRunningApplication.runningApplicationsWithBundleIdentifier('com.openai.codex');
    if (Number(apps.count) !== 1) fail('no-app');
    var client = apps.objectAtIndex(0);
    if (!current && !client.active) fail('not-front');
    var app = $.AXUIElementCreateApplication(client.processIdentifier);
    $.AXUIElementSetMessagingTimeout(app, 1);
    var win = attr(app, 'AXFocusedWindow');
    if (!win || scalar(attr(win, 'AXMinimized'))) fail('window-mismatch');
    var point = current ? null : pointerPosition();
    var titleFilter = typeof current === 'string' ? current : current && current.title;
    var match = locatePage(win, macAX, point, titleFilter, current && current.empty === true);
    // Older editors may expose just a text leaf. Only follow a direct,
    // deliberate hit on text on the right, never a mixed group.
    if (point && match.status === 'no-page-editor') {
        var bounds = macAX.frame(win), ref = Ref();
        if (point.x > bounds.x + bounds.w / 2 &&
            $.AXUIElementCopyElementAtPosition(app, point.x, point.y, ref) === 0) {
            var leaf = ObjC.castRefToObject(ref[0]);
            if (textRoles.indexOf(macAX.role(leaf)) >= 0) match = locate(leaf, macAX);
        }
    }
    if (!match.node) return match;
    if (!belongsToWindow(match.node, win)) fail('window-mismatch');
    var key = documentKey(win), target = match.node;
    var title = match.title && macAX.value(match.title);
    match.read = function() {
        if (!same(attr(app, 'AXFocusedWindow'), win) || scalar(attr(win,'AXMinimized'))) fail('window-changed');
        if (documentKey(win) !== key) fail('document-changed');
        if (match.title && (macAX.value(match.title) !== title || !same(macAX.parent(target),match.scope) ||
            !same(attr(match.title,'AXWindow'),win) || !same(attr(target,'AXWindow'),win) || macAX.hidden(match.scope)))
            fail('page-changed');
        if ((!match.title && !belongsToWindow(target, win)) || macAX.hidden(target)) fail('target-detached');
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
    this.owner = null;
}
// A Page key scopes control messages only. AX still pins the visible editor.
Session.prototype.command = function(request, now) {
    if (request.op === 'end') {
        if (!this.owner || this.owner !== request.owner) return;
        this.clear('awaiting-page',false);
        this.owner = null;
        this.role = 'unknown';
        this.length = 0;
    } else if (request.op === 'dialogue' && request.title && !this.reader) {
        this.step(now,false,request);
    }
};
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
Session.prototype.step = function(now, shift, startup) {
    if (!shift) { this.shiftAt = null; this.usedShift = false; }
    else if (this.shiftAt === null) this.shiftAt = now;
    var select = startup || (shift && !this.usedShift && now - this.shiftAt >= 500);
    try {
        if (select) {
            this.usedShift = true;
            this.clear('selecting', false);
            this.owner = (startup && startup.owner) || null;
            this.length = 0;
            this.role = 'unknown';
            var match = this.choose(startup);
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
function live(state, startup) {
    var played = 0, previous = '', receipt = null;
    var session = new Session(selectPage, function() { return nativeSpeaker(function() { played++; }); });
    function publish() {
        state.write(session.status, session.role, session.length, played, session.owner, receipt);
        if (previous !== session.status && /^(rebind-|.*unavailable$|runtime-error)/.test(session.status)) $.NSBeep();
        previous = session.status;
    }
    try {
        if (!$.AXIsProcessTrusted()) fail('access-unavailable');
        if (startup) session.step(uptime(), false, startup);
        publish();
        while (!state.stopped()) {
            var command = state.request();
            if (command) {
                session.command(command, uptime());
                receipt = command.id;
            } else {
                session.step(uptime(), shiftInChat());
            }
            publish();
            $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.25));
        }
        session.clear('stopped', false);
    } catch (e) { session.clear(e.status || 'runtime-error', false); }
    finally { publish(); }
    return JSON.stringify({status:session.status, role:safeRole(session.role), length:session.length});
}
function run(args) {
    var state;
    try {
        imports();
        state = localState();
        if (args && args[0] === 'dialogue') {
            return live(state, {owner:args[1],title:args[2],empty:args[3] === 'empty'});
        }
        return live(state, args && args[0] === 'current' && (args[1] || true));
    }
    catch (e) { return JSON.stringify({status:e.status || 'runtime-error', role:'unknown', length:0}); }
    finally { if (state) state.close(); }
}
if (typeof module !== 'undefined') module.exports = {Listener:Listener, Session:Session, locate:locate, locatePage:locatePage, readRegion:readRegion};
