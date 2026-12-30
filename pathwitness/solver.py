"""Bounded, deterministic exact search in the closed fictional catalog.

No optimization or real academic eligibility claim. Unknown offerings and pending
authorizations are possibilities, never facts. A positive result is independently
witness-checked before it is returned.
"""
from __future__ import annotations
from .model import catalog, context, digest, integer, witness
from .checker import check

DEFAULT_BUDGET = 100_000
MAX_BUDGET = 1_000_000

class _Stop(Exception):
    def __init__(self, reason):
        self.reason = reason

def solve(raw_catalog, raw_context, node_budget=DEFAULT_BUDGET):
    cat = catalog(raw_catalog)
    ctx = context(raw_context, cat)
    budget = integer(node_budget, 1, MAX_BUDGET)
    rev, cx = digest(cat), digest(ctx)
    courses = {c["id"]: c for c in cat["courses"]}
    groups = {r["id"]: r for r in cat["requirements"]}
    group_ids = tuple(groups)
    credit = {k:c["credits"] for k,c in courses.items()}
    locked = {l["course"]:l["term"] for l in ctx["locked"]}
    excluded = set(ctx["excluded"])
    completed = set(ctx["completed"])
    required = set(cat["mandatory"]) | set(locked)
    times = {k:0 for k in completed}
    load = [0]*cat["term_count"]
    subs = {(v["course"], v["requirement"]):v for v in ctx["substitutions"]
            if v["catalog_revision"] == rev}
    # Dependency-first traversal: every referenced alternative is assigned
    # (or skipped) before its dependent; the catalog rejects union cycles.
    ordered, visited = [], set()
    def visit(k):
        if k in visited:
            return
        visited.add(k)
        for p in courses[k]["prerequisites"]:
            for parent in p["any_of"]:
                visit(parent)
        if k not in completed:
            ordered.append(k)
    for k in courses:
        visit(k)
    domains = []
    for k in ordered:
        c = courses[k]
        offered = c["offered"] + c["unknown"]
        if k in excluded:
            values = [] if k in required else [None]
        elif k in locked:
            values = [locked[k]] if locked[k] in offered else []
        else:
            values = ([] if k in required else [None]) + offered
        domains.append(values)
    # A safe optimistic bound; it ignores clashes, prerequisites, and load.
    remaining_credit = [0]*(len(ordered)+1)
    for i in range(len(ordered)-1,-1,-1):
        remaining_credit[i] = remaining_credit[i+1] + (
            credit[ordered[i]] if any(t is not None for t in domains[i]) else 0)
    work = {"schedule_nodes":0,"allocation_nodes":0,"checked_witnesses":0,
            "pruned_credits":0,"pruned_requirements":0,"rejected_placement":0}
    possible = None
    definite = None
    disagreement = None
    def charge(kind):
        if work["schedule_nodes"]+work["allocation_nodes"] >= budget:
            raise _Stop("node-budget")
        work[kind] += 1

    def validate_candidate(assigned, conditional):
        nonlocal possible, definite, disagreement
        plan = witness({"format":"pathwitness-witness-v1",
            "catalog_revision":rev,"context_id":cx,
            "schedule":[{"course":k,"term":t} for k,t in times.items() if t],
            "allocations":[{"course":k,"requirement":q} for k,q in assigned]},cat,ctx)
        report = check(cat,ctx,plan)
        work["checked_witnesses"] += 1
        expected = "unknown" if conditional else "feasible"
        if report["status"] != expected:
            disagreement = {"expected":expected,"observed":report["status"],
                            "report":report}
            raise _Stop("checker-disagreement")
        candidate = {"witness":plan,"check":report}
        if conditional:
            if possible is None:
                possible = candidate
        else:
            definite = candidate
            raise _Stop("definite-witness")

    def allocations(schedule_uncertain):
        # Build admissible choices for each selected course. Direct
        # membership takes precedence over any substitution record.
        opts = []
        for k,t in sorted(times.items()):
            choices = []
            for q,r in groups.items():
                if k in r["eligible"]:
                    choices.append((q,False))
                else:
                    s = subs.get((k,q))
                    if s and s["status"] in ("approved","pending") and t<=s["valid_through_term"]:
                        choices.append((q,s["status"]=="pending"))
            if choices:
                opts.append((k,choices))
        # Upper bounds per group, deliberately allowing hypothetical
        # double-use across groups; the actual enumeration never does.
        rn = [{q:0 for q in group_ids} for _ in range(len(opts)+1)]
        rc = [{q:0 for q in group_ids} for _ in range(len(opts)+1)]
        for i in range(len(opts)-1,-1,-1):
            k,choices = opts[i]
            rn[i].update(rn[i+1])
            rc[i].update(rc[i+1])
            for q,_ in choices:
                rn[i][q]+=1
                rc[i][q]+=credit[k]
        count = dict.fromkeys(group_ids,0)
        accrued = dict.fromkeys(group_ids,0)
        assigned=[]
        def walk(i, uncertain):
            charge("allocation_nodes")
            if any(count[q]+rn[i][q] < groups[q]["min_courses"] or
                   accrued[q]+rc[i][q] < groups[q]["min_credits"] for q in group_ids):
                work["pruned_requirements"]+=1
                return
            if all(count[q]>=groups[q]["min_courses"] and
                   accrued[q]>=groups[q]["min_credits"] for q in group_ids):
                # Remaining allocations can all be absent. For a conditional
                # solution, other branches may still yield a definite witness.
                validate_candidate(assigned,uncertain)
                return
            if i==len(opts):
                return
            k,choices=opts[i]
            # Prefer a useful known allocation; leave course alone otherwise.
            for q,pending in sorted(choices,key=lambda pair:(pair[1],pair[0])):
                if count[q]>=groups[q]["min_courses"] and accrued[q]>=groups[q]["min_credits"]:
                    continue
                assigned.append((k,q));count[q]+=1;accrued[q]+=credit[k]
                walk(i+1,uncertain or pending)
                accrued[q]-=credit[k];count[q]-=1;assigned.pop()
            walk(i+1,uncertain)
        walk(0,schedule_uncertain)

    def schedule(i,total,uncertain):
        charge("schedule_nodes")
        if total+remaining_credit[i]<cat["min_total_credits"]:
            work["pruned_credits"]+=1
            return
        if i==len(ordered):
            if required.issubset(times) and total>=cat["min_total_credits"]:
                allocations(uncertain)
            return
        k=ordered[i]
        c=courses[k]
        for t in domains[i]:
            if t is None:
                schedule(i+1,total,uncertain)
                continue
            if load[t-1]+credit[k]>ctx["term_caps"][t-1] or any(
                not any(parent in times and times[parent]<t for parent in clause["any_of"])
                for clause in c["prerequisites"]):
                work["rejected_placement"]+=1
                continue
            times[k]=t;load[t-1]+=credit[k]
            schedule(i+1,total+credit[k],uncertain or t in c["unknown"])
            load[t-1]-=credit[k];del times[k]

    reason="exhaustive"
    try:
        schedule(0,sum(credit[k] for k in completed),False)
    except _Stop as stop:
        reason=stop.reason
    result={"format":"pathwitness-search-v1","catalog_revision":rev,"context_id":cx,
            "node_budget":budget,"nodes":work["schedule_nodes"]+work["allocation_nodes"],
            "work":work,"exhausted":reason=="exhaustive","reason":reason,
            "witness":None,"check":None}
    if reason=="checker-disagreement":
        result.update(status="unknown",disagreement=disagreement)
    elif definite is not None:
        result.update(status="feasible",**definite)
    elif possible is not None:
        result.update(status="unknown",**possible)
        if reason=="exhaustive":
            result["reason"]="conditional-only"
    elif reason=="exhaustive":
        result["status"]="infeasible"
    else:
        result["status"]="unknown"
    return result
