#!/usr/bin/env python3
"""R16B.4-reverse1: apply to reconstructed R16B.3 client or extracted server.
Usage: python3 r16b4-reverse-patch.py <directory> [--server]
Never apply on an already patched build. Existing ZIPs are retained.
"""
from pathlib import Path
import argparse, hashlib, json, re, subprocess

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('root',type=Path); ap.add_argument('--server',action='store_true')
a=ap.parse_args(); root=a.root; server=a.server
site=root/'engine' if server else root
old='R15M17-cumulativa-offline' if server else 'R16B.3-cumulativa'
release='R16B.4-reverse1'; engine='R16B.4-reverse1-engine'; version=engine if server else release+'-cumulativa'
if (site/'version.txt').read_text(encoding='utf-8').strip()!=old:
    raise SystemExit('Wrong base version; reconstruct R16B.3 first')
files={}
def load(p):
    p=Path(p)
    if p not in files: files[p]=p.read_text(encoding='utf-8')
    return files[p]
def replace(p,old,new):
    p=Path(p); s=load(p)
    if s.count(old)!=1: raise SystemExit(f'Unexpected source: {p}: {old[:100]!r} ({s.count(old)} occurrences)')
    files[p]=s.replace(old,new,1)
def js(name): return site/'js'/name
core=js('01-core.js'); legacy=js('06-game-legacy.js'); cpu=js('09a-race-cpu-logic.js')
# Preserve original physics API and constants. Apply a single input policy before physics.
POLICY=r'''  // R16B.4: brake is a wire/legacy field representing reverse intent, not a brake pedal.
  function reverseOnlyControl(speed,control,baseMax,allowed=true){
    const request=!!control.brake;
    // Signed speed: reverse remains available while travelling backwards; a forward
    // impact above the threshold cannot turn a held R into a normal brake.
    const active=request&&allowed&&Number.isFinite(speed)&&Number.isFinite(baseMax)&&baseMax>0&&speed<=baseMax*.10;
    return {...control,gas:!active,brake:active,reverseActive:active,reverseDenied:request&&!active};
  }
  function arcadeRecoveryProtected(c){
    return !!(c.jump>0||c.deskBridge||c.boxTransit>0||c.bridgeTakeoff||c.tableFalling>0||c.bridgeMissActive||c.bridgeExitVisual>0||c.respawnGrace>0||c.oilSpin>0||c.slip>.1||c.jamTimer>0||c.claw>0||c.boxExitAssist>0||c.deskExitAssist>0);
  }
'''
replace(core,'  function stepDriveSpeed(speed,control,dt,profile,boost=false){',POLICY+'  function stepDriveSpeed(speed,control,dt,profile,boost=false){')
replace(core,'resolveBorderContact,stepDriveSpeed,pickupSegments','resolveBorderContact,stepDriveSpeed,reverseOnlyControl,arcadeRecoveryProtected,pickupSegments')
# Apply after all circuit-specific steering and environment decisions. Humans and CPU use
# the same gate. A human online is determined by membership, not the current camera car.
WRAPPER=r'''function inputFor(c){
 const ctl=inputForBase(c),human=race.mode==='online'?!!onlineSession?.members[c.id]:c===race.player;
 const requested=human?!!ctl.brake:c.reverseRecovery>0;
 const allowed=human?!(c.jump>0||c.deskBridge||c.boxTransit>0||c.bridgeTakeoff||c.tableFalling>0):!c.onBridge&&!K.arcadeRecoveryProtected(c);
 // The old field name is kept for keyboard binding and network compatibility.
 const out=K.reverseOnlyControl(c.speed,{...ctl,brake:requested},c.profile.max,allowed);
 return out;
}
function inputForBase(c){const ctl=ttrRaceDrivers.inputFor(c);'''
replace(legacy,'function inputFor(c){const ctl=ttrRaceDrivers.inputFor(c);',WRAPPER)
# Stale network input cannot be interpreted as a reverse request. Auto acceleration
# remains the same as when the driver releases all keys.
replace(legacy,"{steer:0,gas:false,brake:true};","{steer:0,gas:true,brake:false};")
# Prediction receives raw input requests too; normalize at the same physics boundary.
replace(legacy,' p.speed=stepDriveSpeed(p.speed,ctl,dt,{max:vmax,acc},boost&&p.jam<=0);',' ctl=K.reverseOnlyControl(p.speed,ctl,c.profile.max);\n p.speed=stepDriveSpeed(p.speed,ctl,dt,{max:vmax,acc},boost&&p.jam<=0);')
# Recovery runs identically on client and server; no reverse from route stagnation alone.
RECOVERY=r''' function updateRecovery(c,dt){
  const race=getRace(),session=getOnlineSession(),K=window.TTRCore;
  if(race.mode==='online'?session?.members[c.id]:c===race.player){c.aiArcadeRecovery=null;c.reverseRecovery=0;return;}
  if(c.done||c.eliminated)return;
  const time=race.time,level=(race.aiFactor||1)<.95?0:(race.aiFactor||1)<1.1?1:2;
  const key=(race.elim?.round??0)+':'+c.lapsCompleted+':'+(c.shortcutRespawns||0);
  let s=c.aiArcadeRecovery;
  const reset=()=>{c.aiArcadeRecovery={key,x:c.x,y:c.y,still:0,tries:0,stage:'observe',since:time};c.reverseRecovery=0;c.stuckTime=0;return c.aiArcadeRecovery;};
  if(!s||s.key!==key)s=reset();
  // Airborne, scripted transit, narrow elevated decks and surface effects are handled
  // by existing circuit safety; never force a reverse manoeuvre in these states.
  if(c.onBridge||K.arcadeRecoveryProtected(c)){
    if(s.stage!=='observe')c.aiReverseAborted=(c.aiReverseAborted||0)+1;
    reset();c.aiProgressWindow=null;c.breakfastCupRecovery=null;c.aiRecoveryUntil=0;return;
  }
  const phase=K.mod(c.routeResolvedNear?.p??c.p,1);
  let w=c.aiProgressWindow;
  if(!w||w.key!==key)w=c.aiProgressWindow={key,p:phase,time};
  const advance=K.mod(phase-w.p,1),cup=race.trackId==='colazione-turbo'&&phase>=.205&&phase<=.345;
  if(c.breakfastCupRecovery&&(!cup||time>=c.breakfastCupRecovery.until))c.breakfastCupRecovery=null;
  if(advance>.008&&advance<.5){w.p=phase;w.time=time;w.attempted=false;c.breakfastCupRecovery=null;if(s.stage==='observe')c.aiRecoveryUntil=0;}
  else if(time-w.time>2.6&&!w.attempted){
    w.attempted=true;c.tryShortcut=false;c.deskTry=false;c.aiPassUntil=0;c.aiOilSeen=null;c.aiRecoveryUntil=time+3.1;
    if(cup)c.breakfastCupRecovery={targetP:K.mod(phase+.015,1),until:time+3.1,lap:c.lapsCompleted,round:race.elim?.round,recoveries:c.shortcutRespawns||0};
  }
  const fx=Math.cos(c.a),fy=Math.sin(c.a);
  const live=o=>o!==c&&!o.done&&!o.eliminated&&!o.onBridge&&!(o.jump>0)&&!(o.boxTransit>0);
  const local=o=>{const x=o.x-c.x,y=o.y-c.y;return {f:x*fx+y*fy,l:-x*fy+y*fx};};
  const behind=o=>{const {f,l}=local(o),long=((c.length||45)+(o.length||2*(o.r||20)))*.5+24,wide=((c.width||35)+(o.width||2*(o.r||20)))*.5+5;return f<0&&f>-long&&Math.abs(l)<wide;};
  const rearBlocked=()=>race.cars.some(o=>live(o)&&behind(o))||props.some(o=>o.solid&&behind(o));
  const queued=()=>race.cars.some(o=>{if(!live(o)||o.speed<=25)return false;const {f,l}=local(o);return f>0&&f<85&&Math.abs(l)<((c.width||35)+(o.width||35))*.5+8;});
  const speed=Math.abs(c.speed||0),limit=c.profile.max*.10,threshold=[1.2,1.0,.8][level];
  if(s.stage==='reverse'){
    if(c.reverseRecovery>0&&c.speed<=limit&&!rearBlocked())return;
    if(c.reverseRecovery>0)c.aiReverseAborted=(c.aiReverseAborted||0)+1;
    c.reverseRecovery=0;s.stage='forward';s.x=c.x;s.y=c.y;s.until=time+1.35;return;
  }
  if(s.stage==='forward'){
    if(c.speed>limit&&distance(c,s)>35){c.aiReverseSuccess=(c.aiReverseSuccess||0)+1;reset();return;}
    if(time<s.until)return;
    c.aiReverseFailures=(c.aiReverseFailures||0)+1;s.stage='observe';s.x=c.x;s.y=c.y;s.still=0;
  }
  if(distance(c,s)>12||speed>limit){s.x=c.x;s.y=c.y;s.still=0;s.tries=0;s.since=time;c.stuckTime=0;return;}
  if(queued()){s.still=0;s.since=time;c.stuckTime=0;return;}
  s.still+=dt;c.stuckTime=s.still;
  if(s.still>=threshold&&s.tries<2&&!rearBlocked()){
    s.stage='reverse';s.tries++;c.aiReverseStarts=(c.aiReverseStarts||0)+1;c.reverseRecovery=[.65,.75,.85][level];
    c.tryShortcut=false;c.deskTry=false;c.aiPassUntil=0;c.aiOilSeen=null;c.aiRecoveryUntil=time+3;return;
  }
  if(time-s.since>6&&s.still>=threshold){recoverCar(c,'cpu-stuck');c.speed=48;c.aiArcadeRecovery=null;c.reverseRecovery=0;c.aiProgressWindow=null;c.breakfastCupRecovery=null;c.aiRecoveryUntil=0;c.stuckTime=0;}
 }
'''
s=load(cpu)
start=' function updateRecovery(c,dt) {'; end=' function tacticalTurboSafe(c,race){'
if s.count(start)!=1 or s.count(end)!=1: raise SystemExit('CPU recovery anchors mismatch')
files[cpu]=s[:s.index(start)]+RECOVERY+s[s.index(end):]
# Avoid obstacle-stuck checkpoint resets beating CPU's two recovery attempts.
# Retain the original human safety rule and all genuine route/fall penalties.
replace(legacy,'getRace:()=>race,props,contactWithProp,stuckRecoveryStep,recoverCar,', "getRace:()=>race,props,contactWithProp,stuckRecoveryStep:(c,dt,time,contact)=>{const stuck=stuckRecoveryStep(c,dt,time,contact);const human=race.mode==='online'?!!onlineSession?.members[c.id]:c===race.player;return stuck&&human;},recoverCar,")
# In a normal race, physics/CPU counters stay cumulative across elimination rounds.
replace(legacy,"'environmentBallHits','environmentContacts','environmentShortcutAvoids'])", "'environmentBallHits','environmentContacts','environmentShortcutAvoids','aiReverseStarts','aiReverseSuccess','aiReverseFailures','aiReverseAborted'])")
replace(legacy,'m.brake+=ctl.brake?dt:0;}', "m.brake+=ctl.brake?dt:0;m.reverseSeconds=(m.reverseSeconds||0)+(ctl.reverseActive?dt:0);m.reverseTravelSeconds=(m.reverseTravelSeconds||0)+(ctl.reverseActive&&c.speed<0?dt:0);m.reverseDeniedSeconds=(m.reverseDeniedSeconds||0)+(ctl.reverseDenied?dt:0);m.coastSeconds=(m.coastSeconds||0)+(!ctl.gas&&!ctl.brake?dt:0);}")
replace(legacy,"brake:'Freno / Retro'","brake:'Retromarcia'")
replace(legacy,"version:'0.13.6.159'","version:'0.13.6.161'")
if server:
    adapter=root/'engine.cjs'
    replace(adapter,"BUILD='R15M17-cumulativa-offline'",f"BUILD='{engine}'")
    # The server adapter must intercept inputForBase, NOT the final gate.
    replace(adapter,"replace('function inputFor(c){const ctl=',\"function inputFor(c){if(race?.mode==='online'&&onlineSession?.members[c.id])return onlineHostInput(c);const ctl=\");", "replace('function inputForBase(c){const ctl=',\"function inputForBase(c){if(race?.mode==='online'&&onlineSession?.members[c.id])return onlineHostInput(c);const ctl=\");")
    # This substitution targeted the deleted old recovery body. Keep all other adapters.
    replace(adapter,"replace(\"if(c!==race.player&&!(race.mode==='online'&&onlineSession?.members[c.id]))\",\"if(race.mode==='online'?!onlineSession?.members[c.id]:c!==race.player)\");",'')
    replace(root/'server.js',"RELEASE='R16B.3'",f"RELEASE='{release}'")
    test=root/'verify.test.cjs'
    replace(test,"health.release,'R16B.3'",f"health.release,'{release}'")
    files[test]=files[test].replace('R15M17-cumulativa-offline',engine)
    # Update checked engine manifest after writing modified sources; first verify the original hashes.
    manifest_path=site/'manifest.json'; manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('build')!=old: raise SystemExit('Unexpected engine manifest')
    for name,digest in manifest['modules'].items():
        if hashlib.sha256(js(name).read_bytes()).hexdigest()!=digest: raise SystemExit('Original engine module hash mismatch: '+name)
    manifest['build']=engine
