import {summarize} from "./view.mjs";
const add=(parent,tag,content,cls)=>{const e=document.createElement(tag);if(content!==undefined)e.textContent=content;if(cls)e.className=cls;parent.append(e);return e;};
const pretty=v=>JSON.stringify(v,null,2);
function raw(parent,label,v){const d=add(parent,"details");add(d,"summary",label);add(d,"pre",pretty(v));}
function list(parent,label,items){if(!items.length)return;add(parent,"h3",label);let ul=add(parent,"ul");for(const it of items){add(ul,"li",typeof it==="string"?it:Object.entries(it).map(([k,v])=>k+": "+(Array.isArray(v)?v.join(", "):typeof v==="object"?JSON.stringify(v):v)).join(" · "));}}
function table(parent,head,rows){const wrapper=add(parent,"div",undefined,"table-scroll");wrapper.tabIndex=0;wrapper.setAttribute("role","region");wrapper.setAttribute("aria-label",head[0]+" table");const t=add(wrapper,"table"),tr=add(add(t,"thead"),"tr");for(const v of head){let th=add(tr,"th",v);th.scope="col";}const b=add(t,"tbody");for(const row of rows){const line=add(b,"tr");for(const v of row)add(line,"td",v);}return t;}
export function renderReview(root,req,p,meta){
 const data=summarize(req,p);root.replaceChildren();
 const v=add(root,"div",undefined,"verdict "+data.status);add(v,"strong",data.verdict[0]);add(v,"span",data.verdict[1]);
 add(root,"p",meta,"muted");const ids=add(root,"div",undefined,"identities");
 add(ids,"code","Catalog: "+data.catalog);add(ids,"code","Context: "+data.context);
 if(data.search)add(root,"p",data.search.nodes+" / "+data.search.budget+" nodes · "+data.search.reason+" · exhausted: "+data.search.exhausted,"muted");
 if(data.witness){add(root,"h3","Checked witness · "+data.total+" total credits");add(root,"p","Declared completed: "+(data.completed.join(", ")||"none"),"muted");let grid=add(root,"div",undefined,"course-grid");
 for(const term of data.terms){let card=add(grid,"div",undefined,"course-card");add(card,"strong","Term "+term.term);add(card,"small",term.credits+" / "+term.cap+" credits");add(card,"p",term.courses.join(", ")||"No scheduled course");}
 }else add(root,"p","No accepted possible witness selected.","muted");
 if(data.requirements.length){add(root,"h3","Allocation evidence");table(root,["Requirement","Confirmed membership","Pending","Credits / minimum"],data.requirements.map(r=>[r.id,r.confirmed_courses.join(", ")||"—",r.pending_courses.join(", ")||"—",r.confirmed_credits+" / "+r.min_credits]));add(root,"p","Membership is not proof of future completion or offering.","note");}
 list(root,"Contradictions",data.issues);list(root,"Uncertainties",data.uncertainties);
 if(data.comparison){const c=data.comparison;add(root,"h3","Revision comparison");table(root,["Evidence","Status"],[["Original earlier witness",c.original],["Original identity on new catalog",c.oldOnNew],["Same choices rebound hypothetically",c.replay],["New exact search",c.alternative]]);list(root,"Replayed choices: contradictions",c.issues);list(root,"Replayed choices: uncertainties",c.uncertainties);raw(root,"Catalog changes and migration",c.changes);}
 if(data.conflict){const c=data.conflict;add(root,"h3","Constraint-removal evidence");add(root,"p",c.status+" · "+c.nodes+" / "+c.budget+" nodes · subset minimal: "+c.minimal);
 list(root,"Retained restrictions",c.retained);if(c.removals.length)table(root,["Removed restriction","Checked status","Hypothetical choices"],c.removals.map(r=>[String(r.index),r.status,r.choices.map(x=>x.course+" @"+x.term).join(", ")]));
 list(root,"Unverified removals",c.missing.map(String));add(root,"p","Only term caps, locks and exclusions are relaxed. No approval or global minimum claim.","note");}
 raw(root,"Exact review JSON",p);raw(root,"Exact request JSON",req);
}
