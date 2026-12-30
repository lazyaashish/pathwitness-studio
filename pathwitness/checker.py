"""Independent witness checker; future plan is not a graduation assertion."""
from __future__ import annotations
from .model import catalog,context,witness,digest

def check(cat,ctx,plan):
    cat=catalog(cat);ctx=context(ctx,cat);plan=witness(plan,cat,ctx)
    rev=digest(cat);cx=digest(ctx)
    invalid=[];uncertain=[]
    def issue(target,code,**details):target.append({"code":code,**details})
    if plan["catalog_revision"]!=rev or plan["context_id"]!=cx:
        return {"status":"invalid","catalog_revision":rev,"context_id":cx,
            "witness_id":digest(plan),"issues":[{"code":"stale-witness-identity"}],
            "uncertainties":[],"terms":[],"requirements":[],"total_credits":None}
    courses={v["id"]:v for v in cat["courses"]}
    requirements={v["id"]:v for v in cat["requirements"]}
    last=cat["term_count"]
    offered={k:set(c["offered"]) for k,c in courses.items()}
    unknown={k:set(c["unknown"]) for k,c in courses.items()}
    times={k:0 for k in ctx["completed"]}
    seen=set()
    totals=[0]*last
    for v in plan["schedule"]:
        cid,t=v["course"],v["term"]
        if cid in seen or cid in times:
            issue(invalid,"duplicate-course",course=cid);continue
        seen.add(cid)
        if cid not in courses:
            issue(invalid,"unknown-course",course=cid);continue
        if t>last:
            issue(invalid,"term-out-of-horizon",course=cid,term=t);continue
        times[cid]=t
        totals[t-1]+=courses[cid]["credits"]
        if cid in ctx["excluded"]:issue(invalid,"excluded-course",course=cid)
        if t in unknown[cid]:issue(uncertain,"offering-unknown",course=cid,term=t)
        elif t not in offered[cid]:issue(invalid,"course-not-offered",course=cid,term=t)
    for t,load in enumerate(totals,1):
        if load>ctx["term_caps"][t-1]:
            issue(invalid,"term-credit-cap",term=t,credits=load,cap=ctx["term_caps"][t-1])
    for lock in ctx["locked"]:
        if times.get(lock["course"])!=lock["term"]:
            issue(invalid,"lock-not-satisfied",course=lock["course"],term=lock["term"])
    for cid,t in sorted(times.items()):
        if t==0:continue
        for p in courses[cid]["prerequisites"]:
            # Strict earlier term, including declared synthetic completed courses.
            if not any(ref in times and times[ref]<t for ref in p["any_of"]):
                issue(invalid,"prerequisite-not-earlier",course=cid,clause=p["id"],term=t,any_of=p["any_of"])
    for cid in cat["mandatory"]:
        if cid not in times:issue(invalid,"mandatory-course-missing",course=cid)
    credits=sum(courses[k]["credits"] for k in times)
    if credits<cat["min_total_credits"]:
        issue(invalid,"total-credit-shortfall",earned=credits,needed=cat["min_total_credits"])
    current_subs={(s["course"],s["requirement"]):s for s in ctx["substitutions"] if s["catalog_revision"]==rev}
    stale_pairs={(s["course"],s["requirement"]) for s in ctx["substitutions"] if s["catalog_revision"]!=rev}
    allocated=set()
    confirmed={q:[] for q in requirements};potential={q:[] for q in requirements}
    for v in plan["allocations"]:
        cid,q=v["course"],v["requirement"]
        if cid in allocated:
            issue(invalid,"double-count-allocation",course=cid,requirement=q);continue
        allocated.add(cid)
        if q not in requirements:
            issue(invalid,"unknown-requirement",requirement=q);continue
        if cid not in times:
            issue(invalid,"allocation-course-not-taken",course=cid,requirement=q);continue
        if cid in requirements[q]["eligible"]:
            confirmed[q].append(cid);continue
        sub=current_subs.get((cid,q))
        if sub is None:
            issue(invalid,"stale-substitution" if (cid,q) in stale_pairs else "ineligible-allocation",course=cid,requirement=q);continue
        if sub["status"]=="revoked":
            issue(invalid,"revoked-substitution",course=cid,requirement=q,record=sub["id"]);continue
        if times[cid]>sub["valid_through_term"]:
            issue(invalid,"expired-substitution",course=cid,requirement=q,record=sub["id"]);continue
        if sub["status"]=="pending":
            issue(uncertain,"pending-substitution",course=cid,requirement=q,record=sub["id"])
            potential[q].append(cid)
        else:confirmed[q].append(cid)
    rows=[]
    for q,r in sorted(requirements.items()):
        yes=confirmed[q];maybe=potential[q]
        n=len(yes);credit=sum(courses[c]["credits"] for c in yes)
        maxcredit=credit+sum(courses[c]["credits"] for c in maybe)
        maxn=n+len(maybe)
        if credit<r["min_credits"] or n<r["min_courses"]:
            if maxcredit>=r["min_credits"] and maxn>=r["min_courses"]:
                issue(uncertain,"requirement-awaits-substitution",requirement=q)
            else:issue(invalid,"requirement-shortfall",requirement=q,
                       credits=credit,courses=n,possible_credits=maxcredit,possible_courses=maxn,
                       min_credits=r["min_credits"],min_courses=r["min_courses"])
        rows.append({"id":q,"confirmed_courses":yes,"pending_courses":maybe,
            "confirmed_credits":credit,"possible_credits":maxcredit,
            "min_credits":r["min_credits"],"min_courses":r["min_courses"]})
    return {"status":"invalid" if invalid else "unknown" if uncertain else "feasible",
            "catalog_revision":rev,"context_id":cx,"witness_id":digest(plan),
            "issues":invalid,"uncertainties":uncertain,"total_credits":credits,
            "terms":[{"term":t,"credits":v,"cap":ctx["term_caps"][t-1]} for t,v in enumerate(totals,1)],
            "requirements":rows}
