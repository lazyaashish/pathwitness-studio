"""Run a clean installed-wheel CLI/HTTP journey from outside source checkout."""
import argparse
from email.parser import BytesParser
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlencode
import zipfile

FILES={"pathwitness/__init__.py","pathwitness/__main__.py","pathwitness/archive.py",
       "pathwitness/checker.py","pathwitness/diagnostics.py","pathwitness/fixtures.py",
       "pathwitness/model.py","pathwitness/revisions.py","pathwitness/server.py",
       "pathwitness/solver.py","pathwitness/store.py",
       "pathwitness/web/index.html","pathwitness/web/style.css","pathwitness/web/app.mjs",
       "pathwitness/web/view.mjs","pathwitness/web/render.mjs"}

def run(python,wheel,source):
    with zipfile.ZipFile(wheel) as z:
        names=set(z.namelist())
        assert {n for n in names if n.startswith("pathwitness/")}==FILES
        assert all(z.read(n)==(source/n).read_bytes() for n in FILES)
        assert all(n.startswith("pathwitness/") or n.startswith("pathwitness_studio-0.1.0.dist-info/") for n in names)
        metadata=BytesParser().parsebytes(z.read("pathwitness_studio-0.1.0.dist-info/METADATA"))
        assert metadata.get_all("Provides-Extra")==["browser-test"]
        deps=metadata.get_all("Requires-Dist") or []
        assert len(deps)==1 and deps[0].startswith("playwright") and 'extra == "browser-test"' in deps[0],deps
    with tempfile.TemporaryDirectory(prefix="pathwitness-installed-") as t:
        root=Path(t)
        env={k:v for k,v in __import__("os").environ.items() if k not in ("PYTHONPATH","PYTHONHOME")}
        def cmd(*args):
            p=subprocess.run([str(python),*map(str,args)],cwd=root,env=env,capture_output=True,text=True,timeout=60)
            assert p.returncode==0,p.stdout+p.stderr
            return p.stdout
        assert "site-packages" in cmd("-c","import pathwitness;print(pathwitness.__file__)")
        def cli(*args):return json.loads(cmd("-m","pathwitness",*args))
        db=root/"workshop.sqlite"
        assert cli("init",db,"sample")["generation"]==0
        def review(story,operation):
            req=root/(operation+".json")
            req.write_text(json.dumps(cli("demo-request",db,"sample",operation,"--story",story)))
            p=cli("preview",db,req)
            c=cli("commit",db,req,p["preview_id"])
            assert not c["replayed"]
            assert cli("commit",db,req,p["preview_id"])["replayed"]
            return c
        a=review("baseline","First");b=review("revision","Second")
        assert a["preview"]["status"]=="feasible" and b["preview"]["status"]=="feasible"
        assert b["preview"]["report"]["replay"]["check"]["status"]=="invalid"
        rid=b["receipt_id"];out=root/"prefix.json"
        cli("export",db,"sample",rid,out)
        assert cli("verify",out,"--expected-head",rid)["anchor"]=="matched-external-head"
        with subprocess.Popen([str(python),"-m","pathwitness.server",str(db),"sample","--port","0"],
             cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as server:
            try:
                origin=server.stdout.readline().strip()
                assert origin.startswith("http://127.0.0.1:"),origin
                port=int(origin.rsplit(":",1)[1])
                def request(path,data=None):
                    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
                    try:
                        conn.request("GET" if data is None else "POST",path,
                            body=None if data is None else json.dumps(data).encode(),
                            headers={} if data is None else {"Origin":origin,"Content-Type":"application/json"})
                        r=conn.getresponse();body=r.read()
                        assert r.status==200,(r.status,body[:300])
                        return body
                    finally:conn.close()
                for path,name in [("/","index.html"),("/style.css","style.css"),("/app.mjs","app.mjs"),("/view.mjs","view.mjs"),("/render.mjs","render.mjs")]:
                    assert request(path)==(source/"pathwitness/web"/name).read_bytes()
                assert request("/api/export?id="+rid)==out.read_bytes()
                r=json.loads(request("/api/demo-request?"+urlencode({"story":"conditional","operation":"Third","budget":10000})))
                p=json.loads(request("/api/preview",{"request":r}))
                assert p["preview"]["status"]=="unknown"
                c=json.loads(request("/api/commit",{"request":r,"preview_id":p["preview_id"]}))
                assert not c["replayed"]
                c_id=c["receipt_id"]
                recovered=root/"recovered.json";recovered.write_bytes(request("/api/export?id="+c_id))
                assert cli("verify",recovered,"--expected-head",c_id)["records"]==3
                assert json.loads(request("/api/head"))["generation"]==3
            finally:
                server.terminate();server.communicate(timeout=10)
    return {"wheel_bytes":wheel.stat().st_size,"sha256":hashlib.sha256(wheel.read_bytes()).hexdigest(),
        "wheel_members":len(names),"exact_runtime_files":len(FILES),"cli_receipts":2,
        "http_receipts":1,"verified_prefix_records":3,"exact_web_assets":5,
        "outside_checkout":True}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("python",type=Path);p.add_argument("wheel",type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.python.absolute(),a.wheel.absolute(),Path(__file__).resolve().parents[1]),indent=2))
