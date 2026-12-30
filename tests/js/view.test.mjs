import test from "node:test";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {summarize} from "../../pathwitness/web/view.mjs";
const python=process.env.PYTHON||"python";
const result=spawnSync(python,["-c",`
import json,tempfile
from pathlib import Path
from pathwitness.store import Store
from pathwitness.__main__ import demo_request
with tempfile.TemporaryDirectory() as d:
 s=Store.initialize(Path(d)/"db");s.create("Demo")
 rows={}
 for i,(story,budget) in enumerate([("baseline",10000),("revision",10000),("invalid",10000),("conflict",10000),("conditional",10000),("baseline",1)]):
  r=demo_request(s,"Demo","Operation"+str(i),story,budget)
  p=s.preview(r)
  rows[story+str(budget)]=[r,p["preview"]]
  s.commit(r,p["preview_id"])
 print(json.dumps(rows))
`],{encoding:"utf8"});
assert.equal(result.status,0,result.stderr);
const fixtures=JSON.parse(result.stdout);
const view=name=>summarize(...fixtures[name]);
test("actual checked baseline schedule is faithfully presented",()=>{
 const s=view("baseline10000");assert.equal(s.status,"feasible");assert.equal(s.witness,true);
 assert.equal(s.terms.reduce((sum,t)=>sum+t.credits,0)+3,s.total);
 assert.equal(s.requirements.length,2);assert.equal(s.issues.length,0);
});
test("revision distinguishes stale ID, replay, and alternate",()=>{
 const s=view("revision10000").comparison;
 assert.equal(s.original,"feasible");assert.equal(s.oldOnNew,"invalid");
 assert.equal(s.replay,"invalid");assert.equal(s.alternative,"feasible");assert.ok(s.issues.length);
});
test("budget is not proof of impossibility",()=>{
 const s=view("baseline1");assert.equal(s.status,"unknown");assert.equal(s.search.exhausted,false);assert.equal(s.witness,false);
});
test("conditional witness and its unknown offering remain visible",()=>{
 const s=view("conditional10000");assert.equal(s.status,"unknown");assert.ok(s.witness);
 assert.ok(s.uncertainties.some(x=>x.code==="offering-unknown"));
});
test("invalid plan is not selected and contradictions retained",()=>{
 const s=view("invalid10000");assert.equal(s.status,"invalid");assert.equal(s.witness,false);assert.ok(s.issues.length);
});
test("conflict keeps hypothetical removal evidence",()=>{
 const s=view("conflict10000");assert.equal(s.status,"infeasible");assert.ok(s.conflict.minimal);
 assert.equal(s.conflict.retained.length,s.conflict.removals.length);
});
