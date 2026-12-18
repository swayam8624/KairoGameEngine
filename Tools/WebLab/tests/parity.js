'use strict';
const Lab=require('../runtime.js');
const assert=require('node:assert/strict');
const fs=require('node:fs'), os=require('node:os'), path=require('node:path');
const {spawnSync,execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'../../..');
const python=process.env.PYTHON || (process.platform==='win32'?'python':'python3');
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'kairo-parity-'));
const run=(cmd,args,opts={})=>execFileSync(cmd,args,{cwd:root,encoding:'utf8',timeout:90000,...opts});
const file=path.join(tmp,'candidate.klab');

function state(p,s) {
  if(p.kind==='defense')return ['D',s.gold,s.lives,s.wave,s.defeated,+s.active,+s.won,
    ...s.towers.flatMap(t=>['T',t.x,t.y,t.level]),...s.enemies.flatMap(e=>['E',e.index,e.hp])].join(' ');
  if(p.kind==='strategy')return ['S',s.stored,+s.won,...s.units.flatMap(u=>
    ['U',u.x,u.y,u.cargo,['idle','move','gather'].indexOf(u.job),u.target.x,u.target.y]),
    ...Lab.cells(p,'R').flatMap(a=>['R',s.stock[a.y*p.w+a.x]])].join(' ');
  return ['N',s.node,+s.won,+Lab.available(p,s,0),+Lab.available(p,s,1),...s.done].join(' ');
}
let states=0,success=0,rejections=0;
try {
  const probe=run(python,['-c','from Tools.WebLab.build import compile_probe; import sys; print(compile_probe(sys.argv[1]))',tmp]).trim();
  const samples=JSON.parse(run(python,['-c','from Tools.WebLab.build import TEMPLATES; import json;print(json.dumps({k:v[1] for k,v in TEMPLATES.items()}))']));
  function valid(source) {
    const p=Lab.parse(source), trace=[];
    Lab.verify(p,s=>trace.push(state(p,s)));
    assert.deepEqual(Lab.qualify(Lab.encode(p)),p);
    fs.writeFileSync(file,source,'ascii');
    const reference=run(probe,['--trace',file],{maxBuffer:8*1024*1024}).trim().split(/\r?\n/);
    assert.equal(trace.length,reference.length);
    for(const [i,line] of trace.entries())assert.equal(line,reference[i],'Mismatch at command/tick '+i);
    states+=trace.length;success++;
  }
  function invalid(source) {
    assert.throws(()=>Lab.qualify(source));
    fs.writeFileSync(file,source,'ascii');
    const err=spawnSync(probe,[file],{timeout:5000});
    assert.ifError(err.error);assert.equal(err.status,1,'Native verifier must reject this case cleanly.');
    rejections++;
  }
  valid(fs.readFileSync(path.join(__dirname,"../Cloudbreak.klab"),"ascii"));
  // Every documented starter must work in both the browser and native host.
  const docs=fs.readFileSync(path.join(__dirname,'../FORMAT.md'),'utf8');
  const examples=Array.from(docs.matchAll(/```text\r?\n([\s\S]*?)```/g),m=>m[1]);
  assert.equal(examples.length,3);
  for(const source of examples)valid(source);
  for(const s of Object.values(samples)) {
    valid(s);valid(s.replaceAll('\n','\r\n'));invalid(s+'junk');
    invalid(s.replace('kairo-lab 1','kairo-lab -4294967295'));
    invalid(s.replace('kairo-lab 1','kairo-lab +1'));
    invalid(s.replace('kairo-lab 1','kairo-lab 1kind'));invalid(s.replace('kairo-lab 1','kairo-lab 2'));
  }
  const d=samples['relay-defense'],n=samples['keeper-quest'],r=samples['resource-relay'];
  for(let i=0;i<80;i++) {
    const p=Lab.parse(d);
    p.gold=16+i%31;p.lives=i%20+1;
    p.waves[0]={count:i%17+3,health:1+i%3,interval:1+i%4};
    p.waves[1]={count:i%13+1,health:1+i%5,interval:1+i%5};
    if(i%2) {p.rows.reverse();for(const o of p.orders)if(o.length===3)o[2]=p.h-1-o[2];}
    valid(Lab.encode(p));
  }
  // A turn, multiple attack ranges and a nontrivial winning board.
  valid('kairo-lab 1 kind defense size 7 5 gold 9 lives 1 map ....... .P.P... S===... ...=... ...===E waves 1 wave 5 2 2 replay 4 build 1 1 upgrade 1 1 start tick 120');
  for(let i=1;i<=6;i++) {
    valid(r.replace('goal 6','goal '+i));valid(r.replace('move 0 2 1','move 0 1 4').replace('goal 6','goal '+i));
  }
  valid(n.replace('0 0 1 0','0 1 0 0 1 0').replace('replay 4','replay 6'));
  valid(n.replace('THE KEEPER THANKS YOU','</script> \\"quoted\\" & \\\\ slash'));
  for(const bad of [d.replace('build 3 2','build 3 3'),d.replace('gold 12','gold 3'),d.replace('tick 150','tick 1'),
    d.replace('gold 12','gold 201'),d.replace('wave 8 5','wave 8 20'),d.replace('tick 100','tick 1001'),
    d.replace('P..P..P','P.=P..P'),d.replace('S==','S.='),d.replace('S==','==='),d.replace('S==','SS='),
    d.replace('build 6 2','build 3 2'),d.replace('upgrade 6 2','upgrade 3 2'),d.replace('wave 6','wave 61'),
    r.replace('goal 6','goal 7'),r.replace('B','U'),r.replace('gather 1','gather 2'),r.replace('tick 100','tick 1'),
    r.replace('move 0 2 1','move 0 1 1'),r.replace('2 1','30 1'),r.replace('R','.'),n.replace('0 0 1 0','1 0 1 0'),
    n.replace('accept -','accept find'),n.replace('entry village','entry missing'),n.replace('node cave','node village'),
    n.replace('cave - accept','missing - accept'),n.replace('FINISH QUEST','x'.repeat(25)),n.replace('FINISH QUEST',''),
    'x'.repeat(16385),''])invalid(bad);
  console.log(success+' accepted fixtures • '+states+' matching states • '+rejections+' rejected fixtures');
} finally {fs.rmSync(tmp,{recursive:true,force:true});}
