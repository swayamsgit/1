(()=>{
const q=new URLSearchParams(location.search),FORCE_P=q.has('p')?+q.get('p'):null,FORCE_T=q.has('t')?+q.get('t'):null;
const V=document.getElementById('vox'),Gc=document.getElementById('glow'),vc=V.getContext('2d'),gc=Gc.getContext('2d');
const one=document.getElementById('one'),scenes=['s0','s1','cols','s2'].map(i=>document.getElementById(i));
const N=44;let W,H,DPR=1;
function size(){W=innerWidth;H=innerHeight;V.width=W;V.height=H;Gc.width=W>>1;Gc.height=H>>1}
size();addEventListener('resize',()=>{size();if(FORCE_T!=null)frame(0)});
let mx=.5,my=.5,tmx=.5,tmy=.5;addEventListener('pointermove',e=>{tmx=e.clientX/W;tmy=e.clientY/H});
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),sm=x=>x*x*(3-2*x),mix=(a,b,t)=>a+(b-a)*t;
const win=(p,a,b,c,d)=>sm(clamp((p-a)/(b-a)))*(1-sm(clamp((p-c)/(d-c))));
const cols=[2,3,4,4,6,7,9];
const bars=document.getElementById('colbars');cols.forEach((h,k)=>{const d=document.createElement('div');d.className='c'+(k>=5?' w':'');bars.appendChild(d)});
const logRows=[["08:02","plan 7 steps, 4 specialists"],["08:03","read submittals.csv (36 rows)"],["08:04","S-14 late 11d, float 3d"],["08:04","delivery_risk ranked 5 items"],["08:05","draft email to Voltline"],["08:05","HOLD awaiting approval"],["+1d","chase sent, key k-0412"],["+3d","reply M-002 logged"],["+7d","log updated, cites M-002"],["+7d","5 findings, 1 needs_human"]];
const logEl=document.getElementById('log');let shown=-1;
function updLog(t){const n=Math.min(logRows.length,Math.floor(t*1.4)%(logRows.length+4));if(n===shown)return;shown=n;logEl.innerHTML=logRows.slice(Math.max(0,n-6),n).map(r=>'<div><span class="t">'+r[0]+'</span>&nbsp; '+(r[1].startsWith('HOLD')?'<span class="hold">'+r[1]+'</span>':r[1])+'</div>').join('')}
function field(i,j,t,mode,p){ // returns height
 const x=i-N/2,y=j-N/2,d=Math.hypot(x,y)/(N/2);
 const n=Math.sin(x*.42+t*.9)*Math.cos(y*.36-t*.7)+Math.sin((x+y)*.25+t*.6)*.8+Math.cos(x*.2-y*.5+t*.5)*.6;
 let h=Math.max(0,(n+1.9)*2.5)*(1-d*d);
 // cursor bump
 const cx=(mx-.5)*N*1.1,cy=(my-.5)*N*1.1,dc=Math.hypot(x-cx,y-cy);h+=Math.max(0,6-dc*.55)*1.2;
 // column mode: 7 towers
 const k=Math.floor((x+N/2-4)/5.2);let ch=0;if(k>=0&&k<7&&((x+N/2-4)%5.2)<4.4&&Math.abs(y)<4)ch=cols[k]*2.3*sm(clamp((p-.28)*4-k*.08));
 return mix(h,ch,mode)}
function draw(t,p){
 vc.clearRect(0,0,W,H);
 const mode=win(p,.30,.40,.64,.74); // columns state
 const calm=sm(clamp((p-.72)/.2)); // fade to calm
 let b=(t*.12+p*1.4)%(Math.PI*2);if(b>Math.PI)b-=Math.PI*2;const yaw=b*(1-mode)+.12*mode,cs=Math.cos(yaw),sn=Math.sin(yaw);
 const S=Math.min(W,H*1.5)/ (N*1.05)*mix(.74,.72,mode)*mix(1,1.15,sm(clamp(p/.3)));
 const cxp=W*mix(.66,.5,mode),cyp=H*mix(.5,.62,mode);
 const cells=[];
 for(let i=0;i<N;i++)for(let j=0;j<N;j++){const x=i-N/2,y=j-N/2;if(Math.hypot(x,y)>N/2&&mode<.5)continue;
  let h=field(i,j,t,mode,p);if(h<.6)continue;h=Math.round(h);
  const rx=x*cs-y*sn,ry=x*sn+y*cs;cells.push([rx,ry,h,(i*131+j*71)%100/100])}
 cells.sort((a,b)=>a[1]-b[1]);
 const tilt=.5+.08*mode;
 for(const [rx,ry,h,q] of cells){
  const X=cxp+rx*S*1.0,Y=cyp+ry*S*tilt;const top=Y-h*S*.62;
  const lit=clamp(.28+h/14+q*.2);const hot=q>.985||(mode>.5&&h>9*2.2);
  const col=a=>hot?`rgb(${215+a*35|0},${220+a*30|0},255)`:`rgb(${(20+lit*75*a+q*40*a)|0},${(18+lit*45*a)|0},${(140+lit*115*a)|0})`;
  const s=S*.5;
  vc.fillStyle=col(1);vc.beginPath();vc.moveTo(X,top-s*tilt);vc.lineTo(X+s,top);vc.lineTo(X,top+s*tilt);vc.lineTo(X-s,top);vc.fill();
  vc.fillStyle=col(.5);vc.beginPath();vc.moveTo(X-s,top);vc.lineTo(X,top+s*tilt);vc.lineTo(X,Y+s*tilt);vc.lineTo(X-s,Y);vc.fill();
  vc.fillStyle=col(.28);vc.beginPath();vc.moveTo(X+s,top);vc.lineTo(X,top+s*tilt);vc.lineTo(X,Y+s*tilt);vc.lineTo(X+s,Y);vc.fill();
 }
 gc.clearRect(0,0,W>>1,H>>1);gc.drawImage(V,0,0,W>>1,H>>1);
 // blur between states
 const blur=Math.max(win(p,.18,.26,.28,.36)*14,calm*18,win(p,.60,.66,.70,.76)*10);
 V.style.filter=blur>.3?`blur(${blur}px)`:'none';
 V.style.opacity=mix(1,.55,calm);
 // giant 1
 const s1=p<.3?mix(1,5.2,sm(p/.3)):mix(5.2,9,sm(clamp((p-.3)/.2)));
 const o1=p<.3?1:1-sm(clamp((p-.28)/.12));
 const tx=mix(W*.2,W*.1,sm(clamp(p/.3))),ty=mix(H*.08,-H*.5,sm(clamp(p/.3)));
 one.style.transform=`translate(${tx}px,${ty}px) rotate(${-6+p*10}deg) scale(${s1})`;
 one.style.opacity=o1;one.style.filter=`blur(${win(p,.2,.3,.3,.4)*10}px) drop-shadow(0 0 40px rgba(80,80,255,.6))`;
 // scenes
 const ops=[win(p,-.1,0,.12,.24),win(p,.04,.12,.30,.42),win(p,.40,.5,.66,.74),win(p,.72,.82,1.1,1.2)];
 scenes.forEach((el,i)=>{el.style.opacity=ops[i];el.style.transform=(i==3?'translate(-50%,-50%) ':'')+`translateY(${(1-ops[i])*24}px)`;el.style.filter=ops[i]<.99?`blur(${(1-ops[i])*8}px)`:'none';el.style.pointerEvents=ops[i]>.5?'auto':'none'});
 document.querySelectorAll('#colbars .c').forEach((c,k)=>c.style.height=(cols[k]*10*sm(clamp((p-.4)*4-k*.05))+4)+'px');
 document.querySelectorAll('#dots i').forEach((d,i)=>d.className=(Math.min(3,Math.floor(p*4.2))==i)?'on':'');
 document.getElementById('cap').style.opacity=1-clamp(p*8);
}
const trk=document.getElementById('track');function prog(){return FORCE_P!=null?FORCE_P:clamp(scrollY/(trk.offsetHeight-innerHeight))}
let ps=0;
function frame(ts){const t=FORCE_T!=null?FORCE_T:ts/1000;mx+=(tmx-mx)*.08;my+=(tmy-my)*.08;ps+=(prog()-ps)*(FORCE_P!=null?1:.12);updLog(t);draw(t,ps);if(FORCE_T==null)requestAnimationFrame(frame)}
if(FORCE_T!=null){ps=prog();frame(0);setTimeout(()=>frame(0),50)}else requestAnimationFrame(frame);
})();