else:
    html=site/'index.html'
    replace(html,'id="brake" data-i18n="brake">FRENO</button>','id="brake" aria-label="Retromarcia / Reverse" title="R">R</button>')
    replace(html,'name="ttr-build" content="R16B.3-cumulativa"',f'name="ttr-build" content="{version}"')
    files[html]=files[html].replace('v=r16b3','v=r16b4reverse1').replace('R16B.3',release)
    replace(legacy,"d.release==='R16B.3'&&d.engine==='R15M17-cumulativa-offline'",f"d.release==='{release}'&&d.engine==='{engine}'")
    files[legacy]=files[legacy].replace('R16B.3',release)
# Set actual runtime build on both variants if present.
files[legacy]=files[legacy].replace('R16B.3',release)
files[site/'version.txt']=version+'\n'
# Do not modify the original ZIPs. All anchors must match before writing.
for p,s in files.items(): p.write_text(s,encoding='utf-8')
for p in files:
    if p.suffix in ('.js','.cjs'): subprocess.run(['node','--check',str(p)],check=True)
if server:
    for name in manifest['modules']: manifest['modules'][name]=hashlib.sha256(js(name).read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
# Test actual patched core and CPU modules before publishing.
subprocess.run(['node','-e',r'''
const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('node:assert/strict');
const ctx={window:{}};vm.createContext(ctx);ctx.globalThis=ctx.window;
for(const f of ['01-core.js','09a-race-cpu-logic.js'])vm.runInContext(fs.readFileSync(path.join(process.argv[1],'js',f),'utf8'),ctx);
const K=ctx.window.TTRCore, base=250, dt=1/60, profile={max:base,acc:200};
const policy=(s,r,allowed=true)=>K.reverseOnlyControl(s,{steer:.25,gas:false,brake:r},base,allowed);
for(const speed of [26,100,250,355]){const ctl=policy(speed,true);assert.equal(ctl.brake,false);assert.equal(ctl.gas,true);}
assert.equal(policy(25,true).brake,true);assert.equal(policy(0,true).brake,true);assert.equal(policy(-100,true).brake,true);assert.equal(policy(-100,false).gas,true);assert.equal(policy(0,true,false).brake,false);
let s=250;for(let i=0;i<60;i++)s=K.stepDriveSpeed(s,policy(s,true),dt,profile);assert.equal(s,250);
s=0;for(let i=0;i<60;i++)s=K.stepDriveSpeed(s,policy(s,true),dt,profile);assert.equal(s,-112);for(let i=0;i<60;i++)s=K.stepDriveSpeed(s,policy(s,false),dt,profile);assert(s>0);
const player={id:0,x:1000,y:1000}, c={id:1,x:0,y:0,a:0,p:.1,speed:0,lapsCompleted:0,profile,reverseRecovery:0};
let race={mode:'race',trackId:'desk-drift',aiFactor:1.13,time:0,cars:[player,c],player}, session=null, respawns=0, props=[];
const cpu=ctx.window.TTRRaceCPU.create({getRace:()=>race,getOnlineSession:()=>session,distance:(a,b)=>Math.hypot(a.x-b.x,a.y-b.y),props,recoverCar:()=>{respawns++},clawTarget:()=>null,useItem:()=>{}});
function tick(n,move){for(let i=0;i<n;i++){race.time+=dt;c.reverseRecovery=Math.max(0,c.reverseRecovery-dt);if(move)move();cpu.updateRecovery(c,dt);}}
c.speed=100;tick(120,()=>c.x+=100*dt);assert.equal(c.aiReverseStarts||0,0);
c.speed=20;tick(120,()=>c.x+=20*dt);assert.equal(c.aiReverseStarts||0,0);
c.speed=0;c.oilSpin=1;tick(100);assert.equal(c.aiReverseStarts||0,0);c.oilSpin=0;
player.x=c.x+50;player.y=c.y;player.speed=50;tick(100);assert.equal(c.aiReverseStarts||0,0);player.x=1000;player.y=1000;
tick(50);assert.equal(c.aiReverseStarts,1);assert(c.reverseRecovery>0);c.speed=-60;tick(53,()=>c.x-=1);c.speed=100;tick(30,()=>c.x+=100*dt);assert.equal(c.aiReverseSuccess,1);assert.equal(respawns,0);
// Online membership must distinguish humans from CPUs even when camera car changes.
race.mode='online';session={members:[player,c]};c.speed=0;tick(100);assert.equal(c.aiReverseStarts,1);session.members[1]=null;race.player=c;tick(55);assert.equal(c.aiReverseStarts,2);
console.log('PASS: reverse gate, full throttle, reverse/release physics, movement, oil, queue, recovery, online membership');
// reset after online test
race.mode='race';race.player=player;session=null;c.aiArcadeRecovery=null;c.reverseRecovery=0;c.stuckTime=0;c.aiReverseStarts=0;c.aiReverseFailures=0;c.speed=0;c.onBridge=true;tick(200);assert.equal(c.aiReverseStarts,0);c.onBridge=false;c.jump=1;tick(100);assert.equal(c.aiReverseStarts,0);c.jump=0;
props.push({x:c.x-25,y:c.y,r:20,solid:true});tick(180);assert.equal(c.aiReverseStarts,0);assert.equal(respawns,0);props.pop();tick(1);assert.equal(c.aiReverseStarts,1);
// no movement while attempting to back out, both attempts fail and only then respawn
for(let i=0;i<500&&respawns===0;i++)tick(1);assert.equal(c.aiReverseStarts,2);assert.equal(c.aiReverseFailures,2);assert.equal(respawns,1);
console.log('PASS: protected bridge and jump, rear obstruction, two failed attempts, fallback');

''',str(site)],check=True)
print(version,': patched and checked',len(files),'files')
