(() => {
  'use strict';
  const $=id=>document.getElementById(id);

  const payload=JSON.parse(atob($('payload').textContent.trim()));
  const titles={cloudbreak:['Cloudbreak Pass','Tower defense'],'relay-defense':['Relay Defense','Tower defense'],
    'resource-relay':['Resource Relay','Strategy'],'mining-colony':['Mining Colony','Strategy'],
    'keeper-quest':['The Keeper','Quest'],'midnight-signal':['Midnight Signal','Interactive fiction'],
    custom:['My project','Custom']};
  const paths={
    open:'M3 18V5h7l2 3h9v3M3 19l3-8h16l-3 8H3Z',
    export:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
    down:'m6 9 6 6 6-6',play:'M6 4v16l14-8Z',pencil:'M4 16 16 4q2-2 4 0t0 4L8 20H4Zm10-10 4 4',
    replay:'M3 11a9 9 0 1 1 2 7M3 4v7h7M11 8v5l4 2',
    muted:'M3 9h4l5-4v14l-5-4H3ZM16 10l5 5m0-5-5 5',
    sound:'M3 9h4l5-4v14l-5-4H3ZM16 8q4 4 0 8m3-11q6 7 0 14',
    expand:'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',close:'M5 5l14 14M19 5 5 19',
    book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
    link:'m9 15 6-6M10 7l3-3a5 5 0 0 1 7 7l-3 3m-3 3-3 3a5 5 0 0 1-7-7l3-3',
    check:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM7 12l3 3 7-7',
    alert:'M12 3 2 21h20ZM12 9v5m0 3v.2',reset:'M3 10a9 9 0 1 1 2 8M3 4v6h6',
    step:'M5 5v14l11-7ZM19 5v14',pause:'M8 5v14m8-14v14',target:'M12 2v5m0 10v5M2 12h5m10 0h5M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0Z',
    coin:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v10',
    bolt:'M14 2 4 14h7l-1 8 10-13h-7Z',heart:'M12 21 3 12C-3 4 8 0 12 7c4-7 15-3 9 5Z',
    flag:'M5 21V4h14l-3 4 3 4H5',code:'m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
    gem:'M3 9 8 3h8l5 6-9 12ZM3 9h18m-9 12L9 9l3-6 3 6Z',
    github:'M9 22v-4c-4 1-4-2-6-3m12 7v-4c0-1-.3-2-1-2 4-.5 7-2 7-7 0-2-1-3-2-4l-.1-3c-2 0-3 1-4 2a14 14 0 0 0-6 0C8 3 7 2 5 2v3Q3 7 3 9c0 5 3 6 7 7-.7.3-1 1-1 2',
    plus:'M12 4v16M4 12h16',undo:'M3 11h12a5 5 0 0 1 0 10h-5M9 5l-6 6 6 6'
  };
  const icon=(name,c='')=>'<svg class="glyph '+c+'" viewBox="0 0 24 24" aria-hidden="true" fill="'+
    (['play','heart','bolt'].includes(name)?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
  document.querySelectorAll('[data-icon]').forEach(n=>n.outerHTML=icon(n.dataset.icon));
  const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const btn=(id,label,svg='',style='',tip='')=>'<button type="button" id="'+id+'" class="'+style+'"'+(tip?' title="'+tip+'" aria-label="'+tip+'"':'')+'>'+(svg?icon(svg):'')+label+'</button>';
  const click=(id,f)=>{$(id).onclick=f;};
  const display=landscape($('world')),reduce=matchMedia('(prefers-reduced-motion: reduce)');
  let id,p,s,mode='play',valid=false,reason='',structural='',history=[],input=[],edited=false;
  let tile='P',nodeIndex=0,waveIndex=0,hover=null,paused=false,speed=1,last=0,frame=0,acc=0;
  let commands=[],cursor=0,muted=true,context,timer,playOnly=payload.player;
  let projects={...payload.projects},traceFull=false;
  const fastName=()=>titles[id]?.[0]||'My project';
  // Files are exported explicitly. Keep legacy inbound links readable.
  function toast(message,ms=2700) {
    clearTimeout(timer);$('notice').textContent=message;$('notice').hidden=false;
    timer=setTimeout(()=>$('notice').hidden=true,ms);
  }
  function chime(freq=440,duration=.12) {
    if(muted||!context)return;
    const t=context.currentTime,o=context.createOscillator(),v=context.createGain();
    o.type='triangle';o.frequency.value=freq;v.gain.setValueAtTime(.065,t);
    v.gain.exponentialRampToValueAtTime(.0001,t+duration);
    o.connect(v);v.connect(context.destination);o.start(t);o.stop(t+duration);
  }
  function dialog(title,content) {
    $('dialogBody').innerHTML='<h2>'+esc(title)+'</h2>'+content;
    if(!$('dialog').open)$('dialog').showModal();
  }
  function check() {
    valid=false;reason='';structural='';
    try {
      const fresh=Lab.parse(Lab.encode(p));
      p=fresh;
      try {Lab.verify(p);valid=true;} catch(e){reason=e.message;}
    } catch(e){structural=reason=e.message;}
    $('check').innerHTML=valid?icon('check','ok')+'Winning replay verified':icon('alert','gold')+esc(reason);
    $('export').disabled=$('replay').disabled=!valid;
    $('play').disabled=!!structural;
    if($('reason')){$('reason').textContent=valid?'Winning replay verified':reason;$('reason').className=valid?'ok':'gold';} if($('test'))$('test').disabled=!!structural;
  }
  function setProject(k,src) {
    const game=Lab.qualify(src);
    id=k;p=game;history=[];edited=false;nodeIndex=waveIndex=0;
    tile=p.kind==='strategy'?'R':'P';
    if(!playOnly)$('projectName').querySelector('span').textContent=fastName();
    document.title=fastName()+' · Kairo Engine';
    $('screen').classList.toggle('narrative',p.kind==='story');
    $('projects').hidden=true;$('projectName').setAttribute('aria-expanded','false');
    check();switchMode('play');
  }
  function safeChange(f) {
    if(!edited&&!input.length)return f();
    dialog('Switch projects?','<p>Export any edits or replay you want to keep first. Switching will discard the current session.</p>'+
      btn('discard','Discard and switch','','line')+btn('keep','Keep this project','','bright'));
    click('discard',()=>{$('dialog').close();f();});click('keep',()=>$('dialog').close());
  }
  function switchMode(next) {
    if(next==='replay'&&!valid||next==='play'&&structural)return;
    mode=next;paused=mode==='replay';speed=1;cursor=0;hover=null;input=[];traceFull=false;acc=0;
    s=Lab.create(p);s.selected=0;commands=mode==='replay'?Array.from(Lab.steps(p)):[];
    $('notice').hidden=true;
    for(const key of ['play','edit','replay'])$(key).setAttribute('aria-pressed',String(key===mode));
    $('world').style.cursor=p.kind==='story'?'default':mode==='edit'?'crosshair':'pointer';
    $('panel').hidden=playOnly&&mode==='edit';
    panel();transport();refresh();draw(0);
  }
  function restart() {switchMode(mode);}
  function saveHistory() {
    history.push(JSON.stringify(p));if(history.length>70)history.shift();edited=true;
  }
  function editState() {
    check();s=Lab.create(p);s.selected=0;refresh();draw(0);
  }
  function update(f,again=false) {
    saveHistory();f();editState();if(again)panel(true);
  }
  function undo() {
    const last=history.pop();if(!last)return;
    // Intermediate brush strokes can temporarily disconnect a road.
    p=JSON.parse(last);editState();panel(true);
  }
  function draw(t) {display.render(p,s,mode==='edit',hover,t,reduce.matches);}
  function act(a) {
    if(s.ended||mode!=='play'||!Lab.act(p,s,a))return false;
    if(!traceFull) {
      Lab.record(input,a);
      if(input.length>Lab.bounds(p,0)||s.ticks>Lab.bounds(p,1))traceFull=true;
    }
    if(a[0]!=='tick')chime(440+s.ticks%4*65);
    if(s.ended){chime(s.won?880:136,.48);panel();transport();}
    refresh();return true;
  }
  function interact(c) {
    if(!c||mode==='replay'||p.kind==='story')return;
    const v=p.rows[c.y][c.x];
    if(mode==='edit') {
      if(v===tile)return;
      update(()=>{const r=p.rows[c.y];p.rows[c.y]=r.slice(0,c.x)+tile+r.slice(c.x+1);});
      if($('undo'))$('undo').disabled=false;
      return;
    }
    if(s.ended)return;
    if(p.kind==='defense') {
      if(v!=='P')return toast('Pick a yellow + pad to build a tower.');
      const t=s.towers.find(t=>!Lab.distance(t,c));
      if(t?.level===2)return toast('Tower at maximum level.');
      if(!act([t?'upgrade':'build',c.x,c.y]))return toast('You need '+(t?5:4)+' gold.');
      panel(true);
    } else {
      const unit=s.units.findIndex(u=>!Lab.distance(u,c));
      if(unit!==-1) {s.selected=unit;transport();panel(true);return;}
      if(!act([v==='R'?'gather':'move',s.selected,c.x,c.y]))return toast('Select open ground or a blue ore deposit.');
      paused=false;transport();panel(true);
    }
  }
  function startWave() {
    if(mode!=='play'||p.kind!=='defense'||s.ended||s.active)return;
    if(!s.towers.length&&s.gold>=4)toast('Build on a yellow + pad to stop the invaders.');
    if(act(['start'])) {paused=false;acc=0;panel(true);transport();}
  }
  function refresh() {
    const hud=(symbol,v,c)=>'<span>'+icon(symbol,c)+v+'</span>';
    $('hud').innerHTML=p.kind==='defense'?hud('coin',s.gold,'gold')+hud('heart',s.lives,'red')+
      hud('flag',Math.min(s.wave+(s.active?0:1),p.waves.length)+' / '+p.waves.length,'blue'):
      p.kind==='strategy'?hud('gem',s.stored+' / '+p.goal,'blue'):hud('flag',s.done.length+' / '+p.objectives.length,'ok');
    $('ending').hidden=!s.ended||mode==='replay';
    $('story').hidden=p.kind!=='story'||s.ended;
    if(!$('story').hidden) {
      const node=p.nodes.find(n=>n.id===s.node);
      $('story').innerHTML='<div class="kicker">'+esc(node.id)+'</div><h2>'+esc(node.line)+'</h2>'+node.choices.map((c,i)=>
        btn('choice'+i,(i+1)+'. '+esc(c.label),'','line')).join('');
      node.choices.forEach((c,i)=>{
        $('choice'+i).disabled=mode!=='play'||!Lab.available(p,s,i);
        click('choice'+i,()=>{act([i]);panel();transport();});
      });
    }
    if(!$('ending').hidden) {
      $('ending').innerHTML='<div class="kicker">'+(s.won?'Objective complete':'Run ended')+'</div><h2>'+
        (s.won?(p.kind==='defense'?'Pass defended':p.kind==='story'?'Story complete':'Ore delivered'):
         p.kind==='story'?'Another ending':'The gate fell')+'</h2>'+btn('again','Play again','reset','bright');
      click('again',restart);
    }
    if($('progress'))$('progress').textContent=p.kind==='defense'?s.defeated+' defeated':
      p.kind==='strategy'?s.stored+' of '+p.goal+' ore':s.done.length+' of '+p.objectives.length+' goals';
    if($('scrub')){$('scrub').value=cursor;$('atStep').textContent=cursor+' / '+commands.length;}
    if($('time'))$('time').textContent='Tick '+s.ticks;
    if($('wave')){$('wave').disabled=s.active||s.ended;$('wave').innerHTML=icon('play')+(s.active?'In progress':s.wave?'Next wave':'Start wave');}
    if($('undo'))$('undo').disabled=!history.length;
  }
  function transport() {
    const reset=btn('reset','','reset','','Restart'), pause=btn('pause','',paused?'play':'pause','',paused?'Resume':'Pause'),
          speedControl=btn('speed',speed+'×','','','Change speed');
    let html;
    if(mode==='edit')html='<div class="group">'+btn('undo','Undo','undo')+btn('sourceBtn','Source','code')+'</div>'+btn('test','Playtest','play','bright');
    else if(mode==='replay')html='<div class="group">'+reset+pause+btn('step','','step','','Step once')+speedControl+'</div><input type="range" id="scrub" min="0" max="'+commands.length+'" value="'+cursor+'" aria-label="Replay position"><span id="atStep" class="counter"></span>';
    else html='<div class="group">'+reset+(p.kind!=='story'?pause+'<span class="vline"></span>'+speedControl:'')+'</div>'+
      (p.kind==='defense'&&!s.ended?btn('wave','Start wave','play','bright'):
       p.kind==='strategy'&&!s.ended?'<div class="group">'+[0,1].map(i=>btn('worker'+i,'Worker '+(i+1),'',s.selected===i?'chosen':'line')).join('')+'</div>':
       '<span id="progress" class="counter"></span>');
    $('transport').innerHTML=html;
    const actions={reset:restart,pause:toggle,speed:()=>{speed=speed===1?2:speed===2?4:1;$('speed').textContent=speed+'×';},
      wave:startWave,undo,sourceBtn:sourceDialog,test:()=>switchMode('play'),step:()=>{paused=true;advance();transport();refresh();}};
    for(const [name,f] of Object.entries(actions))if($(name))click(name,f);
    if($('test'))$('test').disabled=!!structural;
    if($('scrub'))$('scrub').oninput=e=>seek(+e.target.value);
    for(let i=0;i<2;i++)if($('worker'+i))click('worker'+i,()=>{s.selected=i;transport();panel(true);});
    refresh();
  }
  function toggle() {
    if(mode==='edit'||mode==='play'&&(s.ended||p.kind==='story'))return;
    if(mode==='replay'&&cursor===commands.length)seek(0);
    paused=!paused;acc=0;transport();
  }
  function advance(quiet=false) {
    if(cursor>=commands.length)return;
    const step=commands[cursor++];
    Lab.act(p,s,step.a);
    if(!quiet) {
      if(cursor===commands.length){paused=true;transport();}
      refresh();panel(true);
    }
  }
  function seek(k) {
    paused=true;cursor=0;s=Lab.create(p);s.selected=0;
    while(cursor<k)advance(true);
    if($('pause')) {$('pause').innerHTML=icon('play');$('pause').title='Resume';$('pause').setAttribute('aria-label','Resume');}
    refresh();panel(true);draw(0);
  }
  function branch() {
    const list=[];
    for(const step of commands.slice(0,cursor))Lab.record(list,step.a);
    mode='play';paused=p.kind!=='story';input=list;acc=0;traceFull=false;
    $('play').setAttribute('aria-pressed','true');$('replay').setAttribute('aria-pressed','false');
    panel();transport();toast('Playing from step '+cursor+(paused?'. Resume when ready.':'.'));
  }
  function promote() {
    try {
      const candidate=Lab.qualify(Lab.encode(p,input));
      saveHistory();p=candidate;check();panel();toast('Your winning run is now the project replay.');
    } catch(e){toast(e.message);}
  }
  function tick(t) {
    const dt=Math.min(150,Math.max(0,t-last));last=t;
    if(!document.hidden&&!paused&&mode!=='edit') {
      const delay=p.kind==='story'?1150:p.kind==='strategy'?150:250;
      const running=mode==='replay'?cursor<commands.length:!s.ended&&(s.active||s.units?.some(u=>u.job!=='idle'));
      if(!running)acc=0;
      else {
        acc+=dt*speed;
        while(acc>=delay&&!paused) {
          acc-=delay;
          if(mode==='replay') {
            advance();
            // Native templates include idle wait ticks. Preserve these in the
            // scrubber but cross them immediately during live playback.
            if((s.ended||p.kind==='defense'&&!s.active)&&commands[cursor]?.a[0]==='tick') {
              while(commands[cursor]?.a[0]==='tick')advance(true);
              if(cursor===commands.length){paused=true;transport();}
              refresh();panel(true);
            }
          } else {
            const before=s.active,kills=s.defeated;
            if(!act(['tick',1]))break;
            if(s.defeated>kills)chime(720,.08);
            if(before&&!s.active||s.ended){transport();panel(true);break;}
          }
        }
      }
    }
    if(t-frame>32){draw(t);frame=t;}
    requestAnimationFrame(tick);
  }
  const mini=(symbol,c,label)=>'<div class="mini">'+icon(symbol,c)+label+'</div>';
  const item=(a,b,c,yes=false)=>'<div class="statrow '+(yes?'active':'')+'"><em>'+a+'</em><strong>'+b+'</strong><small>'+c+'</small></div>';
  const heading=(label,h,desc='')=>'<div><div class="kicker">'+label+'</div><h2>'+h+'</h2>'+(desc?'<p>'+desc+'</p>':'')+'</div>';
  const number=(field,label,n,a,b)=>'<label>'+label+'<input id="'+field+'" type="number" min="'+a+'" max="'+b+'" step="1" value="'+n+'"></label>';
  function panel(preserve=false) {
    const y=preserve?$('inner')?.scrollTop||0:0;
    let body='';
    if(mode==='edit')body=editor();
    else if(mode==='replay') {
      const a=commands[cursor-1],op=a?.a;
      body=heading('Replay inspector','Winning run','Play or scrub through the recorded solution. Take over at any step and try another approach.')+
        '<hr><div><h3>Current step</h3>'+item(a?'#'+a.order:'00',op?esc(p.kind==='story'?'Choice '+(op[0]+1):op.join(' ')):'Initial state',p.kind==='story'?esc(s.node):'Tick '+s.ticks,true)+
        mini('check','ok',s.won?'Objective complete':'Verified from start to finish')+'</div>'+
        (p.kind==='story'?objectives():p.kind==='defense'?waveList():'<div class="info">Delivered '+s.stored+' of '+p.goal+' ore</div>')+
        '<div class="bottom">'+btn('branch','Take over here','play','line')+'</div>';
    } else if(s.ended) {
      const can=Lab.perfect(p,s)&&!traceFull;
      body=heading('Run summary',s.won?'Objective complete':'Try another route',
        p.kind==='defense'?s.defeated+' enemies defeated. '+s.lives+' of '+p.lives+' lives left.':
        p.kind==='strategy'?s.stored+' ore deposited in '+s.ticks+' ticks.':s.done.length+' of '+p.objectives.length+' objectives complete.')+
        (!playOnly?'<hr><div><h3>Project replay</h3><p>'+(traceFull?'Run exceeds the native replay limit. Try a shorter route.':can?
        'Save this solution with your project. Anyone opening the game can replay your moves.':
        p.kind==='defense'?'A verified replay must finish every wave without losing a life.':'Complete every objective to record a winning replay.')+
        '</p></div>'+(can?btn('promote','Use this run','check','bright'):''):'')+btn('retry','Restart','reset','line');
    } else if(p.kind==='defense') {
      body=heading('Tower defense','Defend the gate','Build towers on the yellow <strong style="color:#ffdf5c">+</strong> pads. Stop the invaders before they reach the blue gate.')+
        '<div>'+mini('plus','gold','<span><strong>Build</strong> · 4 gold per tower</span>')+
        mini('bolt','blue','<span><strong>Upgrade</strong> · Tap a tower for 5 gold</span>')+
        mini('coin','gold','<span><strong>Earn</strong> · 2 gold per defeat</span>')+'</div><hr>'+waveList()+
        '<div class="bottom info" id="progress"></div>';
    } else if(p.kind==='strategy') {
      body=heading('Strategy','Supply the base','Deliver '+p.goal+' ore to the red-roofed base. Select a worker, then a blue deposit. Workers carry up to three ore per trip.')+
        '<div>'+mini('target','ok','Click open ground to move.')+mini('gem','blue','Each deposit contains six ore.')+'</div><hr>'+
        '<div><h3>Workers</h3>'+s.units.map((u,i)=>item('0'+(i+1),'Worker '+(i+1),i===s.selected?'Selected':'Ready',i===s.selected)).join('')+'</div>'+
        '<div class="bottom info">If the path is blocked, move the other worker out of the way.</div>';
    } else body=heading('Interactive fiction','Choose a path','Your choices open new routes. Complete the objectives and reach an ending.')+'<hr>'+objectives();
    $('panel').innerHTML='<div id="inner" class="inner">'+body+'</div>';$('inner').scrollTop=y;
    if(mode==='edit')bindEditor();
    if($('promote'))click('promote',promote);
    if($('retry'))click('retry',restart);
    if($('branch')){click('branch',branch);$('branch').disabled=s.ended;}
    if($('progress'))refresh();
  }
  function waveList(){
    const live=s.wave-(s.active?1:0);
    return '<div><div class="row"><h3>Waves</h3><small>Enemies · Health</small></div>'+p.waves.map((w,i)=>
      item(String(i+1).padStart(2,'0'),i<live?'Cleared':i===live?(s.active?'Active':'Up next'):'Wave '+(i+1),
        w.count+' × '+w.health+' HP',i===live)).join('')+'</div>';
  }
  function objectives() {
    return '<div><h3>Objectives</h3>'+p.objectives.map((o,i)=>
      item(String(i+1).padStart(2,'0'),esc(o.id),s.done.includes(o.id)?'Done':'Open',s.done.includes(o.id))).join('')+'</div>';
  }
  function editor() {
    let view='';
    if(p.kind!=='story') {
      const brushes=p.kind==='strategy'?['R Ore','U Worker','B Base','. Grass','# Rock']:['P Pad','= Road','S Entry','E Exit','. Grass','# Forest'];
      view='<div><h3>Paint the map</h3><div class="brushes">'+brushes.map(x=>
        '<button data-tile="'+x[0]+'" aria-pressed="'+(tile===x[0])+'">'+x.slice(2)+'</button>').join('')+
        '</div><p class="info">Pick a brush, then click a tile.</p></div>';
      if(p.kind==='defense') {
        waveIndex=Math.min(waveIndex,p.waves.length-1);
        const wave=p.waves[waveIndex];
        view+='<div class="row">'+number('gold','Gold',p.gold,0,200)+number('lives','Lives',p.lives,1,20)+'</div>'+
          '<label>Wave<select id="waveIndex">'+p.waves.map((_,i)=>'<option value="'+i+'" '+(i===waveIndex?'selected':'')+'>Wave '+(i+1)+'</option>').join('')+'</select></label>'+
          '<div class="row">'+number('count','Enemies',wave.count,1,60)+number('health','Health',wave.health,1,20)+number('interval','Interval',wave.interval,1,20)+'</div>';
      } else view+=number('goal','Ore target',p.goal,1,120);
    } else {
      nodeIndex=Math.min(nodeIndex,p.nodes.length-1);
      const node=p.nodes[nodeIndex];
      view='<label>Scene<select id="nodeIndex">'+p.nodes.map((n,i)=>'<option value="'+i+'" '+(nodeIndex===i?'selected':'')+'>'+esc(n.id)+'</option>').join('')+
        '</select></label><label>Line<input id="line" maxlength="54" value="'+esc(node.line)+'"></label>'+
        node.choices.map((c,i)=>'<label>Choice '+(i+1)+'<input id="label'+i+'" maxlength="24" value="'+esc(c.label)+'"></label>').join('')+
        '<span class="info">Use Source to change story branches, prerequisites and endings.</span>';
    }
    return view+'<hr><div><h3>Playability</h3><p id="reason" class="'+(valid?'ok':'gold')+'">'+esc(valid?'Winning replay verified':reason)+'</p>'+
      '<p class="info">After a rule change, play a perfect run and choose Use this run to replace the replay.</p></div>';
  }
  function bindEditor() {
    document.querySelectorAll('[data-tile]').forEach(b=>b.onclick=()=>{
      tile=b.dataset.tile;document.querySelectorAll('[data-tile]').forEach(t=>t.setAttribute('aria-pressed',String(tile===t.dataset.tile)));
    });
    if($('waveIndex'))$('waveIndex').onchange=e=>{waveIndex=+e.target.value;panel(true);};
    if($('nodeIndex'))$('nodeIndex').onchange=e=>{nodeIndex=+e.target.value;panel(true);};
    for(const k of ['gold','lives','goal','count','health','interval'])if($(k))$(k).onchange=e=>{
      const v=e.target;
      if(!v.value||!v.checkValidity()){toast('Use a whole number from '+v.min+' to '+v.max+'.');panel(true);return;}
      update(()=>{(k in p?p:p.waves[waveIndex])[k]=+v.value;});
    };
    if(p.kind==='story')for(const k of ['line','label0','label1'])if($(k))$(k).onchange=e=>{
      if(!/^[ -~]+$/.test(e.target.value)){toast('Use printable ASCII text.');panel(true);return;}
      update(()=>{
        const node=p.nodes[nodeIndex];
        if(k==='line')node.line=e.target.value;else node.choices[+k.at(-1)].label=e.target.value;
      });
    };
  }
  function sourceDialog() {
    dialog('Project source','<p>Edit the native .klab document. Apply updates to the map, story and recorded commands together.</p>'+
      '<textarea id="source" spellcheck="false" aria-label="Project source"></textarea><p id="error" class="gold" role="alert"></p>'+btn('apply','Apply changes','check','bright'));
    $('source').value=Lab.encode(p);
    click('apply',()=>{
      try {
        const candidate=Lab.parse($('source').value);
        if(candidate.kind!==p.kind)throw new Error('Use Open to change the game type.');
        saveHistory();p=candidate;check();$('dialog').close();switchMode('edit');
      } catch(e){$('error').textContent=e.message;}
    });
  }
  function download(name,bytes,mime) {
    const url=URL.createObjectURL(new Blob([bytes],{type:mime})),link=document.createElement('a');
    link.href=url;link.download=name;document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function exportDialog() {
    if(!valid)return;
    const doc=Lab.encode(p);Lab.qualify(doc);
    dialog('Export '+fastName(),'<p>Includes the verified solution. Your current play session stays here.</p>'+
      btn('html','Playable HTML','export','bright')+'<p>One self-contained game. Open it offline in a browser or put it on a static host.</p>'+
      btn('klab','Kairo project (.klab)','code','line')+'<p>Open this file in Web Lab or native KairoGameLab. This format covers defense, strategy and story projects.</p>');
    click('klab',()=>{download(id+'.klab',doc,'text/plain');$('dialog').close();});
    click('html',()=>{
      const data=btoa(JSON.stringify({player:true,projects:{[id]:doc}}));
      const bytes=Uint8Array.from(atob(payload.template),c=>c.charCodeAt(0));
      const game=new TextDecoder().decode(bytes).replace('@PAY'+'LOAD@',data);
      download(id+'.html',game,'text/html;charset=utf-8');$('dialog').close();
    });
  }
  click('projectName',()=>{
    const m=$('projects');m.hidden=!m.hidden;
    $('projectName').setAttribute('aria-expanded',String(!m.hidden));
    m.innerHTML=Object.keys(projects).map(k=>'<button data-key="'+k+'" class="'+(k===id?'ok':'')+'">'+esc(titles[k][0])+'<small>'+esc(titles[k][1])+'</small></button>').join('');
    m.querySelectorAll('button').forEach(b=>b.onclick=()=>{
      m.hidden=true;$('projectName').setAttribute('aria-expanded','false');
      const k=b.dataset.key;if(k!==id)safeChange(()=>setProject(k,projects[k]));
    });
  });
  document.addEventListener('click',e=>{if(!e.target.closest('.picker')){$('projects').hidden=true;$('projectName').setAttribute('aria-expanded','false');}});
  click('export',exportDialog);
  click('open',()=>$('file').click());
  $('file').onchange=async e=>{
    const f=e.target.files[0];e.target.value='';if(!f)return;
    try {
      if(f.size>16384||!f.name.toLowerCase().endsWith('.klab'))throw new Error('Choose a .klab file up to 16 KiB.');
      const src=await f.text();Lab.qualify(src);
      safeChange(()=>{projects.custom=src;setProject('custom',src);});
    } catch(e){dialog('Could not open project','<p>'+esc(e.message)+'</p><p>Your current project is unchanged.</p>');}
  };
  click('close',()=>$('dialog').close());
  function replayCheck() {
    dialog('Replay Check','<p>Cloudbreak Pass · Same tower orders, different enemies. Change the first wave and see when a winning strategy breaks. Your edits are untouched.</p>'+
      '<label for="healthTest">Enemy health &nbsp; <strong class="ok" id="testValue"></strong></label>'+
      '<input style="width:100%" type="range" id="healthTest" min="1" max="20" value="20">'+
      '<p id="comparison" aria-live="polite"></p>'+
      btn('getBase','Save baseline trace','down','line')+btn('getSample','Save trial trace','down','bright')+
      (p.kind==='defense'&&!structural?btn('getCurrent','Save current project trace','down','line'):'')+
      '<p>Traces include gameplay values. Compare them locally with the <a target="_blank" rel="noopener noreferrer" href="https://github.com/swayam8624/KairoGameEngine/tree/feature/web-lab-replay-preview/Tools/ReplayCheck">command-line tool and Godot example</a>.</p>'+
      '<h3>Studio pilot</h3><p>Test one repeatable scenario in your own environment. Use a synthetic example. GitHub issues are public. Leave out builds, logs and private details.</p>'+
      '<a target="_blank" rel="noopener noreferrer" href="https://github.com/swayam8624/KairoGameEngine/issues/new?title=Replay%20Check%20pilot%20inquiry">Request a pilot on GitHub</a>');
    const src=payload.projects.cloudbreak;
    const baseline=Lab.defenseTrace(src);
    const samples=text=>text.trim().split('\n').slice(1).map(line=>JSON.parse(line).state);
    const original=samples(baseline);
    let candidate;
    function update() {
      const trial=Lab.parse(src);
      const hp=Number($('healthTest').value);
      trial.waves[0].health=hp;
      candidate=Lab.defenseTrace(Lab.encode(trial));
      const after=samples(candidate);
      const first=after.findIndex((v,i)=>JSON.stringify(v)!==JSON.stringify(original[i]));
      const leak=after.findIndex(v=>v.lives<trial.lives);
      $('testValue').textContent='3 → '+hp;
      $('comparison').textContent=(first<0?'All recorded states match. ':'First state difference at tick '+first+'. ')+
        (leak<0?'No lives lost.':'First life lost at tick '+leak+'.')+
        ' Remaining lives '+after.at(-1).lives+' / '+trial.lives+'.';
    }
    $('healthTest').oninput=update;update();
    click('getBase',()=>download('baseline.jsonl',baseline,'application/x-ndjson'));
    click('getSample',()=>download('candidate.jsonl',candidate,'application/x-ndjson'));
    if($('getCurrent'))click('getCurrent',()=>download('project.jsonl',Lab.defenseTrace(Lab.encode(p)),'application/x-ndjson'));
  }
  click('pilot',replayCheck);
  click('guide',()=>dialog('Kairo Web Lab','<p>Pick a project by its title. Play it, edit a tile or a line, then watch its winning replay. You can take over mid-replay, win and save a new solution.</p>'+
    '<h3>Controls</h3><p>Click tiles or move with the arrow keys and press Enter. Space starts a wave or pauses playback. Use 1 and 2 for workers or choices. R restarts.</p>'+
    '<h3>What gets checked</h3><p>The browser runs the recorded commands against this map. One solution demonstrates a possible win. It doesn’t test every route or certify a native build.</p>'+
    '<h3>Save before you leave</h3><p>Edits live in this tab. Export a .klab file to reopen it, or choose HTML for an offline game.</p>'+
    '<a target="_blank" rel="noopener" href="https://github.com/swayam8624/KairoGameEngine">Native engine on GitHub</a>'));
  click('privacy',()=>{
    dialog('Project privacy','<h3>In this tab</h3><p>Web Lab reads the file you select into memory. The editor has no project upload, cloud save or analytics. Reloading can discard your work.</p>'+
      '<h3>On your device</h3><p>Exported projects and games include the winning moves and story. Trace files include game state. Your download folder may sync to another service.</p>'+
      '<h3>Outside this tab</h3><p>The host receives page requests. Older project links contain readable project data. Avoid sharing them. GitHub feedback is public. Use a reviewed offline copy for confidential work.</p>'+
      (valid?btn('localSave','Save project file','down','bright'):'<p>A winning replay is required to save a project.</p>'));
    if(valid)click('localSave',()=>download(id+'.klab',Lab.encode(p),'text/plain'));
  });
  click('sound',()=>{
    try {
      if(!context)context=new AudioContext();
      context.resume();muted=!muted;$('sound').innerHTML=icon(muted?'muted':'sound');
      $('sound').title=muted?'Enable sound':'Mute sound';$('sound').setAttribute('aria-label',$('sound').title);chime();
    } catch{toast('Sound is unavailable in this browser.');}
  });
  click('expand',()=>document.body.classList.toggle('large'));
  for(const k of ['play','replay','edit'])click(k,()=>{if(k!==mode)switchMode(k);});
  const point=e=>display.coords(e.clientX,e.clientY,p,s,mode==='play');
  $('world').onpointermove=e=>{hover=point(e);};
  $('world').onpointerleave=()=>{hover=null;};
  $('world').onclick=e=>{hover=point(e);interact(hover);};
  document.addEventListener('keydown',e=>{
    if($('dialog').open||e.ctrlKey||e.metaKey||e.altKey||/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;
    if(e.key==='Escape'){$('projects').hidden=true;$('projectName').setAttribute('aria-expanded','false');document.body.classList.remove('large');return;}
    if((e.key==='Enter'||e.code==='Space')&&e.target.closest('button,a'))return;
    if(e.code==='KeyR'&&mode!=='edit')restart();
    if(e.code==='Space'){e.preventDefault();if(mode==='play'&&p.kind==='defense'&&!s.active)startWave();else toggle();}
    if(['1','2'].includes(e.key)&&mode==='play') {
      const k=+e.key-1;
      if(p.kind==='story')$('choice'+k)?.click();else $('worker'+k)?.click();
    }
    if(p.kind==='story'||mode==='replay')return;
    const moves={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
    if(Object.hasOwn(moves,e.key)) {
      e.preventDefault();const [a,b]=moves[e.key];
      hover=hover?{x:Math.max(0,Math.min(p.w-1,hover.x+a)),y:Math.max(0,Math.min(p.h-1,hover.y+b))}:{x:0,y:0};
      $('world').focus({preventScroll:true});
      const names={'#':'Obstacle','.':'Ground','P':'Pad','S':'Entrance','E':'Gate','=':'Road','R':'Ore','B':'Base','U':'Worker spawn'};
      toast(names[p.rows[hover.y][hover.x]]+' · '+hover.x+', '+hover.y,1100);
    }
    if(e.key==='Enter'&&hover){e.preventDefault();interact(hover);}
  });
  document.addEventListener('visibilitychange',()=>{acc=0;last=performance.now();});
  if(playOnly) {
    for(const unique of ['open','export','privacy','edit','guide','pilot','projectName'])$(unique).hidden=true;
    const label=document.createElement('h2');
    label.textContent=titles[Object.keys(projects)[0]][0];
    document.querySelector('.picker').append(label);
    document.querySelector('.brand span').textContent='Player';
  }
  let initial=Object.keys(projects)[0],warning='';
  if(!playOnly&&location.hash) {
    try {
      if(location.hash.startsWith('#lab=')) {
        const data=location.hash.slice(5);
        try {window.history.replaceState(null,'',location.pathname+location.search);} catch { /* offline file restrictions */ }
        if(data.length>21846)throw new Error('Project is too large.');
        const src=atob(data.replaceAll('-','+').replaceAll('_','/'));
        Lab.qualify(src);projects.custom=src;initial='custom';
      } else if(Object.hasOwn(projects,location.hash.slice(1)))initial=location.hash.slice(1);
    } catch(e){warning='Invalid project link. '+e.message;}
  }
  setProject(initial,projects[initial]);
  if(!playOnly&&location.hash==='#replay-check')replayCheck();
  if(warning)toast(warning,5100);
  requestAnimationFrame(tick);
})();
