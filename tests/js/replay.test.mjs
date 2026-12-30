import test from "node:test";
import assert from "node:assert/strict";
import {demo} from "../../demo/data.mjs";
import {createReplay,current,advance} from "../../demo/steps.mjs";
import {summarize} from "../../demo/view.mjs";
import {readFileSync} from "node:fs";
const manifest=JSON.parse(readFileSync(new URL("../../demo/manifest.json",import.meta.url)));
test("every finite state reachable and every transition is explicit",()=>{
 let count=0,edges=0;
 for(const [id,scene] of Object.entries(demo.scenes)){
  let pos=createReplay(demo,id),seen=new Set();
  for(;;){
   const s=current(demo,pos);assert.ok(!seen.has(pos.state));seen.add(pos.state);count++;
   if(s.preview)assert.equal(summarize(s.request,s.preview).status,s.preview.status);
   assert.equal(s.history.length,s.head.generation);
   if(s.history.length)assert.equal(s.history[0].id,s.head.head);
   if(!s.next.length)break;
   assert.equal(s.next.length,1);edges++;
   pos=advance(demo,pos,s.next[0].to);
  }
  assert.equal(seen.size,Object.keys(scene.states).length);
 }
 assert.equal(count,manifest.states);assert.equal(edges,manifest.transitions);assert.equal(Object.keys(demo.scenes).length,manifest.scenes);
});
test("revision preserves generation in preview; replay is idempotent",()=>{
 const s=demo.scenes.revision.states;
 assert.equal(s.baseline_preview.head.generation,0);
 assert.equal(s.baseline_saved.head.generation,1);
 assert.equal(s.revision_preview.head.generation,1);
 assert.equal(s.revision_saved.head.generation,2);
 assert.deepEqual(s.revision_saved.head,s.replayed.head);
 assert.equal(s.revision_saved.receipt_id,s.replayed.receipt_id);
 const r=s.revision_preview.preview.report;
 assert.equal(r.original_on_new_check.status,"invalid");
 assert.equal(r.replay.check.status,"invalid");assert.equal(r.after_search.status,"feasible");
});
test("stale save cannot advance; later preview binds new head",()=>{
 const s=demo.scenes.stale.states;
 assert.equal(s.old.head.generation,0);
 assert.equal(s.other_saved.head.generation,1);
 assert.deepEqual(s.other_saved.head,s.rejected.head);
 assert.equal(s.rejected.action,"stale-rejected");
 assert.equal(s.rejected.request.expected_generation,0);
 assert.equal(s.fresh.request.expected_generation,1);
 assert.equal(s.fresh.request.expected_head,s.other_saved.head.head);
 assert.equal(s.saved.head.generation,2);
});
test("infeasible, unknown, invalid, and finite search budget remain separate",()=>{
 assert.equal(demo.scenes.conflict.states.preview.preview.status,"infeasible");
 assert.equal(demo.scenes.conditional.states.preview.preview.status,"unknown");
 assert.equal(demo.scenes.invalid.states.preview.preview.status,"invalid");
 assert.equal(demo.scenes.budget.states.low.preview.status,"unknown");
 assert.equal(demo.scenes.budget.states.high.preview.status,"feasible");
});
test("unavailable or fabricated transitions fail closed",()=>{
 const p=createReplay(demo,"revision");
 assert.throws(()=>advance(demo,p,"revision_saved"));
 assert.throws(()=>createReplay(demo,"unavailable"));
 assert.throws(()=>current(demo,{scene:"revision",state:"unavailable"}));
 assert.deepEqual(createReplay(demo,"revision"),p);
});
test("archived head and history identities agree with frozen pack",()=>{
 for(const scene of Object.values(demo.scenes))
 for(const s of Object.values(scene.states))
 for(const h of s.history){
  const pack=JSON.parse(readFileSync(new URL("../../demo/"+h.path,import.meta.url)));
  assert.equal(pack.head,h.id);
  assert.equal(pack.records.length,h.generation);
 }
});
