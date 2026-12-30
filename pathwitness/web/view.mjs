export const stories={
 baseline:"A known offering and earlier prerequisites permit a checked plan. Save this before comparing a revision.",
 revision:"Retest the previous saved choices after Writing's first-term offering changes, then search for an alternative. Requires a previous possible witness.",
 invalid:"Inspect a supplied contradictory schedule instead of searching for a replacement.",
 conflict:"A zero-credit term blocks the required progression. Inspect bounded hypothetical constraint-removal evidence.",
 conditional:"Studio's only prospective offering is unknown. Possible is not confirmed."
};
export const verdicts={
 feasible:["Feasible within this model","A separate checker accepted a definite witness. This is not a real academic decision."],
 unknown:["Not established","A conditional witness or an incomplete search cannot establish feasibility or impossibility."],
 invalid:["Supplied choices rejected","The independent checker found contradictions in the supplied choices; this does not prove no other plan exists."],
 infeasible:["Proved infeasible within bounds","The exact search exhausted the explicit supported model without a possible witness."]
};
export function summarize(request,preview){
 if(!Object.hasOwn(verdicts,preview.status))throw Error("Unrecognized review status");
 const r=preview.report, c=request.catalog, x=request.context;
 const w=preview.selected_witness, checked=preview.selected_check;
 const source=preview.mode==="check"?null:preview.mode==="compare"?r.after_search:preview.mode==="diagnose"?r.baseline:r;
 const check=checked??(preview.mode==="check"?r:null);
 return {status:preview.status,verdict:verdicts[preview.status],mode:preview.mode,
   catalog:preview.catalog_revision,context:preview.context_id,
   search:source?{nodes:source.nodes,budget:source.node_budget,reason:source.reason,exhausted:source.exhausted}:null,
   witness:w!==null,terms:w?Array.from({length:c.term_count},(_,i)=>({term:i+1,cap:x.term_caps[i],
     credits:check.terms[i].credits,courses:w.schedule.filter(v=>v.term===i+1).map(v=>v.course)})):[],
   requirements:check?.requirements??[],issues:check?.issues??[],uncertainties:check?.uncertainties??[],
   completed:x.completed,total:check?.total_credits??null,
   comparison:preview.mode==="compare"?{original:r.before_check.status,oldOnNew:r.original_on_new_check.status,
     replay:r.replay.check.status,alternative:r.after_search.status,changes:r.catalog_diff,
     issues:r.replay.check.issues,uncertainties:r.replay.check.uncertainties,migration:r.migration_preview.status}:null,
   conflict:preview.mode==="diagnose"?{status:r.status,minimal:r.subset_minimal,
     retained:r.retained.map(i=>({index:i,...r.restrictions[i]})),
     removals:r.removal_witnesses.map(v=>({index:v.removed,status:v.check.status,choices:v.witness.schedule})),
     missing:r.unknown_removals,nodes:r.nodes,budget:r.total_budget}:null};
}
