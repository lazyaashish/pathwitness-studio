import {stories} from "./view.mjs";
import {renderReview} from "./render.mjs";
const $=id=>document.getElementById(id);
const add=(parent,tag,content,cls)=>{const e=document.createElement(tag);if(content!==undefined)e.textContent=content;if(cls)e.className=cls;parent.append(e);return e;};
let draft=null,busy=false,historyAnchor=null,nextBefore=null,serial=0;
function say(t,error=false){$("status").textContent=t;$("status").className=error?"error":"";}
function clearResult(message="Choose a story and preview to see the checked result."){
 const root=$("result");root.dataset.kind="empty";root.replaceChildren();add(root,"p",message,"empty");
}
function render(req,p,meta,kind){
 const root=$("result");renderReview(root,req,p,meta);root.dataset.kind=kind;
}
function invalidate(message){draft=null;clearResult(message);buttons();}
function buttons(){
 for(const id of ["prepare","refresh","newest","more","story","budget"])$(id).disabled=busy;
 for(const button of $("history").querySelectorAll("button"))button.disabled=busy;
 $("save").disabled=busy||!draft;
}
function focusAfter(origin,fallback){
 if(!origin||origin===document.body||origin===document.documentElement)return;
 // Disabling a button or replacing a history row can displace focus. Only
 // restore lost focus, never steal it from a user who moved during the request.
 if(document.activeElement!==document.body&&document.activeElement!==document.documentElement)return;
 const current=origin.id?$(origin.id):origin;
 const usable=el=>el?.isConnected&&!el.disabled&&!el.hidden;
 const target=usable(current)?current:$(fallback);
 if(usable(target))target.focus();
}
async function run(fn,fallback="prepare"){
 if(busy)return;const origin=document.activeElement;busy=true;buttons();
 try{await fn();}catch(e){say(e.message,true);}finally{busy=false;buttons();focusAfter(origin,fallback);}
}
async function api(path,body){const options=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
 const response=await fetch(path,options),data=await response.json();
 if(!response.ok){const e=new Error(data.message||"Request failed");e.code=data.error;throw e;}return data;}
async function head(){const h=await api("/api/head");$("generation").textContent=h.generation;$("head").textContent=h.head||"No saved review";return h;}
async function loadHistory(reset){let url="/api/history?limit=8";
 if(!reset&&historyAnchor!==null)url+="&anchor="+historyAnchor+"&before="+nextBefore;
 const page=await api(url),root=$("history");if(reset)root.replaceChildren();
 historyAnchor=page.anchor;nextBefore=page.next_before;$("more").hidden=nextBefore===null;
 if(!page.items.length&&reset)add(root,"p","No saved reviews yet.","muted");
 for(const entry of page.items){const line=add(root,"div",undefined,"row");const b=add(line,"button","#"+entry.receipt.generation+" · "+entry.receipt.mode+" · "+entry.receipt.status,"quiet");
 b.id="receipt-"+entry.receipt_id;b.disabled=busy;
 b.addEventListener("click",()=>run(async()=>{
  invalidate("Opening saved review…");const detail=await api("/api/receipt?id="+entry.receipt_id);
  render(detail.request,detail.preview,"Saved receipt "+detail.receipt_id,"saved");say("Viewing an immutable review. Preview the selected scenario to start a new review.");
 },"newest"));
 const a=add(line,"a","Download verified prefix");a.href="/api/export?id="+entry.receipt_id;a.download="pathwitness-evidence.json";}
}
function change(){
 invalidate("Selection changed. Preview to see evidence for these choices.");
 $("description").textContent=stories[$("story").value];say("Preview the selected scenario.");
}
$("story").onchange=change;$("budget").onchange=change;
$("prepare").onclick=()=>run(async()=>{
 invalidate("Computing a new read-only preview…");say("Checking…");
 const operation="Review_"+Date.now().toString(36)+"_"+(++serial).toString(36)+"_"+crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
 const req=await api("/api/demo-request?"+new URLSearchParams({story:$("story").value,operation,budget:$("budget").value}));
 const result=await api("/api/preview",{request:req});
 draft={request:req,preview_id:result.preview_id};render(req,result.preview,"Read-only preview "+result.preview_id,"preview");say("Preview ready. Nothing saved.");
});
$("save").onclick=()=>run(async()=>{
 if(!draft)return;
 let r;
 try{r=await api("/api/commit",draft);}
 catch(e){
  if(e.code==="StaleHead"||e.code==="OperationConflict"){
   draft=null;const root=$("result");root.dataset.kind="stale";
   const caution=add(root,"p","Stale preview — not current evidence. Preview again before saving.","note");
   root.prepend(caution);
   say("Review conflicts with saved state. Preview again before saving.",true);
   try{await head();await loadHistory(true);}catch{say("Review conflicts with saved state. History could not refresh; refresh before previewing again.",true);}
  }else if(e.code==="CapacityError"){
   draft=null;const root=$("result");root.dataset.kind="unsaved";
   const caution=add(root,"p","Not saved — workspace capacity limit. This is only a preview.","note");
   root.prepend(caution);
   say(e.message,true);
  }else{
   // The request might have committed before its response was lost. Keep
   // exact operation identity so deliberate retry can recover one receipt.
   say("Save outcome unconfirmed. Retry the same save to recover its receipt, or refresh. "+e.message,true);
  }
  return;
 }
 draft=null;render(r.request,r.preview,"Saved receipt "+r.receipt_id,"saved");
 const message=r.replayed?"Original receipt recovered; no duplicate.":"Review saved. No academic action performed.";
 say(message);
 try{await head();await loadHistory(true);}catch{say(message+" History refresh failed; refresh to inspect the saved state.",true);}
});
$("refresh").onclick=()=>run(async()=>{
 invalidate("Refreshing workspace…");
 await head();await loadHistory(true);clearResult("Workspace refreshed. Preview again for current evidence.");say("Workspace refreshed. Preview again.");
});
$("newest").onclick=()=>run(()=>loadHistory(true),"newest");
$("more").onclick=()=>run(()=>loadHistory(false),"newest");
change();run(async()=>{await head();await loadHistory(true);say("Workshop ready.");});
