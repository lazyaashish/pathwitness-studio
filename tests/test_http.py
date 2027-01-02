import http.client
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys
import tempfile
import unittest
from urllib.parse import urlencode
from pathwitness.archive import verify_archive
from pathwitness.store import Store

class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"demo.db"
        Store.initialize(self.db).create("Workshop")
        Store(self.db).create("Other")
        self.proc=subprocess.Popen([sys.executable,"-m","pathwitness.server",str(self.db),"Workshop","--port","0"],
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.addCleanup(self.stop)
        self.origin=self.proc.stdout.readline().strip()
        self.assertTrue(self.origin.startswith("http://127.0.0.1:"))
        self.port=int(self.origin.rsplit(":",1)[1])
    def stop(self):
        self.proc.terminate()
        try:self.proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:self.proc.kill();self.proc.communicate()
    def req(self,method,path,data=None,headers=None,raw=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
        h={} if method=="GET" else {"Origin":self.origin,"Content-Type":"application/json"}
        h.update(headers or {})
        try:
            conn.request(method,path,json.dumps(data).encode() if data is not None else raw,h)
            r=conn.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:conn.close()
    def j(self,method,path,data=None,expected=200,**kw):
        status,headers,body=self.req(method,path,data,**kw)
        self.assertEqual(status,expected,body[:1000]);return json.loads(body)
    def demo(self,story,operation,budget=10000):
        return self.j("GET","/api/demo-request?"+urlencode({"story":story,"operation":operation,"budget":budget}))
    def preview(self,r):
        return self.j("POST","/api/preview",{"request":r})
    def save(self,r,p):
        return self.j("POST","/api/commit",{"request":r,"preview_id":p["preview_id"]})
    def test_full_story_export_retry(self):
        r=self.demo("baseline","First"); p=self.preview(r)
        self.assertEqual(p["preview"]["status"],"feasible")
        self.assertEqual(self.j("GET","/api/head")["generation"],0)
        a=self.save(r,p);self.assertFalse(a["replayed"])
        self.assertTrue(self.save(r,p)["replayed"])
        r2=self.demo("revision","Second");p2=self.preview(r2)
        self.assertEqual(p2["preview"]["report"]["replay"]["check"]["status"],"invalid")
        self.assertEqual(p2["preview"]["status"],"feasible")
        b=self.save(r2,p2);rid=b["receipt_id"]
        self.assertEqual(self.j("GET","/api/receipt?id="+rid)["preview"],p2["preview"])
        status,h,body=self.req("GET","/api/export?id="+rid)
        self.assertEqual(status,200);self.assertIn("attachment",h["Content-Disposition"])
        verified=verify_archive(body,rid)
        self.assertEqual(verified["head"],rid)
        self.assertEqual(self.j("GET","/api/head")["generation"],2)
    def test_conflict_conditional_budget_invalid(self):
        for story,budget,want in [("conflict",10000,"infeasible"),("conditional",10000,"unknown"),("baseline",1,"unknown"),("invalid",10000,"invalid")]:
            r=self.demo(story,"Op"+story,budget);p=self.preview(r)
            self.assertEqual(p["preview"]["status"],want)
            self.save(r,p)
        self.assertEqual(self.j("GET","/api/head")["generation"],4)
    def test_portable_prefix_budget_error_is_definite_and_history_stays_exportable(self):
        saved=[]
        for n in range(2):
            r=self.demo("baseline","High"+str(n),1_000_000);saved.append(self.save(r,self.preview(r)))
        rid=saved[-1]["receipt_id"]
        old=self.req("GET","/api/export?id="+rid)[2]
        self.assertEqual(verify_archive(old,rid)["declared_replay_budget"],2_000_000)
        r=self.demo("baseline","Over",1);p=self.preview(r)
        error=self.j("POST","/api/commit",{"request":r,"preview_id":p["preview_id"]},expected=413)
        self.assertEqual(error["error"],"CapacityError")
        self.assertIn("Nothing saved",error["message"])
        head=self.j("GET","/api/head");self.assertEqual((head["generation"],head["head"]),(2,rid))
        self.assertEqual(self.req("GET","/api/export?id="+rid)[2],old)
        check=self.demo("invalid","ExplicitCheck",1_000_000)
        c=self.save(check,self.preview(check));self.assertEqual(c["receipt"]["generation"],3)
        data=self.req("GET","/api/export?id="+c["receipt_id"])[2]
        self.assertEqual(verify_archive(data,c["receipt_id"])["declared_replay_budget"],2_000_000)
    def test_corrupt_older_evidence_rejects_commit_with_no_database_mutation(self):
        a=self.demo('baseline','First');first=self.save(a,self.preview(a))
        b=self.demo('baseline','Second');second=self.save(b,self.preview(b))
        next_request=self.demo('baseline','Third');preview=self.preview(next_request)
        oid=first['receipt']['preview_id']
        with sqlite3.connect(self.db) as conn:
            body=conn.execute('SELECT payload FROM objects WHERE id=?',(oid,)).fetchone()[0]
            changed=body.replace(b'pathwitness-preview-v1',b'pathwitness-preview-v2',1)
            self.assertNotEqual(changed,body)
            conn.execute('UPDATE objects SET payload=? WHERE id=?',(changed,oid))
            def snap(): return [conn.execute('SELECT * FROM '+t+' ORDER BY 1,2').fetchall() for t in ('objects','workspaces','receipts')]
            conn.commit(); before=snap()
        result=self.j('POST','/api/commit',{'request':next_request,'preview_id':preview['preview_id']},expected=500)
        self.assertEqual(result['error'],'CorruptStore')
        self.assertEqual(self.j('GET','/api/head')['head'],second['receipt_id'])
        with sqlite3.connect(self.db) as fresh:
            self.assertEqual([fresh.execute('SELECT * FROM '+t+' ORDER BY 1,2').fetchall() for t in ('objects','workspaces','receipts')],before)
            fresh.execute('UPDATE objects SET payload=? WHERE id=?',(body,oid))
        self.assertEqual(self.save(next_request,preview)['receipt']['generation'],3)

    def test_concurrent_stale_and_stable_history(self):
        r=self.demo("baseline","Old");p=self.preview(r)
        a=self.demo("baseline","New");self.save(a,self.preview(a))
        self.j("POST","/api/commit",{"request":r,"preview_id":p["preview_id"]},expected=409)
        for n in range(3):
            r=self.demo("baseline","Next"+str(n));self.save(r,self.preview(r))
        page=self.j("GET","/api/history?limit=2")
        r=self.demo("baseline","Last");self.save(r,self.preview(r))
        old=self.j("GET",f"/api/history?limit=2&anchor={page['anchor']}&before={page['next_before']}")
        self.assertEqual([x["receipt"]["generation"] for x in old["items"]],[2,1])
        self.assertEqual(old["current_head"]["generation"],5)
    def test_origin_host_routes_and_payloads(self):
        for headers in [{"Host":"example.invalid"},{"Origin":"https://example.invalid"},{"Origin":""}]:
            self.j("POST","/api/preview",{},expected=403,headers=headers)
        self.j("GET","/api/head",expected=403,headers={"Host":"localhost"})
        self.j("GET","/api/head",expected=403,headers={"Origin":"null"})
        self.j("GET","/api/history?limit=1&limit=2",expected=400)
        self.j("GET","/api/history?limit=-2",expected=400)
        self.j("GET","/api/demo-request?story=bad&operation=One",expected=400)
        self.j("GET","/../store.py",expected=404)
        self.j("GET","/api/head",expected=400,headers={"Transfer-Encoding":"chunked"})
        self.j("POST","/api/preview",expected=400,raw=b'{"request":{},"request":{}}')
        self.j("POST","/api/preview",{},expected=400,headers={"Content-Type":"text/plain"})
        self.j("POST","/api/preview",expected=400,raw=b" "*262145)
        r=self.demo("baseline","OtherReq");r["workspace"]="Other"
        self.j("POST","/api/preview",{"request":r},expected=403)
        self.assertEqual(Store(self.db).head("Other")["generation"],0)
        self.assertEqual(self.j("GET","/api/head")["generation"],0)
    def test_queryless_and_malformed_queries(self):
        # Python 3.10's strict parser rejects empty input; the server must
        # accept queryless routes without relaxing validation of nonempty queries.
        self.assertEqual(self.j("GET","/api/head")["generation"],0)
        self.assertEqual(self.j("GET","/api/history")["current_head"]["generation"],0)
        self.j("GET","/api/history?limit",expected=400)
        self.j("GET","/api/history?limit=1&&before=2",expected=400)
        self.j("GET","/api/demo-request",expected=400)
        self.j("GET","/api/head?unknown=1",expected=400)
        self.j("GET","/api/head?&",expected=400)

    def test_static_assets_and_csp(self):
        for path in ("/","/style.css","/app.mjs","/view.mjs","/render.mjs"):
            status,h,b=self.req("GET",path)
            self.assertEqual(status,200);self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
            self.assertEqual(h["X-Content-Type-Options"],"nosniff")
            self.assertNotIn("Access-Control-Allow-Origin",h)
            self.assertGreater(len(b),200)
        self.assertNotIn(b"innerHTML",self.req("GET","/app.mjs")[2])
