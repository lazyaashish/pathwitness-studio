"""Generate each finite demonstration state and every evidence prefix from the real engine."""
from __future__ import annotations
import argparse
from pathlib import Path
import tempfile
from pathwitness.store import Store,StaleHead
from pathwitness.archive import export_prefix,verify_archive
from pathwitness.__main__ import demo_request
from pathwitness.model import canonical,digest
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
STORIES = (
    ("revision", "A revision invalidates yesterday's choices", "Save a checked baseline, change the catalog, and examine same-choice replay versus a new witness."),
    ("conflict", "Why no feasible plan exists", "Relax only explicit context restrictions; see independently checked hypothetical witnesses."),
    ("conditional", "Unknown offering is not an approval", "A possible but conditional plan cannot establish a definite result."),
    ("budget", "One node is not a proof", "Bound the search, then compare a larger budget on the same inputs."),
    ("invalid", "Reject a contradictory witness", "Save rejected evidence without selecting a plan."),
    ("stale", "Two reviewers, one saved head", "Preview, simulate another review saving first, then reject the stale save and re-preview."),
)

def generate():
    files={}
    scenes={}
    with tempfile.TemporaryDirectory() as temp:
        for sid,title,desc in STORIES:
            s=Store.initialize(Path(temp)/(sid+".sqlite"));name="Workshop";s.create(name)
            states={};edges={};seq=0
            def snapshot(key,message,request=None,preview=None,receipt=None,action=None):
                hist=s.history(name,limit=20)
                packs=[]
                for entry in hist["items"]:
                    rid=entry["receipt_id"];raw=export_prefix(s,name,rid)
                    verified=verify_archive(raw,rid)
                    if verified["head"]!=rid:raise AssertionError("wrong anchor")
                    path=f"packs/{sid}-{entry['receipt']['generation']}.json"
                    if path in files and files[path]!=raw:raise AssertionError("pack changed")
                    files[path]=raw
                    packs.append({"id":rid,"generation":entry["receipt"]["generation"],
                                  "status":entry["receipt"]["status"],"mode":entry["receipt"]["mode"],"path":path})
                states[key]={"message":message,"head":hist["current_head"],"history":packs,
                             "request":request,"preview":preview,"receipt_id":receipt,"action":action}
                return key
            def edge(a,label,b):edges.setdefault(a,[]).append({"label":label,"to":b})
            def prepare(story,budget=10000):
                nonlocal seq
                seq+=1
                req=demo_request(s,name,"Review"+str(seq),story,budget)
                p=s.preview(req)
                return req,p
            def preview(key,source,story,budget=10000,label="Preview"):
                req,p=prepare(story,budget)
                snapshot(key,"Read-only preview. Workspace unchanged.",req,p["preview"],action="preview")
                edge(source,label,key);return req,p
            def save(key,source,req,p,label="Save exact review"):
                r=s.commit(req,p["preview_id"])
                snapshot(key,"Saved immutable review. No academic action performed.",r["request"],r["preview"],r["receipt_id"],"replay" if r["replayed"] else "commit")
                edge(source,label,key);return r
            snapshot("start","No review has been saved. Choose the next step.")
            if sid=="revision":
                r,p=preview("baseline_preview","start","baseline",label="Preview original catalog")
                save("baseline_saved","baseline_preview",r,p)
                r,p=preview("revision_preview","baseline_saved","revision",label="Retest changed catalog")
                save("revision_saved","revision_preview",r,p)
                save("replayed","revision_saved",r,p,label="Retry same save")
                states["replayed"]["message"]="Same receipt recovered. Generation remains two; no duplicate review."
            elif sid=="budget":
                r,p=preview("low","start","baseline",1,"Preview with one search node")
                r2,p2=prepare("baseline",10000)
                snapshot("high","New read-only preview with a larger budget; original head is unchanged.",r2,p2["preview"],action="preview")
                edge("low","Retry search with 10,000 nodes","high")
                save("saved","high",r2,p2)
            elif sid=="stale":
                r,p=preview("old","start","baseline",label="Preview review A")
                other,other_p=prepare("baseline")
                result=s.commit(other,other_p["preview_id"])
                snapshot("other_saved","Simulated reviewer B saved first. A still holds its earlier preview.",r,p["preview"],action="intervening-commit")
                edge("old","Reviewer B saves a separate review","other_saved")
                try:s.commit(r,p["preview_id"])
                except StaleHead as e:
                    snapshot("rejected","Stale save rejected: "+str(e),r,p["preview"],action="stale-rejected")
                else:raise AssertionError("stale commit succeeded")
                edge("other_saved","Attempt stale save of A","rejected")
                fresh,fp=preview("fresh","rejected","baseline",label="Preview again at latest head")
                save("saved","fresh",fresh,fp)
            else:
                r,p=preview("preview","start",sid)
                save("saved","preview",r,p)
            for key,state in states.items():
                state["next"]=edges.get(key,[])
            scenes[sid]={"title":title,"description":desc,"start":"start","states":states}
    model={"format":"pathwitness-finite-demo-v1","scenes":scenes}
    files["data.mjs"]=b"// Generated by tools.freeze_demo; real engine outputs.\nexport const demo="+canonical(model)+b";\n"
    # Exact dependency copies, shared between HTTP and finite replay.
    for name in ("style.css","view.mjs","render.mjs"):
        files[name]=(ROOT/"pathwitness/web"/name).read_bytes()
    manifest={"format":"pathwitness-demo-manifest-v1","scenes":len(scenes),
              "states":sum(len(x["states"]) for x in scenes.values()),
              "transitions":sum(len(s["next"]) for x in scenes.values() for s in x["states"].values()),
              "packs":sum(k.startswith("packs/") for k in files),
              "files":{k:{"bytes":len(v),"sha256":hashlib.sha256(v).hexdigest()} for k,v in sorted(files.items())}}
    files["manifest.json"]=canonical(manifest)+b"\n"
    return files,manifest

def main():
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");args=p.parse_args()
    files,manifest=generate();root=ROOT/"demo"
    if args.check:
        for key,raw in files.items():
            if (root/key).read_bytes()!=raw:raise SystemExit("Demo differs: "+key)
        actual={p.relative_to(root).as_posix() for p in (root/"packs").rglob("*") if p.is_file()}
        if actual!={k for k in files if k.startswith("packs/")}:raise SystemExit("Unexpected archive inventory")
    else:
        for key,raw in files.items():
            path=root/key;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    print(json.dumps({k:manifest[k] for k in ("scenes","states","transitions","packs")},sort_keys=True))

if __name__=="__main__":main()
