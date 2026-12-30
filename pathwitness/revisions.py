"""Version comparison and explicit migration of fictional planning contexts.

A previous witness remains bound to its original identities. Retesting its
unchanged choices on new inputs creates a hypothetical replay, not approval,
transferred authorization, or academic advice.
"""
from .model import catalog, context, witness, digest, ContractError
from .checker import check
from .solver import solve, DEFAULT_BUDGET

def _changes(old, new, fields):
    return [{"field":k,"before":old.get(k),"after":new.get(k)}
            for k in fields if old.get(k)!=new.get(k)]

def _named_diff(old, new, fields):
    a={v["id"]:v for v in old};b={v["id"]:v for v in new}
    return {"added":[b[k] for k in sorted(b.keys()-a.keys())],
            "removed":[a[k] for k in sorted(a.keys()-b.keys())],
            "changed":[{"id":k,"fields":d}
                       for k in sorted(a.keys()&b.keys())
                       if (d:=_changes(a[k],b[k],fields))]}

def catalog_diff(old_raw,new_raw):
    old=catalog(old_raw);new=catalog(new_raw)
    return {"format":"pathwitness-catalog-diff-v1","before":digest(old),"after":digest(new),
            "catalog_fields":_changes(old,new,("name","term_count","mandatory","min_total_credits")),
            "courses":_named_diff(old["courses"],new["courses"],("credits","offered","unknown","prerequisites")),
            "requirements":_named_diff(old["requirements"],new["requirements"],
                                       ("eligible","min_credits","min_courses"))}

def preview_migration(old_raw,old_ctx,new_raw):
    old=catalog(old_raw);ctx=context(old_ctx,old);new=catalog(new_raw)
    rev=digest(new)
    present={c["id"] for c in new["courses"]}
    n=new["term_count"]
    blockers=[];notices=[]
    result={"format":"pathwitness-context-v1","catalog_revision":rev,
            "completed":[],"excluded":[],"locked":[],
            "term_caps":ctx["term_caps"][:n],
            "substitutions":ctx["substitutions"]}
    for field in ("completed","excluded"):
        for k in ctx[field]:
            if k in present:
                result[field].append(k)
            else:
                blockers.append({"code":"removed-context-course","field":field,"course":k})
    for lock in ctx["locked"]:
        if lock["course"] not in present:
            blockers.append({"code":"removed-locked-course","course":lock["course"],"term":lock["term"]})
        elif lock["term"]>n:
            blockers.append({"code":"lock-outside-new-horizon","course":lock["course"],"term":lock["term"]})
        else:
            result["locked"].append(lock)
    for t in range(len(result["term_caps"])+1,n+1):
        blockers.append({"code":"new-term-cap-required","term":t})
    for t in range(n+1,len(ctx["term_caps"])+1):
        notices.append({"code":"term-cap-removed-with-horizon","term":t,
                        "previous_cap":ctx["term_caps"][t-1]})
    for s in ctx["substitutions"]:
        if s["catalog_revision"]==digest(old) and digest(old)!=rev:
            notices.append({"code":"substitution-retained-as-stale","id":s["id"],
                            "course":s["course"],"requirement":s["requirement"]})
        # Historical record already references exact new revision: cannot
        # implicitly reactivate it merely by revisiting a catalog.
        if s["catalog_revision"]==rev and rev!=digest(old):
            blockers.append({"code":"historical-substitution-matches-target","id":s["id"]})
    return {"format":"pathwitness-migration-preview-v1","before":digest(old),"after":rev,
            "before_context":digest(ctx),"status":"needs-review" if blockers else "ready-for-explicit-review",
            "blockers":blockers,"notices":notices,
            # Never return an incomplete context that could be mistaken for
            # an executable migration. Supply a full, explicit context instead.
            "proposed_context":None if blockers else context(result,new)}

def compare(old_raw,old_ctx,old_witness,new_raw,new_ctx,node_budget=DEFAULT_BUDGET):
    old=catalog(old_raw);x=context(old_ctx,old)
    new=catalog(new_raw);y=context(new_ctx,new)
    w=witness(old_witness,old,x)
    previous=check(old,x,w)
    if w["catalog_revision"]!=digest(old) or w["context_id"]!=digest(x):
        raise ContractError("comparison requires witness bound to previous context")
    # Scope rebind is explicit and purely hypothetical, retaining precisely
    # the schedule and allocation choices (including any contradictions).
    replay={**w,"catalog_revision":digest(new),"context_id":digest(y)}
    replay_report=check(new,y,replay)
    original_on_new=check(new,y,w)
    prior_auth={s["id"]:s for s in x["substitutions"]}
    next_auth={s["id"]:s for s in y["substitutions"]}
    auth_diff=_named_diff(x["substitutions"],y["substitutions"],
                            ("catalog_revision","course","requirement","valid_through_term","status"))
    reissued=[k for k in sorted(prior_auth.keys()&next_auth.keys())
              if prior_auth[k]["catalog_revision"]!=next_auth[k]["catalog_revision"]]
    explicit_context_changes=_changes(x,y,("completed","excluded","term_caps","locked"))
    older_search=solve(old,x,node_budget)
    newer_search=solve(new,y,node_budget)
    return {"format":"pathwitness-comparison-v1","catalog_diff":catalog_diff(old,new),
            "migration_preview":preview_migration(old,x,new),
            "context_changes":explicit_context_changes,
            "substitution_changes":auth_diff,"reissued_substitution_ids":reissued,
            "original_witness":w,"before_check":previous,"original_on_new_check":original_on_new,
            "replay":{"label":"hypothetical-same-choices","witness":replay,"check":replay_report},
            "before_search":older_search,"after_search":newer_search,
            "search_status_change":[older_search["status"],newer_search["status"]],
            "context_changed_beyond_revision":bool(explicit_context_changes or any(auth_diff.values())),
            "limits":"A changed status concerns these explicit fictional inputs, not a causal claim or graduation decision."}
