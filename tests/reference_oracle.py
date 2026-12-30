"""Tiny deliberately unpruned Cartesian reference; not a production solver.

Enumerates every complete term assignment in the horizon, including impossible
ones, then every allocation of chosen courses. Applies independently expressed
full-assignment predicates, not solver's incremental pruning or checker helpers.
"""
from itertools import product

def oracle(cat,ctx,work=None):
    if work is not None:
        work.update(term_assignments=0,allocation_assignments=0)
    courses={c["id"]:c for c in cat["courses"]}
    todo=[k for k in courses if k not in ctx["completed"]]
    groups={g["id"]:g for g in cat["requirements"]}
    rev=ctx["catalog_revision"]
    possible=False
    for terms in product([-1,*range(1,cat["term_count"]+1)],repeat=len(todo)):
        if work is not None:
            work["term_assignments"]+=1
        # -1 is absent; 0 is reserved for declared completed history.
        when=dict.fromkeys(ctx["completed"],0)
        when.update({k:t for k,t in zip(todo,terms) if t>0})
        if any(k in when for k in ctx["excluded"]) or not set(cat["mandatory"])<=when.keys():
            continue
        if any(when.get(l["course"])!=l["term"] for l in ctx["locked"]):
            continue
        if sum(courses[k]["credits"] for k in when)<cat["min_total_credits"]:
            continue
        if any(sum(courses[k]["credits"] for k,t in when.items() if t==term)>cap
               for term,cap in enumerate(ctx["term_caps"],1)):
            continue
        missing=False;conditional=False
        for k,t in when.items():
            if not t:
                continue
            c=courses[k]
            if t not in c["offered"]:
                if t in c["unknown"]:
                    conditional=True
                else:
                    missing=True
            for rule in c["prerequisites"]:
                earlier=[j for j,u in when.items() if u<t]
                if set(rule["any_of"]).isdisjoint(earlier):
                    missing=True
        if missing:
            continue
        chosen=tuple(when)
        for assignment in product([None,*groups],repeat=len(chosen)):
            if work is not None:
                work["allocation_assignments"]+=1
            claims=dict(zip(chosen,assignment))
            conditional_claim=conditional
            legal=True
            for k,q in claims.items():
                if q is None or k in groups[q]["eligible"]:
                    continue
                auth=[s for s in ctx["substitutions"] if s["catalog_revision"]==rev
                      and s["course"]==k and s["requirement"]==q
                      and s["valid_through_term"]>=when[k] and s["status"]!="revoked"]
                if not auth:
                    legal=False;break
                if auth[0]["status"]=="pending":
                    conditional_claim=True
            if not legal:
                continue
            for q,g in groups.items():
                members=[k for k,kq in claims.items() if kq==q]
                if len(members)<g["min_courses"] or sum(courses[k]["credits"] for k in members)<g["min_credits"]:
                    legal=False
            if legal:
                if not conditional_claim:
                    return "feasible"
                possible=True
    return "unknown" if possible else "infeasible"
