(()=>{
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{threshold:.15});
document.querySelectorAll('.rv').forEach((el,i)=>{el.style.transitionDelay=(el.parentElement.classList.contains('g4')||el.parentElement.classList.contains('g5')||el.parentElement.classList.contains('rows')?(Array.from(el.parentElement.children).indexOf(el)*80):0)+'ms';io.observe(el)});
// approval card
const ap=document.getElementById('ap'),res=document.getElementById('res');
const rej=document.getElementById('rej');
ap&&ap.addEventListener('click',()=>{res.textContent='approved by human. send_email executed. idempotency key k-0412 recorded.';ap.disabled=true;ap.style.opacity=.5;if(rej){rej.disabled=true;rej.style.opacity=.5}});
rej&&rej.addEventListener('click',()=>{res.textContent='rejected by human. draft discarded. decision logged to the audit trail.';rej.disabled=true;rej.style.opacity=.5;ap.disabled=true;ap.style.opacity=.5});
const pg=document.getElementById('prog');
pg&&addEventListener('scroll',()=>{const m=document.documentElement.scrollHeight-innerHeight;pg.style.width=(scrollY/m*100)+'%'},{passive:true});
// small voxel icons
document.querySelectorAll('canvas.ic').forEach(cv=>{const k=+cv.dataset.k;const dpr=2;const w=cv.clientWidth||240,h=120;cv.width=w*dpr;cv.height=h*dpr;const c=cv.getContext('2d');c.scale(dpr,dpr);
 const S=9,ox=w/2,oy=76;
 const sets=[[[0,0,1],[1,0,2],[2,0,3],[0,1,2],[1,1,4],[2,1,2],[1,2,3],[2,2,5]],[[0,0,3],[1,0,3],[2,0,3],[0,1,3],[2,1,3],[0,2,3],[1,2,3],[2,2,3],[1,1,1]],[[0,0,2],[0,1,4],[0,2,3],[1,0,3],[1,1,1],[1,2,5],[2,0,4],[2,1,2],[2,2,1]],[[0,0,1],[1,1,2],[2,2,3],[3,3,5],[1,0,1],[2,1,1],[3,2,2],[0,1,1]]];
 const cells=sets[k].slice().sort((a,b)=>(a[0]+a[1])-(b[0]+b[1]));
 for(const [i,j,hh] of cells)for(let z=0;z<hh;z++){const x=ox+(i-j)*S*1.05,y=oy+(i+j)*S*.5-z*S*.9;
  const lit=.3+z*.12+((i*3+j)%3)*.06;const f=a=>`rgb(${30+lit*70*a|0},${28+lit*50*a|0},${150+lit*105*a|0})`;
  c.fillStyle=f(1);c.beginPath();c.moveTo(x,y-S*.5);c.lineTo(x+S,y);c.lineTo(x,y+S*.5);c.lineTo(x-S,y);c.fill();
  c.fillStyle=f(.5);c.beginPath();c.moveTo(x-S,y);c.lineTo(x,y+S*.5);c.lineTo(x,y+S*1.4);c.lineTo(x-S,y+S*.9);c.fill();
  c.fillStyle=f(.28);c.beginPath();c.moveTo(x+S,y);c.lineTo(x,y+S*.5);c.lineTo(x,y+S*1.4);c.lineTo(x+S,y+S*.9);c.fill();}
});
})();
if(location.search.includes('all=1')){document.querySelectorAll('.rv').forEach(e=>{e.classList.add('in');e.style.transition='none'});const t=document.getElementById('track');if(t)t.style.display='none'}
const _q=new URLSearchParams(location.search);
if(_q.has('jump')){document.documentElement.style.scrollBehavior='auto';const _el=document.getElementById(_q.get('jump'));_el&&_el.scrollIntoView()}
/* v4: spotlight, section context, specialist pulse, heading parallax */
const spot=document.getElementById('spot');
spot&&addEventListener('pointermove',e=>{spot.style.transform=`translate(${e.clientX}px,${e.clientY}px)`},{passive:true});
const SECMSG={demo:'the recorded run - the real loop, replayed',specialists:'four specialists, one conductor',gate:'the approval gate - a human decides',trust:'built to be checked',timeline:'the 7-day run, hour by hour',run:'five providers, two need no key'};
const hmsg=document.getElementById('hudmsg');
const so=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting&&SECMSG[e.target.id]){window.__sec=e.target.id;if(hmsg)hmsg.textContent=SECMSG[e.target.id];window.__onsec&&window.__onsec(e.target.id)}}),{threshold:.3});
Object.keys(SECMSG).forEach(id=>{const el=document.getElementById(id);el&&so.observe(el)});
addEventListener('spec',e=>{document.querySelectorAll('.g4 article').forEach((a,i)=>a.classList.toggle('hot2',i===e.detail))});
const px=[...document.querySelectorAll('.sec h2')];let pxT=false;
addEventListener('scroll',()=>{if(pxT)return;pxT=true;requestAnimationFrame(()=>{pxT=false;const vh=innerHeight;px.forEach(el=>{const r=el.getBoundingClientRect();if(r.top<vh&&r.bottom>0)el.style.transform=`translateY(${(r.top+r.height/2-vh/2)*-.05}px)`})})},{passive:true});
