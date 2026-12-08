/* Try 1 chat widget. Live mode: set WORKER_URL to the Cloudflare worker endpoint. */
(()=>{
const WORKER_URL="https://try-1.swayamsdeep444.workers.dev/";
const $=id=>document.getElementById(id);
const fab=$("chatfab"),chat=$("chat"),cmsgs=$("cmsgs"),cin=$("cin"),csend=$("csend"),
cchips=$("cchips"),cctx=$("cctx"),cfoot=$("cfoot"),cclose=$("cclose");
const CHIPS={
 "hero":["What is 1?","How does a job run?","Is this chat live?"],
 "audit log":["What goes in the audit log?","Can entries be edited?"],
 "7-day run":["What happens over 7 days?","What if it crashes?"],
 "handoff":["How do I run it?","Which provider is free?"],
 "demo":["What am I watching?","What if I reject it?"],
 "specialists":["Name the four specialists","Can I call one standalone?"],
 "gate":["What needs approval?","What if I reject?"],
 "trust":["How do I check its work?","What will it never do?"],
 "timeline":["What happened on day 7?","What if it crashes?"],
 "run":["How do I run it offline?","Which provider is free?"]};
const KB=[
 [/(what is|about|who are)/i,"1 is a construction job agent. You hand it a job in plain English. It plans, reads the project files, runs four specialists (submittals, specs, bids, delivery risk), and holds for a human before anything irreversible."],
 [/(how does|job run|work\?)/i,"Plan, then read the project files, then the four specialists run with every claim cited to a source, then anything irreversible waits at the approval gate. On approval it executes and logs. Jobs run for days and survive a restart."],
 [/(audit|log)/i,"The audit log is append-only: every plan note, every tool call with its arguments and outcome, every approval and execution. Nothing is edited or deleted, which is what makes the run checkable."],
 [/(approv|gate|email|send)/i,"send_email never runs directly. It is queued as an approval request, a human approves or rejects, and an idempotency key means a retry after a crash never sends twice."],
 [/(reject)/i,"Reject discards the draft and logs the decision. The agent adjusts instead of sending. Try it in the recorded run above, the Reject button works."],
 [/(new tool|newer|more tools|package review|what changed|brief|exposure|rfi|ask 1|assistant)/i,"Added since the first submission: a read-only assistant (Ask 1), package review that cross-checks specialists, what changed, a morning brief, PO exposure, and an RFI drafter that never sends. All cite sources and leave the decision to a person."],
 [/(specialist|four)/i,"Submittal chasing, spec compliance, bid leveling and delivery risk. Each also runs standalone over MCP, so another agent can call it directly."],
 [/(standalone|mcp)/i,"Every specialist is also an MCP server. Run python -m one.mcp_server and any MCP-capable agent can call them one by one."],
 [/(offline|replay|no key)/i,"The offline replay needs no key at all: one command runs both recorded jobs end to end, console, approvals, mailbox. pip install -r requirements.txt, then the replay command from the README."],
 [/(provider|groq|gemini|openrouter|ollama|free|key)/i,"Five ways to run: offline replay and Ollama need no key, Gemini is first in the default order (free tier), then Groq, Cerebras, Cohere and OpenRouter (free models only) when you set their keys."],
 [/(crash|restart|resume)/i,"Kill the process mid-run and it resumes from SQLite. Idempotency keys mean it never repeats an action. On day 7 of the recorded run it does exactly that."],
 [/(day 7|7 days|week)/i,"Across the 7-day run it chased two late submittals, logged replies with citations, survived a kill-and-restart, and ended with 5 findings, 1 flagged needs_human, 3 emails sent, all approved by a human."],
 [/(live|real|fake|scripted)/i,"The on-page run replays the real recorded run, step for step. In this chat I answer as 1 through the live endpoint; if it is unreachable I fall back to scripted answers."],
 [/(check|verify|trust)/i,"Every finding carries a reference like submittals.csv#S-14. Quotes are checked verbatim, prices must literally appear in the bid, recipients must be known contacts, and anything under 0.6 confidence goes to a human list instead."],
 [/(install|run it|start|github)/i,"pip install -r requirements.txt, then uvicorn one.web:app --port 8000 for the console: job history, approval queue with edit, CSV upload, audit search. Full setup is in the README on GitHub."]];
const FALLBACK="I can walk you through how 1 works: the plan, the four specialists, the approval gate, the audit log, or running it offline. Try a suggestion below.";
let hist=[],greeted=false;
function add(who,text,think){const d=document.createElement("div");d.className="m "+who;if(think)d.classList.add("think");d.textContent=text;cmsgs.appendChild(d);cmsgs.scrollTop=cmsgs.scrollHeight;return d}
function chips(){const s=window.__sec||"hero";cctx.textContent=s;const list=CHIPS[s]||CHIPS.hero;cchips.innerHTML="";list.forEach(q=>{const b=document.createElement("button");b.textContent=q;b.onclick=()=>{cin.value=q;send()};cchips.appendChild(b)})}
window.__onsec=s=>{cctx.textContent=s;if(chat.classList.contains("open"))chips()};
async function answer(q){
 if(!WORKER_URL)return (KB.find(([re])=>re.test(q))||[0,FALLBACK])[1];
 try{
  const r=await fetch(WORKER_URL,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:q,history:hist.slice(-6),section:window.__sec||"hero"})});
  if(!r.ok)throw 0;const j=await r.json();return j.reply||FALLBACK;
 }catch(e){return FALLBACK+" (live endpoint unreachable, answered from the local script)"}
}
async function send(){
 const q=cin.value.trim();if(!q)return;cin.value="";add("u",q);hist.push({role:"user",content:q});
 const t=add("b","...",true);const a=await answer(q);t.remove();add("b",a);hist.push({role:"assistant",content:a});
}
function open(){chat.classList.add("open");fab.style.display="none";chips();
 if(!greeted){greeted=true;add("b","You're on: "+(window.__sec||"hero")+". Ask me anything about 1, or tap a suggestion.")}
 cin.focus()}
function close(){chat.classList.remove("open");fab.style.display="flex"}
fab.addEventListener("click",open);cclose.addEventListener("click",close);
csend.addEventListener("click",send);cin.addEventListener("keydown",e=>{if(e.key==="Enter")send()});
if(new URLSearchParams(location.search).has("chat"))open();
if(WORKER_URL)cfoot.textContent="live - answers from 1's model via the try-1 endpoint";
})();
