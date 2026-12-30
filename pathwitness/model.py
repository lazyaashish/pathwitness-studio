"""Closed fictional curriculum, context and witness. No real academic records."""
from __future__ import annotations
import hashlib
import json
import re

MAX_BYTES=256*1024
MAX_COURSES=24
MAX_TERMS=6
MAX_REQUIREMENTS=8
MAX_SUBSTITUTIONS=32
MAX_CREDITS=72
ID=re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")

class ContractError(ValueError):pass

def canonical(obj):
    try:return json.dumps(obj,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    except (ValueError,TypeError,RecursionError) as e:raise ContractError("invalid canonical JSON") from e

def digest(obj):return hashlib.sha256(canonical(obj)).hexdigest()

def _pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ContractError("duplicate JSON key")
        out[k]=v
    return out

def decode(raw):
    if type(raw) is not bytes or not 0<len(raw)<=MAX_BYTES:raise ContractError("invalid input size")
    try:return json.loads(raw.decode("utf8"),object_pairs_hook=_pairs,
                          parse_constant=lambda _:(_ for _ in ()).throw(ContractError("nonfinite JSON")))
    except (ValueError,UnicodeError,RecursionError) as e:raise ContractError("invalid JSON") from e

def keys(obj,fields):
    if type(obj) is not dict or set(obj)!=set(fields):raise ContractError("unexpected or missing fields")

def ident(v):
    if type(v) is not str or not ID.fullmatch(v):raise ContractError("invalid identifier")
    return v

def sha(v):
    if type(v) is not str or not SHA.fullmatch(v):raise ContractError("invalid revision digest")
    return v

def integer(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ContractError("integer outside bounds")
    return v

def arr(v,maximum,minimum=0):
    if type(v) is not list or not minimum<=len(v)<=maximum:raise ContractError("invalid list size")
    return v

def distinct(v,validator,maximum,minimum=0):
    out=[validator(x) for x in arr(v,maximum,minimum)]
    if len(set(out))!=len(out):raise ContractError("duplicate list member")
    return sorted(out)

def named(items,validator,max_size,minimum=0):
    rows=[validator(v) for v in arr(items,max_size,minimum)]
    if len({v["id"] for v in rows})!=len(rows):raise ContractError("duplicate stable ID")
    return sorted(rows,key=lambda v:v["id"])

def catalog(obj):
    keys(obj,{"format","name","term_count","courses","requirements","mandatory","min_total_credits"})
    if obj["format"]!="pathwitness-catalog-v1":raise ContractError("unknown catalog format")
    terms=integer(obj["term_count"],1,MAX_TERMS)
    def course(c):
        keys(c,{"id","credits","offered","unknown","prerequisites"})
        cid=ident(c["id"])
        offered=distinct(c["offered"],lambda x:integer(x,1,terms),terms)
        unknown=distinct(c["unknown"],lambda x:integer(x,1,terms),terms)
        if set(offered)&set(unknown):raise ContractError("offering both known and unknown")
        def clause(p):
            keys(p,{"id","any_of"})
            return {"id":ident(p["id"]),"any_of":distinct(p["any_of"],ident,MAX_COURSES,1)}
        return {"id":cid,"credits":integer(c["credits"],1,12),"offered":offered,"unknown":unknown,
                "prerequisites":named(c["prerequisites"],clause,8)}
    courses=named(obj["courses"],course,MAX_COURSES,1)
    cmap={c["id"]:c for c in courses}
    def course_id(v):
        v=ident(v)
        if v not in cmap:raise ContractError("unknown course reference")
        return v
    mandatory=distinct(obj["mandatory"],course_id,MAX_COURSES)
    def requirement(r):
        keys(r,{"id","eligible","min_credits","min_courses"})
        a=distinct(r["eligible"],course_id,MAX_COURSES)
        mc=integer(r["min_credits"],0,MAX_CREDITS);mn=integer(r["min_courses"],0,MAX_COURSES)
        if mc==mn==0:raise ContractError("empty requirement")
        return {"id":ident(r["id"]),"eligible":a,"min_credits":mc,"min_courses":mn}
    requirements=named(obj["requirements"],requirement,MAX_REQUIREMENTS)
    # Deliberate narrow contract: the union of prerequisite references must be
    # acyclic, even if some cycles would be satisfiable by an alternative.
    # Reject unsupported catalogs rather than claiming infeasible.
    marks={}
    def visit(cid):
        if marks.get(cid)==1:raise ContractError("cyclic prerequisite graph unsupported")
        if marks.get(cid)==2:return
        marks[cid]=1
        for p in cmap[cid]["prerequisites"]:
            for ref in p["any_of"]:visit(course_id(ref))
        marks[cid]=2
    for cid in sorted(cmap):visit(cid)
    result={"format":"pathwitness-catalog-v1","name":ident(obj["name"]),"term_count":terms,
        "courses":courses,"requirements":requirements,"mandatory":mandatory,
        "min_total_credits":integer(obj["min_total_credits"],0,MAX_CREDITS)}
    if len(canonical(result))>MAX_BYTES:raise ContractError("catalog too large")
    return result

def revision(obj):return digest(catalog(obj))

def context(obj,cat):
    keys(obj,{"format","catalog_revision","completed","excluded","term_caps","locked","substitutions"})
    if obj["format"]!="pathwitness-context-v1":raise ContractError("unknown context format")
    rev=sha(obj["catalog_revision"])
    if rev!=digest(cat):raise ContractError("context catalog revision differs")
    ids={c["id"] for c in cat["courses"]}
    reqs={r["id"] for r in cat["requirements"]}
    def cid(v):
        v=ident(v)
        if v not in ids:raise ContractError("unknown course")
        return v
    n=cat["term_count"]
    completed=distinct(obj["completed"],cid,MAX_COURSES)
    excluded=distinct(obj["excluded"],cid,MAX_COURSES)
    if set(completed)&set(excluded):raise ContractError("completed course excluded")
    caps=[integer(v,0,MAX_CREDITS) for v in arr(obj["term_caps"],n,n)]
    def lock(v):
        keys(v,{"course","term"})
        return {"course":cid(v["course"]),"term":integer(v["term"],1,n)}
    locked=[lock(v) for v in arr(obj["locked"],MAX_COURSES)]
    lc={v["course"] for v in locked}
    if len(lc)!=len(locked) or lc&(set(completed)|set(excluded)):raise ContractError("duplicate or conflicting locked course")
    def sub(v):
        keys(v,{"id","catalog_revision","course","requirement","valid_through_term","status"})
        r=sha(v["catalog_revision"]);c=ident(v["course"]);q=ident(v["requirement"])
        if r==rev and (c not in ids or q not in reqs):raise ContractError("invalid current substitution reference")
        if type(v["status"]) is not str or v["status"] not in {"approved","pending","revoked"}:raise ContractError("invalid substitution status")
        return {"id":ident(v["id"]),"catalog_revision":r,"course":c,"requirement":q,
            "valid_through_term":integer(v["valid_through_term"],0,MAX_TERMS),"status":v["status"]}
    subs=named(obj["substitutions"],sub,MAX_SUBSTITUTIONS)
    # No ambiguous current authorizations for the same course/requirement.
    pairs=[(s["course"],s["requirement"]) for s in subs if s["catalog_revision"]==rev]
    if len(pairs)!=len(set(pairs)):raise ContractError("multiple current substitution records for pair")
    return {"format":"pathwitness-context-v1","catalog_revision":rev,
            "completed":completed,"excluded":excluded,"term_caps":caps,
            "locked":sorted(locked,key=lambda v:v["course"]),"substitutions":subs}

def context_identity(cat,ctx):
    c=catalog(cat);return digest(context(ctx,c))

def witness(obj,cat,ctx):
    keys(obj,{"format","catalog_revision","context_id","schedule","allocations"})
    if obj["format"]!="pathwitness-witness-v1":raise ContractError("invalid witness format")
    r=sha(obj["catalog_revision"]);k=sha(obj["context_id"])
    def schedule_item(v):
        keys(v,{"course","term"})
        return {"course":ident(v["course"]),"term":integer(v["term"],1,MAX_TERMS)}
    sched=[schedule_item(v) for v in arr(obj["schedule"],MAX_COURSES)]
    def allocate(v):
        keys(v,{"course","requirement"})
        return {"course":ident(v["course"]),"requirement":ident(v["requirement"])}
    alloc=[allocate(v) for v in arr(obj["allocations"],MAX_COURSES*MAX_REQUIREMENTS)]
    # Contradictory duplicate entries are retained for checker evidence.
    return {"format":"pathwitness-witness-v1","catalog_revision":r,"context_id":k,
        "schedule":sorted(sched,key=lambda v:(v["course"],v["term"])),
        "allocations":sorted(alloc,key=lambda v:(v["course"],v["requirement"]))}
