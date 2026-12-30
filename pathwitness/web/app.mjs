import {stories} from "./view.mjs";
import {renderReview} from "./render.mjs";
const render=(req,p,meta)=>renderReview(document.getElementById("result"),req,p,meta);
const $=id=>document.getElementById(id);
const add=(parent,tag,content,cls)=>{const e=document.createElement(tag);if(content!==undefined)e.textContent=content;if(cls)e.className=cls;parent.append(e);return e;};
let draft=null,busy=false,historyAnchor=null,nextBefore=null,serial=0;
function say(t,error=false){$("status").textContent=t;$("status").className=error?"error":"";}
function buttons(){for(const id of ["prepare","refresh","newest","more","story","budget"])$(id).disabled=busy;
 $("save").disabled=busy||!draft;}
async function run(fn){if(busy)return;busy=true;buttons();try{await fn();}catch(e){say(e.message,true);}finally{busy=false;buttons();}}
async function api(path,body){const options=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
 const response=await fetch(path,options),data=await response.json();
 if(!response.ok){const e=new Error(data.message||"Request failed");e.code=data.error;throw e;}return data;}
async function head(){const h=await api("/api/head");$("generation").textContent=h.generation;$("head").textContent=h.head||"No saved review";return h;}
async function loadHistory(reset){let url="/api/history?limit=8";
 if(!reset&&historyAnchor!==null)url+="&anchor="+historyAnchor+"&before="+nextBefore;
 const page=await api(url);const root=$("history");if(reset)root.replaceChildren();historyAnchor=page.anchor;nextBefore=page.next_before;$("more").hidden=nextBefore===null;
 if(!page.items.length)add(root,"p","No saved reviews yet.","muted");
 for(const entry of page.items){const line=add(root,"div",undefined,"row");const b=add(line,"button","#"+entry.receipt.generation+" · "+entry.receipt.mode+" · "+entry.receipt.status,"quiet");
 b.addEventListener("click",()=>run(async()=>{draft=null;const detail=await api("/api/receipt?id="+entry.receipt_id);render(detail.request,detail.preview,"Saved receipt "+detail.receipt_id);say("Viewing an immutable review.");}));
 const a=add(line,"a","Download verified prefix");a.href="/api/export?id="+entry.receipt_id;a.download="pathwitness-evidence.json";}
}
function change(){draft=null;$("description").textContent=stories[$("story").value];buttons();say("Preview the selected scenario.");}
$("story").onchange=change;$("budget").onchange=change;
$("prepare").onclick=()=>run(async()=>{draft=null;say("Checking…");const operation="Review_"+Date.now().toString(36)+"_"+(++serial).toString(36)+"_"+crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
 const req=await api("/api/demo-request?"+new URLSearchParams({story:$("story").value,operation,budget:$("budget").value}));const result=await api("/api/preview",{request:req});
 draft={request:req,preview_id:result.preview_id};render(req,result.preview,"Read-only preview "+result.preview_id);say("Preview ready. Nothing saved.");});
$("save").onclick=()=>run(async()=>{if(!draft)return;try{const r=await api("/api/commit",draft);draft=null;render(r.request,r.preview,"Saved receipt "+r.receipt_id);say(r.replayed?"Original receipt recovered; no duplicate.":"Review saved. No academic action performed.");await head();await loadHistory(true);}
 catch(e){if(e.code==="StaleHead"||e.code==="OperationConflict"){draft=null;await head();await loadHistory(true);say("Review conflicts with saved state. Preview again before saving.",true);}else throw e;}});
$("refresh").onclick=()=>run(async()=>{draft=null;await head();await loadHistory(true);say("Workspace refreshed. Preview again.");});
$("newest").onclick=()=>run(()=>loadHistory(true));$("more").onclick=()=>run(()=>loadHistory(false));
change();run(async()=>{await head();await loadHistory(true);say("Workshop ready.");});
