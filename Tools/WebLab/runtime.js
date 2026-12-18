// Kairo Web Lab • deterministic adapter for the native kairo-lab 1 contract.
// The renderer never changes the simulated state. Clock ticks and user orders
// enter through the same function used by the replay verifier and the editor.
const Lab = (() => {
  'use strict';
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  const directions = [[1,0],[0,1],[-1,0],[0,-1]];
  const distance = (a,b) => Math.abs(a.x-b.x)+Math.abs(a.y-b.y);
  const inside = (p,x,y) => x>=0 && x<p.w && y>=0 && y<p.h;
  const cell = (p,c) => p.rows[c.y]?.[c.x];
  const cells = (p,tile) => p.rows.flatMap((r,y)=>[...r].flatMap((c,x)=>c===tile?[{x,y}]:[]));
  const around = a => directions.map(([dx,dy])=>({x:a.x+dx,y:a.y+dy}));
  const bounds = (p,n) => p.kind==='strategy' ? [64,4000][n] : [128,8000][n];

  // Accept a deliberately narrow subset of C++ stream syntax. Only printable
  // ASCII, ASCII whitespace and unsigned decimal counts cross the boundary.
  function parse(source) {
    check(typeof source==='string' && source.length>0 && source.length<=16384,'Expected 1–16,384 bytes.');
    check(!/[^\t\n\r -~]/.test(source),'Use printable ASCII characters in .klab files.');
    const token = /\s*("(?:[^"\\]|\\.)*"|[^\s"]+)/y;
    let pos=0;
    function read() {
      token.lastIndex=pos;
      const match=token.exec(source);
      check(match,'Missing or malformed record at byte '+pos+'.');
      pos=token.lastIndex;
      check(pos===source.length || /\s/.test(source[pos]),'Separate records with whitespace.');
      return match[1];
    }
    const expect = s => check(read()===s,'Expected "'+s+'" at byte '+pos+'.');
    function num(min,max) {
      const s=read();
      check(/^\d+$/.test(s) && +s>=min && +s<=max,'Expected '+min+'–'+max+' at byte '+pos+'.');
      return +s;
    }
    function word(optional=false) {
      const s=read();
      check(/^[a-zA-Z0-9_-]{1,32}$/.test(s) && (optional||s!=='-'),'Invalid identifier at byte '+pos+'.');
      return s;
    }
    function text(max) {
      const s=read(), value=s.slice(1,-1).replace(/\\(.)/g,'$1');
      check(s[0]==='"' && value.length && value.length<=max && !/[^ -~]/.test(value),
            'Use 1–'+max+' printable characters inside quotes.');
      return value;
    }
    const many = (max,fn) => Array.from({length:num(1,max)},()=>fn());
    expect('kairo-lab');num(1,1);expect('kind');
    const p={kind:word()};
    check(['defense','strategy','story'].includes(p.kind),'Choose defense, strategy or story.');
    if (p.kind==='story') {
      expect('objectives');
      const known=new Set(['-']);
      p.objectives=many(32,()=>{
        expect('objective');const id=word(),need=word(true);
        check(!known.has(id)&&known.has(need),'Duplicate objective or missing earlier prerequisite.');
        known.add(id);return {id,need};
      });
      expect('entry');p.entry=word();expect('nodes');
      const ids=new Set();
      p.nodes=many(32,()=>{
        expect('node');const id=word(),line=text(54);
        check(!ids.has(id),'Duplicate node '+id+'.');ids.add(id);
        const choices=many(2,()=>{
          expect('choice');const label=text(24),next=word(true),need=word(true),give=word(true);
          check(known.has(need)&&known.has(give),'Choice references an unknown objective.');
          return {label,next,need,give};
        });
        return {id,line,choices};
      });
      check(ids.has(p.entry),'Entry node is missing.');
      for(const node of p.nodes) for(const c of node.choices)
        check(c.next==='-'||ids.has(c.next),'Missing destination '+c.next+'.');
    } else {
      expect('size');p.w=num(4,20);p.h=num(4,16);
      if(p.kind==='defense') {expect('gold');p.gold=num(0,200);expect('lives');p.lives=num(1,20);}
      else {expect('goal');p.goal=num(1,120);}
      expect('map');
      p.rows=Array.from({length:p.h},(_,y)=>{
        const row=read(), pattern=p.kind==='defense'?/^[#.P=SE]+$/:/^[#.BRU]+$/;
        check(row.length===p.w && pattern.test(row),'Check width and tiles on row '+(y+1)+'.');return row;
      });
      if(p.kind==='defense') {
        expect('waves');p.waves=many(16,()=>{expect('wave');return {count:num(1,60),health:num(1,20),interval:num(1,20)};});
        p.path=route(p);
      } else {
        check(cells(p,'U').length===2 && cells(p,'B').length===1,'Place two workers and one base.');
        check(cells(p,'R').length*6>=p.goal,'Every deposit has six ore. Add ore or lower the goal.');
      }
    }
    expect('replay');
    let ticks=0;
    p.orders=many(bounds(p,0),()=>{
      if(p.kind==='story')return [num(0,1)];
      const op=word();
      if(op==='tick') {
        const n=num(1,1000);ticks+=n;
        check(ticks<=bounds(p,1),'Too many replay ticks.');return [op,n];
      }
      if(p.kind==='defense'&&op==='start')return [op];
      const str=p.kind==='strategy';
      check((str?['move','gather']:['build','upgrade']).includes(op),'Unknown order '+op+'.');
      const prefix=str?[op,num(0,1)]:[op];
      return [...prefix,num(0,p.w-1),num(0,p.h-1)];
    });
    check(!source.slice(pos).trim(),'Unexpected records after the replay.');
    return p;
  }
  function route(p) {
    const count=p.rows.join('').replace(/[^S=E]/g,'').length;
    const start=cells(p,'S');
    check(start.length===1 && cells(p,'E').length===1 && count>=3 && cells(p,'P').length,
          'Place one entrance, one exit, a road and a tower pad.');
    const path=[start[0]], seen=new Set();
    for(;;) {
      const at=path.at(-1), key=at.y*p.w+at.x;
      check(!seen.has(key),'The road loops back on itself.');seen.add(key);
      if(cell(p,at)==='E')break;
      const next=around(at).filter(c=>inside(p,c.x,c.y)&&'S=E'.includes(cell(p,c))&&
        (path.length===1||distance(c,path.at(-2))!==0));
      check(next.length===1,'Road dead end or fork at ('+at.x+', '+at.y+').');
      path.push(next[0]);
    }
    check(path.length===count,'Remove disconnected road tiles.');return path;
  }
  const quote = s => '"'+s.replace(/["\\]/g,'\\$&')+'"';
  function encode(p,orders=p.orders) {
    const rows=['kairo-lab 1','kind '+p.kind];
    if(p.kind==='story') {
      rows.push('objectives '+p.objectives.length,...p.objectives.map(o=>'objective '+o.id+' '+o.need),
                'entry '+p.entry,'nodes '+p.nodes.length);
      for(const n of p.nodes) {
        rows.push(['node',n.id,quote(n.line),n.choices.length].join(' '));
        for(const c of n.choices)rows.push(['choice',quote(c.label),c.next,c.need,c.give].join(' '));
      }
    } else {
      rows.push('size '+p.w+' '+p.h);
      if(p.kind==='defense')rows.push('gold '+p.gold,'lives '+p.lives);else rows.push('goal '+p.goal);
      rows.push('map',...p.rows);
      if(p.kind==='defense')rows.push('waves '+p.waves.length,...p.waves.map(w=>['wave',w.count,w.health,w.interval].join(' ')));
    }
    rows.push('replay '+orders.length,...orders.map(a=>a.join(' ')));
    return rows.join('\n')+'\n';
  }

  function create(p) {
    const common={won:false,ended:false,ticks:0};
    if(p.kind==='story')return {...common,node:p.entry,done:[]};
    if(p.kind==='strategy')return {...common,stored:0,base:cells(p,'B')[0],
      stock:p.rows.join('').split('').map(c=>c==='R'?6:0),
      units:cells(p,'U').map(c=>({...c,target:{...c},job:'idle',cargo:0}))};
    return {...common,gold:p.gold,lives:p.lives,wave:0,defeated:0,spawned:0,delay:0,
            active:false,towers:[],enemies:[],shots:[]};
  }
  function available(p,s,i) {
    const c=p.nodes.find(n=>n.id===s.node)?.choices[i];
    const has=id=>id==='-'||s.done.includes(id);
    return !!c && has(c.need) && (has(c.give)||has(p.objectives.find(o=>o.id===c.give).need));
  }
  // Stable right/down/left/up expansion matches RuntimeStrategy::Walk. A
  // blocked worker waits. The next simulation tick retries with fresh occupancy.
  function walk(p,s,u,target,near) {
    const visited=new Uint8Array(p.w*p.h),queue=[{at:u,first:u}];
    visited[u.y*p.w+u.x]=1;
    for(let i=0;i<queue.length;i++) {
      const {at,first}=queue[i];
      if(distance(at,target)===(near?1:0)) {u.x=first.x;u.y=first.y;return;}
      for(const a of around(at)) {
        const j=a.y*p.w+a.x;
        if(!inside(p,a.x,a.y)||visited[j]||!'.U'.includes(cell(p,a))||s.units.some(v=>v!==u&&!distance(a,v)))continue;
        visited[j]=1;queue.push({at:a,first:i===0?a:first});
      }
    }
  }
  function strategyTick(p,s) {
    if(s.won)return;
    for(const u of s.units) {
      const a=u.target,j=a.y*p.w+a.x;
      if(u.job==='move') {
        if(!distance(u,a))u.job='idle';else walk(p,s,u,a,false);
      } else if(u.job==='gather') {
        if(u.cargo===3||!s.stock[j]) {
          if(!u.cargo)u.job='idle';
          else if(distance(u,s.base)===1) {
            s.stored+=u.cargo;u.cargo=0;if(!s.stock[j])u.job='idle';
          } else walk(p,s,u,s.base,true);
        } else if(distance(u,a)===1) {s.stock[j]--;u.cargo++;}
        else walk(p,s,u,a,true);
      }
    }
    s.ended=s.won=s.stored>=p.goal;
  }
  function defenseTick(p,s) {
    s.shots=[];if(!s.active)return;
    const wave=p.waves[s.wave-1];
    if(s.spawned<wave.count) {
      if(s.delay===0) {
        s.enemies.push({index:0,hp:wave.health});s.spawned++;s.delay=wave.interval-1;
      } else s.delay--;
    }
    // Attack before movement. Discard kills before accounting for leaks.
    for(const tower of s.towers) {
      let target=null;
      for(const e of s.enemies) if(e.hp && distance(tower,p.path[e.index])<=2 &&
         (!target||e.index>target.index))target=e;
      if(target) {
        target.hp=Math.max(0,target.hp-tower.level);
        s.shots.push([tower,p.path[target.index]]);
      }
    }
    s.enemies=s.enemies.filter(e=>{
      if(!e.hp) {s.gold+=2;s.defeated++;return false;}
      if(++e.index>=p.path.length-1) {s.lives=Math.max(0,s.lives-1);return false;}
      return true;
    });
    if(!s.lives||(s.spawned===wave.count&&!s.enemies.length))s.active=false;
    s.won=s.lives>0 && !s.active && s.wave===p.waves.length;
    s.ended=s.won||!s.lives;
  }
  function act(p,s,a) {
    const [op,b,c,d]=a;
    if(p.kind==='story') {
      if(!available(p,s,op))return false;
      const choice=p.nodes.find(n=>n.id===s.node).choices[op];
      if(choice.give!=='-'&&!s.done.includes(choice.give))s.done.push(choice.give);
      s.node=choice.next;s.ended=s.node==='-';s.won=s.ended&&s.done.length===p.objectives.length;
      return true;
    }
    if(op==='tick') {
      s.ticks++;
      if(p.kind==='strategy')strategyTick(p,s);else defenseTick(p,s);
      return true;
    }
    if(p.kind==='strategy') {
      const u=s.units[b],a={x:c,y:d};
      if(!u||!inside(p,c,d))return false;
      if(op==='move' ? !'.U'.includes(cell(p,a)) : op!=='gather'||!s.stock[d*p.w+c])return false;
      u.target=a;u.job=op;return true;
    }
    if(s.ended)return false;
    if(op==='start') {
      if(s.active||s.wave>=p.waves.length)return false;
      s.active=true;s.wave++;s.spawned=s.delay=0;return true;
    }
    const pos={x:b,y:c}, tower=s.towers.find(t=>!distance(t,pos));
    if(op==='build'&&!tower&&cell(p,pos)==='P'&&s.gold>=4) {
      s.towers.push({...pos,level:1});s.gold-=4;return true;
    }
    if(op==='upgrade'&&tower&&tower.level===1&&s.gold>=5) {tower.level++;s.gold-=5;return true;}
    return false;
  }
  const perfect=(p,s)=>s.won && (p.kind!=='defense'||s.lives===p.lives);
  function* steps(p) {
    for(const [i,a] of p.orders.entries()) {
      const n=a[0]==='tick'?a[1]:1;
      for(let j=0;j<n;j++)yield {order:i+1,a:a[0]==='tick'?['tick',1]:a};
    }
  }
  function verify(p,observe) {
    const s=create(p);
    observe?.(s);
    for(const {order,a} of steps(p)) {
      check(act(p,s,a),'Replay order '+order+' failed ('+a.join(' ')+').');
      observe?.(s);
      if(p.kind==='defense')check(s.lives===p.lives,'First leak on tick '+s.ticks+', wave '+s.wave+'.');
    }
    check(s.won,p.kind==='strategy'?'Replay delivered '+s.stored+' of '+p.goal+' ore.':'Replay ends before the objective is complete.');
    return s;
  }
  function qualify(source,observe) {
    const p=parse(source);verify(p,observe);return p;
  }
  // Collapse consecutive ticks, retaining the native 1,000 tick record limit.
  function record(list,order) {
    if(order[0]==='tick'&&list.at(-1)?.[0]==='tick'&&list.at(-1)[1]<1000)list.at(-1)[1]++;
    else list.push(order.slice());
  }
  function defenseTrace(source) {
    const project = parse(source);
    if (project.kind !== 'defense') throw new Error('Expected a defense project.');
    const state = create(project);
    const lines = [JSON.stringify({format:'kairo.trace.v1', scenario:'defense', step_hz:10})];
    let tick = 0, rejected = 0;
    function snapshot() {
      const values = {
        rejected, lives:state.lives, gold:state.gold, wave:state.wave,
        defeated:state.defeated, spawned:state.spawned,
        enemies:state.enemies.length,
        enemy_hp:state.enemies.reduce((sum,e)=>sum+e.hp,0),
        towers:state.towers.length,
        tower_levels:state.towers.reduce((sum,t)=>sum+t.level,0),
        active:state.active, won:state.won, ended:state.ended
      };
      lines.push(JSON.stringify({tick, state:values}));
    }
    snapshot();
    for (const {a} of steps(project)) {
      // Rejected in-game orders are no-ops; a balance change may make them unaffordable.
      if (!act(project,state,a)) rejected++;
      if (a[0] === 'tick') {
        tick++;
        snapshot();
      }
    }
    return lines.join('\n')+'\n';
  }

  return {defenseTrace,parse,encode,create,verify,qualify,steps,act,perfect,record,available,cells,distance,bounds};
})();
if(typeof module!=='undefined')module.exports=Lab;
