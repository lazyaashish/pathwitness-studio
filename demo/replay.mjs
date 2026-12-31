import {demo} from "./data.mjs";
import {createReplay,current,advance} from "./steps.mjs";
import {renderReview} from "./render.mjs";
const $=id=>document.getElementById(id);
const add=(parent,tag,txt,cls)=>{const el=document.createElement(tag);el.textContent=txt??"";if(cls)el.className=cls;parent.append(el);return el;};
let position=createReplay(demo,Object.keys(demo.scenes)[0]);
for(const [id,scene] of Object.entries(demo.scenes)){let op=add($("scene"),"option",scene.title);op.value=id;}
$("scene").value=position.scene;
function render(){
 const state=current(demo,position),scene=demo.scenes[position.scene];
 $("description").textContent=scene.description;$("generation").textContent=state.head.generation;$("head").textContent=state.head.head||"No saved review";
 $("status").textContent=state.message;
 $("actions").replaceChildren();
 for(const next of state.next){const b=add($("actions"),"button",next.label);b.onclick=()=>{position=advance(demo,position,next.to);render();$("status").focus();};}
 if(!state.next.length)add($("actions"),"p","End of this story. Choose another or reset.","muted");
 const result=$("result");result.replaceChildren();
 if(state.preview)renderReview(result,state.request,state.preview,state.receipt_id?"Saved receipt "+state.receipt_id:"Captured preview · "+state.action);
 else add(result,"p","Start with the next step to see exact review evidence.","empty");
 if(state.action==="stale-rejected"||state.action==="intervening-commit")add(result,"p",state.action==="stale-rejected"?"This preview belongs to the earlier head. Saving was rejected; it is not current evidence.":"This preview belongs to the earlier head after reviewer B saved. It is not current evidence.","note");
 const h=$("history");h.replaceChildren();if(!state.history.length)add(h,"p","No saved review.","muted");
 for(const entry of state.history){const row=add(h,"div",undefined,"course-card");add(row,"strong","#"+entry.generation+" · "+entry.mode+" · "+entry.status);add(row,"code",entry.id);const a=add(row,"a","Download full verified prefix");a.href=entry.path;a.download="pathwitness-"+position.scene+"-"+entry.generation+".json";}
}
$("status").tabIndex=-1;
$("scene").onchange=()=>{position=createReplay(demo,$("scene").value);render();};
$("reset").onclick=()=>{position=createReplay(demo,position.scene);render();};
render();
