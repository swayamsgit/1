/* v3: live demo, timeline scrubber, provider switcher */
(()=>{
const Q=new URLSearchParams(location.search);
const $=id=>document.getElementById(id);
const SPECS=["Submittal chasing","Spec compliance","Bid leveling","Delivery risk"];
const PLAN=["Break the job into 4 workstreams","Read submittals.csv, specs/, bids/, schedule.csv","Run the four specialists, every claim cited","Hold irreversible actions for a human"];
const SCRIPT=[
[0,"pl",0],[.5,"pl",1],[1,"pl",2],[1.5,"pl",3],[2,"st","Running"],
[2.1,"lg","08:02","read submittals.csv — 36 rows, 4 late"],
[2.9,"lg","08:03","S-14 late 11d, float 3d — critical path","submittals.csv#S-14"],
[3.7,"pd",0],[3.8,"pw",1],
[4.0,"lg","08:05","spec: DS-221 vs spec 26 05 13 — 1 deviation, quoted verbatim","specs/26-05-13.pdf#p.4"],
[4.9,"pd",1],[5.0,"pw",2],
[5.2,"lg","08:08","bids leveled: 3 bidders, 2 hidden exclusions surfaced","bids/voltline.pdf#p.2"],
[6.1,"pd",2],[6.2,"pw",3],
[6.4,"lg","08:10","delivery risk: AHU-2 need-by minus approval minus fab = -4d","schedule.csv#AHU-2"],
[7.2,"pd",3],
[7.4,"lg","08:11","draft email to Voltline (known contact)"],
[8.0,"lg","08:11","HOLD — send_email queued, awaiting approval",null,"hold"],
[8.1,"st","Awaiting approval"],[8.2,"gate"]];
const AFTER_OK=[
[.2,"lg","08:12","approved by human — send_email executed",null,"ok"],
[.9,"lg","08:12","idempotency key k-0412 recorded"],
[1.6,"lg","+3d","reply M-002 logged, cited to S-14","mailbox#M-002"],
[2.4,"lg","+7d","5 findings reported, 1 flagged needs_human"],
[3.0,"st","Complete"],[3.1,"out","run complete — 14 logged actions, every one checkable."]];
const AFTER_NO=[
[.2,"lg","08:12","rejected by human — draft discarded",null,"ok"],
[.9,"lg","08:12","decision logged to audit trail"],
[1.8,"st","Complete"],[1.9,"out","run complete — nothing was sent. the log shows why."]];
const goal=$("goal"),go=$("go"),stage=$("dstage"),plan=$("plan"),dlog=$("dlog"),
gate=$("dgate"),dok=$("dok"),dno=$("dno"),dres=$("dres"),dout=$("dout"),dnet=$("dnet");
let timers=[],act=0,raf=null,mode=-1; // mode: active specialist for net canvas
function clr(){timers.forEach(clearTimeout);timers=[]}
function later(fn,s){timers.push(setTimeout(fn,s*1000))}
function setStage(t,c){stage.textContent=t;stage.className="stagechip "+(c||"")}
function planReset(){plan.innerHTML=PLAN.map(p=>'<div class="pl"><i></i><span>'+p+'</span></div>').join("")}
function pl(k,cls){const el=plan.children[k];if(el)el.className="pl "+cls}
function log(t,m,ref,cls){const d=document.createElement("div");d.innerHTML='<span class="t">'+t+'</span> '+ (cls?'<span class="'+cls+'">'+m+'</span>':m)+(ref?' <span class="t">'+ref+'</span>':'');dlog.appendChild(d);while(dlog.children.length>9)dlog.removeChild(dlog.firstChild)}
function reset(){
 clr();if(raf)cancelAnimationFrame(raf),raf=null;mode=-1;
 planReset();dlog.innerHTML="";dres.textContent="";dout.textContent="";
 gate.classList.remove("live");dok.disabled=dno.disabled=false;dok.style.opacity=dno.style.opacity=1;
 setStage("Planning","");net(0,true);
}
function run(){
 reset();go.disabled=true;go.style.opacity=.5;
 SCRIPT.forEach(ev=>later(()=>step(ev),ev[0]));
}
function step(ev){
 const[k,a,b,c,d]=ev;
 if(k==="pl"){pl(a,"on")}
 else if(k==="st")setStage(a,b==="Awaiting approval"?"hold":b==="Complete"?"done":"")
 else if(k==="lg")log(a,b,c,d)
 else if(k==="pw"){mode=a;window.dispatchEvent(new CustomEvent("spec",{detail:a}))}
 else if(k==="pd"){pl(a,"done");window.dispatchEvent(new CustomEvent("spec",{detail:-1}))}
 else if(k==="gate"){gate.classList.add("live");gate.scrollIntoView({behavior:"smooth",block:"nearest"})}
}
function finish(ok){
 gate.classList.remove("live");dok.disabled=dno.disabled=true;dok.style.opacity=dno.style.opacity=.4;
 dres.textContent=ok?"approved — executing send_email":"rejected — discarding draft";
 const seq=ok?AFTER_OK:AFTER_NO;
 seq.forEach(ev=>later(()=>{
  if(ev[1]==="lg")log(ev[2],ev[3],ev[4],ev[5]);
  else if(ev[1]==="st")setStage(ev[2],"done");
  else if(ev[1]==="out"){dout.textContent=ev[2];go.disabled=false;go.style.opacity=1;go.textContent="Run again"}
 },ev[0]+ .2));
}
dok.addEventListener("click",()=>finish(true));
dno.addEventListener("click",()=>finish(false));
go.addEventListener("click",()=>{go.textContent="Running";run()});
goal.addEventListener("keydown",e=>{if(e.key==="Enter"){go.textContent="Running";run()}});
/* specialist network canvas */
const NC=dnet.getContext("2d");const NLAB=["Submittals","Specs","Bids","Delivery"];
function netSize(){const w=dnet.clientWidth||400;dnet.width=w*2;dnet.height=300;NC.setTransform(2,0,0,2,0,0);return w}
let NW=0;
function net(t,once){
 if(!NW)NW=netSize();
 const w=NW,h=150;NC.clearRect(0,0,w,h);
 const hub={x:w/2,y:118};
 for(let k=0;k<4;k++){
  const x=w*(k+.5)/4,y=48;
  NC.strokeStyle=k===mode?"rgba(159,168,255,.9)":"rgba(107,92,255,.35)";NC.lineWidth=k===mode?1.6:1;
  NC.beginPath();NC.moveTo(hub.x,hub.y);NC.lineTo(x,y);NC.stroke();
 }
 // pulses
 if(mode>=0){const x=w*(mode+.5)/4;const u=(t*.9)%1;
  const px=hub.x+(x-hub.x)*u,py=hub.y+(48-hub.y)*u;
  NC.fillStyle="#fff";NC.beginPath();NC.arc(px,py,3,0,7);NC.fill();
 }
 for(let k=0;k<4;k++){
  const x=w*(k+.5)/4,y=48,on=k===mode;
  const r=on?9+Math.sin(t*5)*2:7;
  NC.fillStyle=on?"#9fa8ff":"#2a2cd8";
  NC.beginPath();NC.arc(x,y,r,0,7);NC.fill();
  if(on){NC.strokeStyle="rgba(159,168,255,.5)";NC.beginPath();NC.arc(x,y,r+5+((t*14)%10),0,7);NC.stroke()}
  NC.fillStyle=on?"#fff":"#8f95c8";NC.font="500 10px SG,sans-serif";NC.textAlign="center";
  NC.fillText(NLAB[k],x,y-16);
 }
 NC.fillStyle="#fff";NC.beginPath();NC.arc(hub.x,hub.y,10,0,7);NC.fill();
 NC.fillStyle="#8f95c8";NC.font="500 10px SG,sans-serif";NC.fillText("conductor",hub.x,hub.y+24);
 if(!once)raf=requestAnimationFrame(ts=>net(ts/1000));
}
addEventListener("resize",()=>{NW=netSize();if(!raf)net(0,true)});
/* deterministic preview states */
function snapAll(seq){seq.forEach(ev=>{if(ev[1]==="lg")log(ev[2],ev[3],ev[4],ev[5]);else if(ev[1]==="st")setStage(ev[2],"done");else if(ev[1]==="out"){dout.textContent=ev[2];go.textContent="Run again"}})}
function snap(n){
 reset();planReset();
 if(n>=0){PLAN.forEach((_,k)=>pl(k,k===0?"on":""));log("08:02","read submittals.csv — 36 rows, 4 late");log("08:03","S-14 late 11d, float 3d — critical path","submittals.csv#S-14");mode=0}
 if(n>=1){PLAN.forEach((_,k)=>pl(k,k<2?"done":k===2?"on":""));setStage("Running","");
  log("08:05","spec: DS-221 vs spec 26 05 13 — 1 deviation, quoted verbatim","specs/26-05-13.pdf#p.4");
  log("08:08","bids leveled: 3 bidders, 2 hidden exclusions surfaced","bids/voltline.pdf#p.2");mode=2}
 if(n>=2){PLAN.forEach((_,k)=>pl(k,"done"));
  log("08:10","delivery risk: AHU-2 need-by minus approval minus fab = -4d","schedule.csv#AHU-2");
  log("08:11","draft email to Voltline (known contact)");
  log("08:11","HOLD — send_email queued, awaiting approval",null,"hold");
  setStage("Awaiting approval","hold");gate.classList.add("live");mode=-1}
 if(n>=3){gate.classList.remove("live");dok.disabled=dno.disabled=true;dok.style.opacity=dno.style.opacity=.4;
  dres.textContent="approved — executing send_email";snapAll(AFTER_OK)}
 net(0,true);
}
/* timeline scrubber */
const TL=[["Day 0, 08:02","job received: chase late submittals, Riverside Tower"],["Day 0, 08:02","plan written — 7 steps, 4 specialists"],["Day 0, 08:03","read submittals.csv — 36 rows"],["Day 0, 08:04","S-14 late 11d, float 3d — submittals.csv#S-14"],["Day 0, 08:05","spec check DS-221 — 1 deviation, quoted"],["Day 0, 08:08","bid leveling — 2 hidden exclusions surfaced"],["Day 0, 08:10","delivery risk ranked — AHU-2 at -4d"],["Day 0, 08:11","draft chase email to Voltline"],["Day 0, 08:11","HOLD — send_email queued for approval","hold"],["Day 0, 08:40","approved by human — executed, key k-0412"],["Day 1, 09:15","no reply — follow-up drafted, held, approved"],["Day 2, 14:02","Voltline acknowledges, promises date"],["Day 3, 10:44","reply M-002 received, logged, cited to S-14"],["Day 3, 10:45","S-14 status updated in log"],["Day 4, 09:00","spec deviation sent for human review — confidence 0.52"],["Day 4, 16:20","human ruled: deviation acceptable, noted"],["Day 5, 11:12","second late submittal S-22 chased, approved"],["Day 5, 11:12","executed, key k-0451"],["Day 6, 15:30","S-22 reply logged, resubmittal date confirmed"],["Day 7, 08:00","weekly digest drafted, held, approved"],["Day 7, 08:05","digest executed, key k-0477"],["Day 7, 08:10","process killed and restarted — no action repeated"],["Day 7, 08:11","resumed from SQLite, idempotency keys intact"],["Day 7, 08:12","final: 5 findings, 1 needs_human, 3 emails sent"]];
const tscr=$("tscr"),tltime=$("tltime"),tlcount=$("tlcount"),tllog=$("tllog");
function tlRender(){
 const i=Math.round(tscr.value/96*(TL.length-1));
 tscr.style.setProperty("--fill",(tscr.value/96*100)+"%");
 tltime.textContent=TL[i][0];tlcount.textContent=(i+1)+" logged actions";
 tllog.innerHTML=TL.slice(Math.max(0,i-4),i+1).map(e=>'<div><span class="t">'+e[0]+'</span> '+(e[2]?'<span class="hold">'+e[1]+'</span>':e[1])+'</div>').join("");
}
if(tscr){tscr.addEventListener("input",tlRender);tlRender()}
/* provider switcher */
const pnote=$("provnote");
document.querySelectorAll("#providers .p").forEach(el=>el.addEventListener("click",()=>{
 document.querySelectorAll("#providers .p").forEach(x=>x.classList.remove("sel"));el.classList.add("sel");
 const p=el.dataset.p;
 pnote.textContent=p==="Offline replay"?"# offline replay selected — no key needed":p==="Ollama"?"# Ollama selected — serve a model on localhost:11434":"# "+p+" selected — set "+el.querySelector("span").textContent+" (details in README)";
}));
/* boot */
if(Q.has("demostate"))snap(+Q.get("demostate"));
else if(Q.has("all"))snap(2);
else if(Q.has("auto")){planReset();run()}
else{planReset();net(0,true);new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting&&!raf){raf=requestAnimationFrame(ts=>net(ts/1000))}}),{threshold:.2}).observe(dnet)}
})();
