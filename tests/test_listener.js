'use strict';
const assert = require('node:assert/strict');
const {Listener, Session, locate, locatePage, readRegion} = require('../plugins/sialog/skills/sialog/scripts/listener.js');
const base = '你：甲\n我：乙';
function check(name, test) {
    try { test(); console.log('PASS', name); }
    catch { console.error('FAIL', name); process.exitCode = 1; }
}
function setup(initial = base) {
    const spoken = [];
    const voice = {
        isBusy:false, reject:false, cancelled:false,
        start(line) { if (this.reject) return false; spoken.push(line); return true; },
        busy() { return this.isBusy; }, stop() { this.cancelled = true; }
    };
    const watcher = new Listener(initial, 0, voice);
    return {spoken, voice, watcher, tick:(value, t) => watcher.tick(value,t)};
}
function node(role, ...children) {
    const n = {role, children:[], parent:null};
    for (const part of children) {
        if (typeof part === 'string') n.value = part;
        else { n.children.push(part); part.parent = n; }
    }
    return n;
}
const ax = {
    role:n=>n.role, parent:n=>n.parent, value:n=>n.value,
    children:n=>n.children, frame:n=>n.box, hidden:n=>!!n.hidden
};
function pageFixture(title='沟通记录',value=base) {
    const field=node('AXTextField',title), body=node('AXTextArea',value);
    const pane=node('AXGroup',node('AXGroup',node('AXPopUpButton'),node('AXGroup',field)),
        body,node('AXGroup'));
    const left=node('AXGroup',node('AXTextArea',base)), overlay=node('AXGroup');
    const win=node('AXWindow',node('AXWebArea',node('AXGroup',left,pane,overlay,node('AXButton'))));
    const fill=(n,b)=>{n.box=b; n.children.forEach(c=>fill(c,b));};
    fill(win,{x:100,y:50,w:1200,h:700});
    fill(left,{x:100,y:100,w:700,h:650});
    fill(pane,{x:800,y:100,w:500,h:650});
    body.box={x:840,y:180,w:420,h:200};
    return {field,body,pane,left,overlay,win};
}
check('full-window-overlay-misses-but-right-editor-binds-and-streams',()=>{
    const p=pageFixture();
    assert.equal(locate(p.overlay,ax).status,'mixed-controls');
    const found=locatePage(p.win,{...ax,value:n=>{
        assert.ok(n===p.field||n===p.body); return n.value;
    }},{x:900,y:210});
    assert.equal(found.node,p.body); assert.equal(found.title,p.field);
    const {tick,spoken}=setup(found.value);
    tick(found.value,3000);
    for(const [i,text] of ['\n你：测试','\n我：一','\n我：二'].entries()){
        p.body.value+=text;
        for(const t of [4000,7200,7800]) tick(readRegion(found.node,ax),t+4000*i);
    }
    assert.deepEqual(spoken,['一','二']);
});
check('only-a-single-visible-named-editor-may-auto-bind',()=>{
    const p=pageFixture('SiaLog · 侧聊｜任务','我：已有');
    assert.equal(locatePage(p.win,ax).node,p.body);
    assert.equal(locatePage(p.win,ax,null,'沟通记录').node,undefined);
    assert.equal(locatePage(p.win,ax,{x:200,y:200}).node,undefined);
    p.body.hidden=true;
    assert.equal(locatePage(p.win,ax).node,undefined);
    p.body.hidden=false; p.field.value='其他文档';
    assert.equal(locatePage(p.win,ax).node,undefined);
    p.field.value='沟通记录'; p.body.value='';
    assert.equal(locatePage(p.win,ax).node,undefined);
    assert.equal(locatePage(p.win,ax,null,'沟通记录',true).node,p.body);
    assert.equal(locatePage(p.win,ax,null,'沟通记录',false).node,undefined);
    p.body.value=base;
    p.pane.parent.children.push(pageFixture().pane);
    assert.equal(locatePage(p.win,ax).status,'ambiguous-page');
});
check('baseline-and-startup-loading', () => {
    const {tick,spoken,watcher} = setup();
    tick(base + '\n我：丙', 2200); tick(base + '\n我：丙', 5199);
    assert.equal(watcher.status,'baseline-settling');
    tick(base + '\n我：丙',5200);
    assert.equal(watcher.status,'listening'); assert.equal(spoken.length,0);
});
check('debounced-append-only-once', () => {
    const {tick,spoken} = setup();
    tick(base,3100);
    tick(base+'\n我：丙',3300);
    const v = base+'\n我：丙丁';
    tick(v,4300); tick(v,7299); assert.equal(spoken.length,0);
    tick(v,7300); tick(v,9000); tick(v,16000);
    assert.deepEqual(spoken,['丙丁']);
});
check('editor-adds-and-removes-a-trailing-empty-block',()=>{
    const {tick,spoken,watcher}=setup(base+'\n');
    tick(base+'\n',3500); tick(base,4000); tick(base,7200);
    const next=base+'\n我：新增';
    tick(next+'\n\n',8000); tick(next+'\n\n',11200);
    tick(next+'\n',12000); tick(next+'\n',15200);
    assert.equal(watcher.closed,false);
    assert.deepEqual(spoken,['新增']);
});
check('continuation-mixed-speakers-and-repeated-content', () => {
    const {tick,spoken} = setup();
    tick(base,3000);
    const v = base+'我：历史尾行\n你：提问\n 我: 同\n旁白\n我：\n我：同';
    tick(v,3500); tick(v,6600); tick(v,6800); tick(v,7000);
    assert.deepEqual(spoken,['同','同']);
});
check('busy-queue-and-stop', () => {
    const {tick,spoken,voice,watcher} = setup(base+'\n');
    tick(base+'\n',3100); voice.isBusy=true;
    const v=base+'\n我：一\n我：二';
    tick(v,4000); tick(v,7000); assert.equal(spoken.length,0);
    voice.isBusy=false; tick(v,8000); watcher.stop('stopped'); tick(v,9000);
    assert.deepEqual(spoken,['一']); assert.equal(voice.cancelled,true);
    const restarted=setup(v); restarted.tick(v,4000);
    assert.equal(restarted.spoken.length,0);
});
check('rewrite-loss-and-speech-error-stop', () => {
    for (const event of ['rewrite','loss','error']) {
        const {tick,spoken,watcher,voice}=setup();
        const v=base+'\n我：一\n我：二'; tick(base,3000);
        voice.isBusy=true; tick(v,4000); tick(v,8000);
        if (event==='rewrite') tick('你：新\n我：旧',8200);
        if (event==='loss') tick(null,8200);
        if (event==='error') { voice.isBusy=false; voice.reject=true; tick(v,8200); }
        tick(v,16000);
        assert.equal(watcher.closed,true); assert.equal(watcher.queue.length,0);
        assert.equal(spoken.length,0); assert.equal(voice.cancelled,true);
    }
});
check('text-area-and-text-field-without-coordinate-or-seed', () => {
    for (const role of ['AXTextArea','AXTextField']) {
        const el=node(role,'你:一\r\n我：二\u2029');
        assert.equal(locate(el,ax).value,'你:一\n我：二\n');
    }
    assert.equal(locate(node('AXTextField','未标记'),ax).node,undefined);
});
check('static-paragraphs-through-live-pipeline', () => {
    const leaf=node('AXStaticText','你：甲');
    const group=node('AXScrollArea',node('AXParagraph',leaf),
        node('AXParagraph',node('AXStaticText','我：'),node('AXStaticText','乙')),node('AXScrollBar'));
    node('AXWindow',group); const found=locate(leaf,ax);
    assert.equal(found.node,group); assert.equal(found.value,base);
    const {tick,spoken}=setup(found.value); tick(readRegion(group,ax),3000);
    const next=node('AXParagraph',node('AXStaticText','我：'),node('AXStaticText','新'));
    group.children.push(next); next.parent=group;
    tick(readRegion(group,ax),3200); tick(readRegion(group,ax),6300); tick(readRegion(group,ax),8000);
    assert.deepEqual(spoken,['新']);
});
check('mixed-controls-limits-unreadable-values', () => {
    const leaf=node('AXStaticText','你：一');
    node('AXWindow',node('AXGroup',leaf,node('AXButton'),node('AXStaticText','我：二')));
    assert.equal(locate(leaf,ax).node,undefined);
    assert.throws(()=>readRegion(node('AXStaticText'),ax));
    assert.throws(()=>readRegion(node('AXGroup',node('AXTextArea',base)),ax));
    assert.throws(()=>readRegion(node('AXTextArea','甲'.repeat(1000001)),ax));
});
function environment() {
    const old = {value:base}, next = {value:'你：甲\n我：历史乙'};
    const spoken = [];
    let underPointer = old;
    const session = new Session(() => {
        const pinned = underPointer;
        return {role:'AXTextArea', value:pinned.value, read() {
            if (pinned.error) { const e=new Error(); e.status=pinned.error; throw e; }
            return pinned.value;
        }};
    }, () => ({busy:()=>false, start:v=>{spoken.push(v);return true;}, stop() {}}));
    const step = (t,shift=false)=>session.step(t,shift);
    const bind = t=>{step(t);step(t+250,true);step(t+800,true);step(t+1000);step(t+4200);};
    return {old,next,session,spoken,step,bind,pointToNext:()=>{underPointer=next;}};
}
check('switch-return-rebind-skip-gap-and-play-new-once', () => {
    const e=environment(); e.bind(0);
    e.old.value+='\n我：首次'; e.step(4400); e.step(7500);
    e.old.error='ax-invalid-element'; e.step(7800);
    assert.equal(e.session.status,'rebind-ax-invalid-element');
    e.pointToNext(); e.step(200000);
    assert.equal(e.session.reader,null); // no automatic attachment after a long absence
    e.bind(201000); assert.equal(e.session.status,'listening');
    e.next.value+='\n我：返回后'; e.step(206000); e.step(209100); e.step(210000);
    assert.deepEqual(e.spoken,['首次','返回后']);
});
check('explicit-rebind-replaces-readable-stale-node', () => {
    const e=environment(); e.bind(0); e.pointToNext(); e.bind(6000);
    e.old.value+='\n我：旧节点'; e.next.value+='\n我：新节点';
    e.step(10500); e.step(14000); e.step(18000);
    assert.deepEqual(e.spoken,['新节点']);
});
check('short-outage-rebaselines-and-long-outage-waits', () => {
    const e=environment(); e.bind(0);
    e.old.error='ax-busy'; e.step(4500);
    assert.equal(e.session.status,'retrying-same-target');
    e.old.value+='\n我：失联期间'; delete e.old.error; e.step(5000); e.step(8500);
    e.old.value+='\n我：恢复之后'; e.step(9000); e.step(12200);
    e.old.error='ax-busy'; e.step(12500); e.step(18000);
    assert.equal(e.session.status,'rebind-ax-timeout');
    assert.deepEqual(e.spoken,['恢复之后']);
});
check('long-hold-binds-once-even-while-listening', () => {
    const e=environment(); e.step(0,true); e.step(750,true); e.step(3900,true);
    e.old.value+='\n我：长按期间'; e.step(4200,true); e.step(7400,true); e.step(8400,false);
    assert.deepEqual(e.spoken,['长按期间']);
});
check('startup-pins-once-and-switch-cancels-synthesis-and-queue',()=>{
    let value=base,bindings=0,cancelled=0,started=0;
    const session=new Session(title=>{
        bindings++;
        assert.equal(title,'沟通记录');
        return {role:'AXTextArea',value,read:()=>value};
    },()=>({busy(){return !!started;},start(){started++;return true;},stop(){cancelled++;}}));
    session.step(0,false,'沟通记录');session.step(3100,false);
    value+='\n我：甲\n我：乙';session.step(3200,false);session.step(6400,false);
    value='你：另页\n我：不读';session.step(6600,false);session.step(11000,false);
    assert.deepEqual([bindings,started,cancelled],[1,1,1]);
    assert.equal(session.reader,null);
});
check('post-start-audio-failure-stops-even-with-empty-queue',()=>{
    let value=base,stopped=false;
    const session=new Session(()=>({role:'AXTextArea',value,read:()=>value}),()=>({
        start(){this.status='synthesizing';return true;},
        busy(){if (this.status) throw Object.assign(new Error(),{status:'empty-audio'});return false;},
        stop(){stopped=true;}
    }));
    session.step(0,false,true);session.step(3100,false); value+='\n我：一';
    session.step(3400,false);session.step(6600,false);session.step(6900,false);
    assert.equal(stopped,true);assert.equal(session.status,'rebind-empty-audio');
});
check('dictated-start-preserves-pending-reply-and-scopes-close',()=>{
    let value='', selected=0, stopped=0;
    const spoken=[];
    const session=new Session(request=>{
        selected++;
        assert.equal(request.title,'沟通记录');
        return {role:'AXTextArea',value,read:()=>value};
    },()=>({busy:()=>false,start(line){spoken.push(line);return true;},stop(){stopped++;}}));
    const a={op:'dialogue',owner:'A',title:'沟通记录',empty:true};
    session.command(a,0);
    session.step(3100,false);
    value='你：准备\n我：开始';session.step(3200,false);
    session.command(a,3400);
    session.command({...a,owner:'B'},3600);
    session.command({op:'end',owner:'B'},3800);
    session.step(6300,false);
    assert.deepEqual(spoken,['开始']);
    assert.equal(selected,1);
    session.command({op:'end',owner:'A'},6600);
    assert.equal(stopped,1);assert.equal(session.reader,null);
    assert.equal(session.owner,null);
    assert.equal(session.status,'awaiting-page');
    session.command({...a,owner:'B'},7100);
    session.step(11000,false);
    assert.equal(selected,2);
    assert.deepEqual(spoken,['开始']);
});
check('spoken-rebind-after-switch-skips-history',()=>{
    const e=environment();
    const cmd={op:'dialogue',owner:'A',title:'沟通记录'};
    e.session.command(cmd,0);e.step(3200);
    e.old.error='ax-invalid-element';e.step(3400);
    e.pointToNext();e.session.command(cmd,3800);e.step(7100);
    e.next.value+='\n我：继续';e.step(7300);e.step(10400);
    assert.deepEqual(e.spoken,['继续']);
    e.bind(11000);
    assert.equal(e.session.owner,null);
    e.session.command({op:'end',owner:'A'},16000);
    assert.equal(e.session.status,'listening');
});
