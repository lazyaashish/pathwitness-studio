"""Deletion-filter explanation of *context* constraints in the fictional model.

This is not global UNSAT core minimization: only caps, locked terms and exclusions
are considered removable. Caps relax only to the contract maximum (72). Catalog, completed history and substitution records
are fixed. Each retained restriction can be necessary relative to a reduced
context even when another disjoint conflict exists. All experiments are private
hypotheticals; never mutate the supplied context.
"""
from __future__ import annotations
from .model import catalog,context,digest,integer
from .solver import solve,MAX_BUDGET
from .checker import check

def explain(raw_catalog,raw_context,total_budget=100_000):
    c=catalog(raw_catalog);x=context(raw_context,c)
    budget=integer(total_budget,1,MAX_BUDGET)
    restrictions=(
        [{"kind":"term-cap","term":i,"cap":cap} for i,cap in enumerate(x["term_caps"],1) if cap<72]+
        [{"kind":"locked-term","course":l["course"],"term":l["term"]} for l in x["locked"]]+
        [{"kind":"excluded-course","course":k} for k in x["excluded"]])
    # Use the canonical context validator after every hypothetical relaxation.
    # Index positions are internal to this result, not permanent constraint IDs.
    def subset(indices):
        y={**x,"term_caps":[72]*c["term_count"],"locked":[],"excluded":[]}
        for i in indices:
            item=restrictions[i]
            if item["kind"]=="term-cap":
                y["term_caps"][item["term"]-1]=item["cap"]
            elif item["kind"]=="locked-term":
                y["locked"].append({"course":item["course"],"term":item["term"]})
            else:y["excluded"].append(item["course"])
        return context(y,c)
    logs=[];spent=0
    def trial(indices):
        nonlocal spent
        if spent>=budget:
            return None
        y=subset(indices)
        r=solve(c,y,min(MAX_BUDGET,budget-spent))
        spent+=r["nodes"]
        logs.append({"retained":list(indices),"context_id":digest(y),"status":r["status"],
                     "reason":r["reason"],"nodes":r["nodes"],"witness_id":
                         r["check"]["witness_id"] if r["check"] else None})
        return r
    all_indices=list(range(len(restrictions)))
    baseline=trial(all_indices)
    # The default result does not imply a core if the baseline was not proved
    # infeasible. A conditional witness is evidence of possibility, not certainty.
    result={"format":"pathwitness-diagnostic-v1","catalog_revision":digest(c),
            "context_id":digest(x),"total_budget":budget,"nodes":spent,
            "baseline":baseline,"restrictions":restrictions,"experiments":logs,
            "reduced_context":None,"reduced_search":None,"retained":[],
            "removal_witnesses":[],"unknown_removals":[],
            "subset_minimal":False,"status":"not-proven-infeasible",
            "limits":"Experiments relax only context restrictions in fictional inputs; caps relax to 72, the supported maximum. No actual academic permissions or advice."}
    if baseline["status"]!="infeasible":
        return result
    active=all_indices[:]
    proof=baseline
    # For each deletion: remove only if a complete exact proof of infeasibility
    # still exists. Otherwise retain the constraint and save a possible witness
    # if available. Monotonicity of the permitted relaxations allows those
    # witnesses to remain possible after additional constraints disappear.
    witnesses={}
    for i in all_indices:
        candidate=[j for j in active if j!=i]
        r=trial(candidate)
        if r is None:
            break
        if r["status"]=="infeasible":
            active=candidate
            proof=r
        elif r["witness"] is not None:
            witnesses[i]=r["witness"]
    reduced=subset(active)
    confirmed=[]
    missing=[]
    for i in active:
        if i not in witnesses:
            missing.append(i);continue
        # Rebind precisely the earlier choices to the final hypothetical
        # context minus this one restriction, then independently verify.
        y=subset([j for j in active if j!=i])
        w={**witnesses[i],"context_id":digest(y)}
        r=check(c,y,w)
        if r["status"] not in ("feasible","unknown"):
            missing.append(i);continue
        confirmed.append({"removed":i,"context":y,"witness":w,"check":r})
    result.update(nodes=spent,retained=active,reduced_context=reduced,reduced_search=proof,
                  removal_witnesses=confirmed,unknown_removals=missing,
                  subset_minimal=not missing,
                  status="base-model-infeasible" if not active else
                         "subset-minimal-context-conflict" if not missing else
                         "nonminimal-infeasible-context")
    return result
