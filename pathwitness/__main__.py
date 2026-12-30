"""PathWitness local CLI. Outputs deterministic JSON and nonzero errors."""
import argparse
import json
import sys
from pathlib import Path
from .model import canonical,decode,catalog,digest,ContractError
from .store import Store,StoreError
from .archive import export_prefix,verify_archive,ArchiveError,MAX_ARCHIVE_BYTES
from .fixtures import demo

def output(obj):
    print(json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=True))

def bounded_read(path,n):
    with Path(path).open("rb") as f:
        raw=f.read(n+1)
    if len(raw)>n:raise ContractError("input exceeds size bound")
    return raw

def request(path):return decode(bounded_read(path,256*1024))

def demo_request(store,name,operation,story,budget):
    h=store.head(name);c,x,w=demo()
    mode="solve";plan=None
    if story=="invalid":
        mode="check";plan=w;plan["schedule"][0]["term"]=3
    elif story=="revision":
        mode="compare"
        next(v for v in c["courses"] if v["id"]=="Writing")["offered"]=[2,3]
        c=catalog(c);x["catalog_revision"]=digest(c)
    elif story=="conflict":
        mode="diagnose";x["term_caps"]=[3,0,6]
    elif story=="conditional":
        next(v for v in c["courses"] if v["id"]=="Studio")["offered"]=[]
        next(v for v in c["courses"] if v["id"]=="Studio")["unknown"]=[3]
        c=catalog(c);x["catalog_revision"]=digest(c)
    return {"format":"pathwitness-commit-v1","workspace":name,"operation_id":operation,
            "expected_generation":h["generation"],"expected_head":h["head"],
            "catalog":c,"context":x,"mode":mode,"node_budget":budget,"witness":plan}

def main(argv=None):
    p=argparse.ArgumentParser(description="PathWitness fictional planning witness workshop")
    cmds=p.add_subparsers(dest="cmd",required=True)
    for name in ("init","head","history","receipt","demo-request","export"):
        sub=cmds.add_parser(name)
        sub.add_argument("database")
        sub.add_argument("workspace")
        if name=="history":
            sub.add_argument("--anchor",type=int);sub.add_argument("--before",type=int)
            sub.add_argument("--limit",type=int,default=20)
        if name in ("receipt","export"):sub.add_argument("receipt_id")
        if name=="export":sub.add_argument("output")
        if name=="demo-request":
            sub.add_argument("operation_id")
            sub.add_argument("--story",choices=["baseline","revision","invalid","conflict","conditional"],default="baseline")
            sub.add_argument("--budget",type=int,default=10000)
    for name in ("preview","commit"):
        sub=cmds.add_parser(name);sub.add_argument("database");sub.add_argument("request")
        if name=="commit":sub.add_argument("preview_id")
    sub=cmds.add_parser("verify");sub.add_argument("archive");sub.add_argument("--expected-head")
    a=p.parse_args(argv)
    try:
        if a.cmd=="verify":
            output(verify_archive(bounded_read(a.archive,MAX_ARCHIVE_BYTES),a.expected_head));return 0
        if a.cmd=="init":
            s=Store.initialize(a.database);output(s.create(a.workspace));return 0
        s=Store(a.database)
        if a.cmd=="head":output(s.head(a.workspace))
        elif a.cmd=="history":output(s.history(a.workspace,a.anchor,a.before,a.limit))
        elif a.cmd=="receipt":output(s.get_receipt(a.workspace,a.receipt_id))
        elif a.cmd=="demo-request":output(demo_request(s,a.workspace,a.operation_id,a.story,a.budget))
        elif a.cmd=="preview":output(s.preview(request(a.request)))
        elif a.cmd=="commit":output(s.commit(request(a.request),a.preview_id))
        elif a.cmd=="export":
            data=export_prefix(s,a.workspace,a.receipt_id)
            # Never overwrite any existing file or follow a preexisting link.
            with Path(a.output).open("xb") as f:f.write(data)
            output({"archive":str(a.output),"bytes":len(data),"head":a.receipt_id})
        return 0
    except (ContractError,StoreError,ArchiveError,OSError) as e:
        print(json.dumps({"error":type(e).__name__,"message":str(e)},ensure_ascii=True),file=sys.stderr)
        return 2

if __name__=="__main__":raise SystemExit(main())
