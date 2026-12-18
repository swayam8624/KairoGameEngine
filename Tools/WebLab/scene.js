// Hand-built pixel landscapes. Static terrain is cached at a fixed resolution.
// Integer projections keep pointer hit tests aligned when CSS scales the view.
function landscape(canvas) {
  const W=720,H=470,ctx=canvas.getContext('2d',{alpha:false});
  const layer=()=>{const a=document.createElement('canvas');a.width=W;a.height=H;return a;};
  const sky=layer(),terrain=layer();
  let g=ctx, seed=0, w,h,cx,cy,dx,dy, key=null, motion=true;
  const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  const pick=a=>a[Math.floor(rand()*a.length)];
  function rect(x,y,b,d,c) {g.fillStyle=c;g.fillRect(Math.round(x),Math.round(y),Math.round(b),Math.round(d));}
  function poly(points,c,stroke=null,lw=1) {
    g.beginPath();for(const [x,y] of points)g.lineTo(Math.round(x),Math.round(y));g.closePath();
    if(c){g.fillStyle=c;g.fill();}if(stroke){g.lineWidth=lw;g.strokeStyle=stroke;g.stroke();}
  }
  function line(x,y,b,d,color,width=1) {
    g.beginPath();g.moveTo(Math.round(x),Math.round(y));g.lineTo(Math.round(b),Math.round(d));
    g.strokeStyle=color;g.lineWidth=width;g.stroke();
  }
  function disk(x,y,r,color) {
    for(let j=-r;j<=r;j++) {const a=Math.floor(Math.sqrt(r*r-j*j));rect(x-a,y+j,a*2+1,1,color);}
  }
  function diamond(x,y,a,b,c,stroke=null,lw=1){poly([[x-a,y],[x,y-b],[x+a,y],[x,y+b]],c,stroke,lw);}
  function block(x,y,a,b,z,top,left,right) {
    poly([[x-a,y-z],[x,y+b-z],[x,y+b],[x-a,y]],left);
    poly([[x,y+b-z],[x+a,y-z],[x+a,y],[x,y+b]],right);
    diamond(x,y-z,a,b,top);
  }
  function glow(x,y,r,c) {
    const grad=g.createRadialGradient(x,y,0,x,y,r);grad.addColorStop(0,c);grad.addColorStop(1,'transparent');
    rect(x-r,y-r,r*2,r*2,grad);
  }
  function skybox(night) {
    seed=192;g=sky.getContext('2d');
    const ramp=g.createLinearGradient(0,0,0,H);
    (night?['#111b42','#363975','#d37388','#473768','#141d3a']:
      ['#378ad0','#92d8ea','#f9e7bb','#78bee2','#326eb3']).forEach((c,i)=>ramp.addColorStop([0,.3,.49,.54,1][i],c));
    rect(0,0,W,H,ramp);
    if(night)for(let i=0;i<240;i++)rect(rand()*W,rand()*225,1+rand(),1,'#fffbde');
    const sx=570,sy=109;
    glow(sx,sy,116,night?'#ffe4d454':'#ffdf8fc9');disk(sx,sy,39,night?'#fff1ce':'#fff9d2');
    for(let i=0;i<28;i++) {
      let x=rand()*850-130,y=rand()*178+26;
      const color=night?'#a783aa66':'#eaffffbc';
      for(let j=0;j<6;j++) {
        let hh=2+Math.floor(rand()*5)*2;
        rect(x+j*11,y-hh,12+rand()*26,hh,color);
      }
      rect(x-25,y,100+rand()*80,2,color);
      rect(x+rand()*70,y+6,10+rand()*65,1,color);
    }
    for(let j=0;j<3;j++) {
      const base=246+j*21;
      for(let i=-2;i<12;i++) {
        const x=i*79+rand()*24+j*36,peak=base-40-rand()*(j===0?94:62);
        const light=(night?['#98719c','#725b8c','#423f72']:['#a5c7db','#7faaca','#558fbb'])[j];
        const dark=(night?['#665686','#493c72','#2d325e']:['#7faacb','#6494bd','#447dac'])[j];
        for(let t=0;t<=base-peak;t+=3) {
          const mid=x+t*.16-4*Math.sin(t/7);
          rect(x-t*.87,peak+t,mid-x+t*.87+3,4,light);
          rect(mid,peak+t,x+t*.9-mid+2,4,dark);
          if(t<10 || (t<22&&rand()<.5))rect(x-t*.87,peak+t,t*.8+1,3,night?'#e1adbb':'#e1f7f5');
        }
      }
    }
    for(let i=0;i<900;i++) {
      const y=rand()*183+287, x=rand()*W;
      rect(x,y,rand()*21+2,1+rand(),Math.abs(x-sx)<rand()*85?'#ffe8bc7d':pick(['#d5fcff33','#204b8b29']));
    }
    for(let j=0;j<7;j++) {
      let x=pick([35,639,680,130])+rand()*44-18,y=270+rand()*164;
      const a=10+rand()*35;
      diamond(x,y,a+10,7,night?'#9f90b1':'#b4ebf4');block(x,y,a,7,12,'#418b80','#356381','#23466d');
      for(let i=0;i<6;i++) {
        const px=x+(rand()-.5)*a,hh=10+rand()*36;
        poly([[px-6,y-10],[px,y-10-hh],[px+7,y-10]],'#225665');
      }
    }
    if(night) {
      for(let i=0;i<140;i++) {
        const x=rand()*W,y=350+rand()*120,hh=24+rand()*105;
        rect(x-2,y-30,4,50,'#1a2741');
        for(let j=0;j<4;j++) {
          const b=8+j*4;
          poly([[x-b,y-hh*.62+j*15],[x,y-hh+j*14],[x+b,y-hh*.62+j*15]],j%2?'#162444':'#1d3050');
        }
      }
      // The lantern tower frames the branching narrative.
      poly([[100,338],[120,164],[144,164],[164,338]],'#1a2945');
      for(let y=160;y<339;y+=23)line(112,y,151,y+22,'#384769',3);
      rect(103,156,58,8,'#18273d');rect(111,124,42,32,'#1b2e4a');
      for(let j=0;j<3;j++)rect(114+j*13,129,9,22,'#ffe8a3');
      poly([[101,124],[132,106],[163,124]],'#1c2d44');rect(131,80,2,36,'#213352');
      glow(133,139,58,'#ffbe668c');
    }
    g=ctx;
  }
  function at(x,y) {return [cx+(x-y)*dx,cy+(x+y)*dy];}
  function coords(clientX,clientY,p,s,interactive) {
    const b=canvas.getBoundingClientRect(),a=((clientX-b.left)/b.width*W-cx)/dx,
          d=((clientY-b.top)/b.height*H-cy)/dy;
    // Hit-test sprites before the ground plane. Towers and workers extend
    // several cells above their footprints, especially on touch screens.
    if(interactive && p.kind!=='story') {
      const px=(clientX-b.left)*W/b.width,py=(clientY-b.top)*H/b.height;
      const points=p.kind==='defense'?Lab.cells(p,'P'):[...s.units,...Lab.cells(p,'R')];
      for(const c of points.sort((u,v)=>v.x+v.y-u.x-u.y)) {
        const [X,Y]=at(c.x,c.y);
        const raised=p.kind==='strategy'||s.towers.some(t=>!Lab.distance(c,t));
        if(Math.abs(px-X)<Math.min(16,dx*.76)&&py>=Y-(raised?43:19)&&py<=Y+7)return {x:c.x,y:c.y};
      }
    }
    const x=Math.round((a+d)/2),y=Math.round((d-a)/2);
    return x>=0&&y>=0&&x<w&&y<h?{x,y}:null;
  }
  function pine(x,y,tint) {
    const ht=(23+rand()*28)*dx/30, r=ht*.27;
    diamond(x-3,y,Math.max(4,r+3),r*.49,'#123c4966');
    rect(x-2,y-ht*.4,5,ht*.4,'#543046');rect(x-2,y-ht*.4,2,ht*.4,'#b26749');
    const palette=tint?['#1f6555','#34995c','#60c65e','#bae75f']:['#124659','#186763','#25956c','#65c371'];
    for(let j=0;j<3;j++) {
      const yy=y-ht*(.18+j*.19),a=r*(1.16-j*.24);
      for(let t=0;t<ht*.46;t+=2) {
        const b=Math.floor(a*t/(ht*.46))+1;
        rect(x-b,yy-ht*.46+t,b+1,2,palette[j+1]);
        rect(x,yy-ht*.46+t,b,2,palette[j]);
      }
      rect(x-a*.7,yy,3,2,palette[j]);rect(x+a*.39,yy,4,2,palette[j]);
    }
  }
  function cliff(x,y) {
    const depth=39+Math.floor(rand()*18);
    block(x,y+depth,dx+.4,dy+.3,depth,'#41665a','#49516d','#2d3858');
    for(const side of [-1,1]) {
      for(let j=0;j<dx;j+=4) {
        const u=y+dy-j*dy/dx,xx=x+side*j;
        const shade=pick(side<0?['#5e5b70','#696378','#55566c']:['#394763','#3e4869','#34405d']);
        rect(xx-2,u,4,depth-4,shade);
        rect(xx-2,u+11+rand()*12,4,rand()*14,'#1d2b483d');
        rect(xx-2,u,4,6+rand()*9,side<0?'#844f42':'#5c3942');
        rect(xx-2,u,4,4+rand()*5,side<0?'#40814e':'#22554e');
        if(rand()<.13)rect(xx-2,u,3,19+rand()*13,'#32855b');
      }
    }
  }
  function gate(x,y,exit) {
    const dark=exit?'#215d85':'#812f44',light=exit?'#80f9ee':'#ffb048',edge=exit?'#3fe3de':'#ff5658';
    block(x,y+1,dx*.74,dy*.75,5,'#415468','#64718b','#2a3655');
    for(const t of [-1,1]) {
      const px=x+t*dx*.39,py=y+t*dy*.31;
      block(px,py,6,3,22,'#d9dbb6','#7488a1','#465172');
      rect(px-2,py-18,3,13,edge);block(px,py-19,8,4,5,light,dark,edge);
    }
    line(x-dx*.39,y-25-dy*.31,x+dx*.39,y-25+dy*.31,dark,6);
    line(x-dx*.39,y-28-dy*.31,x+dx*.39,y-28+dy*.31,light,2);
    glow(x,y-12,25,edge+'98');diamond(x,y-14,5,9,light);
    rect(x-1,y-42,2,16,'#342d48');
    poly([[x,y-43],[x+16,y-39],[x,y-34]],edge);
  }
  function terrainFor(p,editor) {
    seed=541;key=[p.kind,editor,...(p.rows||[])].join('|');
    skybox(p.kind==='story');
    if(p.kind==='story')return;
    w=p.w;h=p.h;
    dx=Math.min(50,Math.floor(646/(w+h)));dy=Math.floor(dx*.49);
    cx=W/2-(w-h)*dx/2;cy=232-(w+h-2)*dy/2;
    g=terrain.getContext('2d');g.clearRect(0,0,W,H);
    for(let sum=0;sum<w+h-1;sum++)for(let y=0;y<h;y++) {
      const x=sum-y;if(x<0||x>=w)continue;
      const [a,b]=at(x,y);
      if(x===w-1||y===h-1)cliff(a,b);
    }
    for(let sum=0;sum<w+h-1;sum++)for(let y=0;y<h;y++) {
      const x=sum-y;if(x<0||x>=w)continue;
      const [a,b]=at(x,y),tile=p.rows[y][x],road='S=E'.includes(tile);
      const grass=pick(['#83c75b','#91ce5e','#87c75e','#93d465','#79bf58']);
      diamond(a,b,dx+.75,dy+.65,road?'#c88d58':grass,editor?'#355a5666':null);
      if(road) {
        diamond(a,b,dx-.6,dy-.5,pick(['#f1c77f','#f7ce87','#ffda91']));
        for(let j=0;j<9;j++) {
          const u=rand()-.5,v=rand()-.5;
          rect(a+(u-v)*dx*.8,b+(u+v)*dy*.8,1+rand()*5,2,pick(['#e5b171','#fff0b0']));
        }
      } else {
        for(let j=0;j<16;j++) {
          const u=rand()-.5,v=rand()-.5;
          rect(a+(u-v)*dx*.93,b+(u+v)*dy*.93,1+rand()*3,1+rand()*2,pick(['#a6df65','#bde76f','#549e52','#6fb94e']));
        }
        if(tile==='.'&&rand()<.38)for(let j=0;j<4;j++) {
          const px=a+rand()*dx-dx*.5,py=b+rand()*dy-dy*.5;
          rect(px,py-3,1,4,'#3c7941');rect(px-1,py-3,3,2,pick(['#fffdc1','#ffbf48','#fffce4']));
        }
      }
    }
    for(let sum=0;sum<w+h-1;sum++)for(let y=0;y<h;y++) {
      const x=sum-y;if(x<0||x>=w)continue;
      const [a,b]=at(x,y),tile=p.rows[y][x];
      if(tile==='#') {
        if(rand()<.25) {
          for(let j=0;j<3;j++)block(a+(rand()-.5)*dx,b+(rand()-.5)*dy,dx*.34,dy*.36,4+rand()*12,'#a7b9af','#798b92','#505e76');
        } else {
          pine(a-dx*.25,b-1,rand()<.25);
          if(rand()<.72)pine(a+dx*.25,b+3,rand()<.36);
        }
      } else if(tile==='P') {
        block(a,b+1,dx*.78,dy*.77,4,'#e9deb3','#9e8267','#524c55');
        diamond(a,b-4,dx*.57,dy*.55,'#886852');
      } else if('SE'.includes(tile))gate(a,b,tile==='E');
      else if(tile==='B') {
        block(a,b,dx*.7,dy*.7,16,'#eaf0bd','#e8c489','#b17454');
        rect(a-4,b-5,9,9,'#513649');
        block(a,b-17,dx*.8,dy*.8,6,'#f47051','#c5473d','#a02e43');
        block(a,b-23,dx*.53,dy*.55,5,'#ff9d61','#db6346','#b23543');
        rect(a-1,b-46,2,18,'#502f47');rect(a,b-46,14,8,'#fff1a4');
      }
    }
    g=ctx;
  }
  function tower(x,y,lv) {
    const a=dx*.55,b=dy*.56;
    block(x,y-4,a,b,6,'#5d7890','#364266','#232b50');
    block(x,y-10,a*.71,b*.72,14,'#ddecdb','#96afbd','#506283');
    block(x,y-22,a,b,5,'#c4e8f6','#466c99','#364975');
    block(x,y-27,a*.72,b*.8,4,'#365879','#26436e','#122948');
    const c=lv===2?'#ffcb46':'#44eeff';
    glow(x,y-36,19,c+'b3');diamond(x,y-37,6,10,c);diamond(x-1,y-39,2,5,'#f6fff1');
    for(let i=0;i<lv;i++)rect(x-4+6*i,y-17,3,6,c);
  }
  function render(p,s,editor,hover,time,reduce) {
    if([p.kind,editor,...(p.rows||[])].join('|')!==key)terrainFor(p,editor);
    motion=!reduce;const t=motion?time/1000:0;
    g.drawImage(sky,0,0);
    for(let i=0;i<8;i++) {
      let x=(t*9+47+i*138)%770-25,y=67+i%4*26+Math.sin(t+i)*4;
      let q=Math.sin(t*5+i)*2;
      line(x-4,y-q,x,y+2,'#365171',1.5);line(x,y+2,x+4,y-q,'#365171',1.5);
    }
    if(p.kind==='story')return;
    g.drawImage(terrain,0,0);
    if(hover&&hover.x>=0&&hover.y>=0&&hover.x<w&&hover.y<h) {
      const [x,y]=at(hover.x,hover.y);
      if(!editor&&p.rows[hover.y][hover.x]==='P')
        for(const c of p.path)if(Lab.distance(c,hover)<=2)diamond(...at(c.x,c.y),dx,dy,'#feff9477','#fff8cc');
      diamond(x,y,dx,dy,'#faffbd55','#fffbd0',2);
    }
    if(p.kind==='defense') {
      for(const c of Lab.cells(p,'P')) {
        const [x,y]=at(c.x,c.y),built=s.towers.find(b=>!Lab.distance(b,c));
        if(built)tower(x,y,built.level);
        else {
          const v=y-6+Math.sin(t*3+c.x)*1.5;
          disk(x,v,11,'#342e3d');disk(x,v-1,9,'#ffdf5c');rect(x-5,v-3,11,4,'#463543');rect(x-1,v-7,3,12,'#463543');
        }
      }
      for(const e of s.enemies) {
        const a=p.path[e.index], [x,y]=at(a.x,a.y);
        diamond(x,y,10,5,'#923c4888');block(x,y,9,5,10,'#ff8677','#d63555','#8e254b');
        rect(x-6,y-7,11,4,'#471b41');rect(x-4,y-6,2,2,'#ffff8a');rect(x+1,y-6,2,2,'#ffff8a');
        rect(x-8,y-21,17,3,'#411c39');rect(x-8,y-21,17*e.hp/p.waves[s.wave-1].health,2,'#f76558');
      }
      if(s.active)for(const [a,b] of s.shots) {
        const [x,y]=at(a.x,a.y),[x2,y2]=at(b.x,b.y);
        line(x,y-36,x2,y2-6,'#37caff9e',5);line(x,y-36,x2,y2-6,'#f6ffed',2);
        disk(x2,y2-6,4,'#ffffad');
      }
    } else {
      for(const c of Lab.cells(p,'R')) {
        const [x,y]=at(c.x,c.y);const left=s.stock[c.y*p.w+c.x];
        diamond(x,y,15,8,'#646a75');
        if(left)for(let i=0;i<3;i++) {
          const a=x+(i-1)*7,b=y-(i===1?18:10);
          diamond(a,b,6,12,'#1368ac');diamond(a-2,b-1,4,10,'#42deec');diamond(a-2,b-4,2,6,'#cbfff1');
        }
        rect(x-12,y+6,24,5,'#243049');rect(x-11,y+7,22*left/6,3,'#44eeff');
      }
      for(const [i,u] of s.units.entries()) {
        const [x,y]=at(u.x,u.y),c=i?'#ffbc39':'#64d5ff';
        if(i===s.selected)diamond(x,y,dx*.75,dy*.75,'#edfe9777','#f6ffae',2);
        block(x,y,8,4,12,c,'#42658f','#273d56');block(x,y-10,10,5,9,c,'#fff4de','#c8c4b6');
        rect(x-6,y-14,13,4,'#243452');rect(x-5,y-13,3,2,c);rect(x+2,y-13,3,2,c);
        rect(x-7,y-37,15,13,'#192337');g.font='bold 11px monospace';g.fillStyle=c;g.fillText(i+1,x-3,y-27);
        for(let j=0;j<u.cargo;j++)rect(x-6+5*j,y+5,4,4,'#26eeff');
      }
    }
    if(!editor&&motion)for(let i=0;i<20;i++) {
      const x=(120+i*109+t*4)%680+20,y=105+(i*37)%279+Math.sin(t*2+i)*8;
      rect(x,y,2,2,'#fffcacbb');
    }
  }
  return {render,coords};
}
