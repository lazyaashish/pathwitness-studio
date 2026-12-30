import copy,json,os,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pathwitness.fixtures import demo
from pathwitness.model import catalog,context,digest,canonical,ContractError
from pathwitness.store import Store,StoreError,StaleHead,OperationConflict,CapacityError,CorruptStore

CHILD = r'''
import json,os,sys
from pathlib import Path
from pathwitness.store import Store,StaleHead,OperationConflict
db,request,stage=sys.argv[1:]
d=json.loads(Path(request).read_text())
s=Store(db)
if stage=="before":s._before_commit=lambda:os._exit(71)
if stage=="after":s._after_commit=lambda:os._exit(72)
try:
    r=s.commit(d["request"],d["preview_id"])
    print(json.dumps({"outcome":"replayed" if r["replayed"] else "committed","receipt":r["receipt_id"]}),flush=True)
except (StaleHead,OperationConflict) as e:
    print(json.dumps({"outcome":type(e).__name__}),flush=True)
'''

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name);self.path=self.root/"local.db"
        self.s=Store.initialize(self.path);self.s.create("Workshop")
    def request(self,op="First",mode="solve",cat=None,ctx=None,plan=None,head=None):
        c,x,w=demo();h=head or self.s.head("Workshop")
        return {"format":"pathwitness-commit-v1","workspace":"Workshop","operation_id":op,
                 "expected_generation":h["generation"],"expected_head":h["head"],
                 "catalog":cat if cat is not None else c,"context":ctx if ctx is not None else x,
                 "mode":mode,"node_budget":1000,"witness":plan}
    def save(self,r):
        p=self.s.preview(r)
        return self.s.commit(r,p["preview_id"])
    def counts(self):
        with sqlite3.connect(self.path) as db:
            return tuple(db.execute("SELECT count(*) FROM "+table).fetchone()[0] for table in ("objects","receipts","workspaces"))
    def child(self,r,p,stage):
        name=self.root/(r["operation_id"]+".json")
        name.write_text(json.dumps({"request":r,"preview_id":p}))
        return subprocess.Popen([sys.executable,"-c",CHILD,str(self.path),str(name),stage],
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    def finish(self,p):
        out,err=p.communicate(timeout=15)
        self.assertFalse(err,err)
        return p.returncode,json.loads(out) if out else None
    def test_preview_is_read_only_and_retry_after_reopen(self):
        r=self.request();before=self.counts()
        p=self.s.preview(r)
        self.assertEqual(before,self.counts())
        self.assertEqual(p,self.s.preview(r))
        v=self.s.commit(r,p["preview_id"])
        after=self.counts()
        self.assertFalse(v["replayed"])
        self.assertEqual(v["receipt"]["status"],"feasible")
        self.assertEqual(after[1],1)
        s=Store(self.path)
        replay=s.commit(r,p["preview_id"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["receipt_id"],v["receipt_id"])
        self.assertEqual(after,self.counts())
        self.assertEqual(s.get_receipt("Workshop",v["receipt_id"])["preview"],v["preview"])
    def test_invalid_and_forged_preview_no_effect(self):
        r=self.request();p=self.s.preview(r);before=self.counts()
        with self.assertRaises(OperationConflict):self.s.commit(r,"0"*64)
        r["context"]["catalog_revision"]="0"*64
        with self.assertRaises(ContractError):self.s.commit(r,p["preview_id"])
        self.assertEqual(before,self.counts())
    def test_stale_and_aba(self):
        first=self.request("First");second=self.request("Second")
        a=self.s.preview(first);b=self.s.preview(second)
        v=self.s.commit(first,a["preview_id"]);before=self.counts()
        with self.assertRaises(StaleHead):self.s.commit(second,b["preview_id"])
        self.assertEqual(before,self.counts())
        # Same catalog/context again is a distinct generation; stale request
        # against the former head is not accepted, even with identical inputs.
        stale=self.request("Stale")
        sp=self.s.preview(stale)
        later=self.save(self.request("Later"))
        self.assertEqual(v["receipt"]["catalog_revision"],later["receipt"]["catalog_revision"])
        self.assertEqual(v["receipt"]["context_id"],later["receipt"]["context_id"])
        self.assertNotEqual(v["receipt_id"],later["receipt_id"])
        with self.assertRaises(StaleHead):self.s.commit(stale,sp["preview_id"])
        self.assertTrue(self.s.commit(first,a["preview_id"])["replayed"])
    def test_operation_conflict(self):
        r=self.request();p=self.s.preview(r);self.s.commit(r,p["preview_id"])
        changed={**r,"node_budget":100}
        before=self.counts()
        with self.assertRaises(OperationConflict):self.s.commit(changed,p["preview_id"])
        with self.assertRaises(OperationConflict):self.s.commit(r,"1"*64)
        self.assertEqual(before,self.counts())
    def test_rollback_exception_and_capacity(self):
        r=self.request();p=self.s.preview(r);before=self.counts()
        with patch.object(self.s,"_before_commit",side_effect=RuntimeError("test fault")):
            with self.assertRaises(RuntimeError):self.s.commit(r,p["preview_id"])
        self.assertEqual(before,self.counts())
        with patch("pathwitness.store.MAX_TOTAL_BYTES",5):
            with self.assertRaises(CapacityError):self.s.commit(r,p["preview_id"])
        self.assertEqual(before,self.counts())
        self.assertEqual(self.s.head("Workshop")["generation"],0)
        self.s.commit(r,p["preview_id"])
    def test_actual_process_exit_before_and_after_commit(self):
        r=self.request();p=self.s.preview(r)["preview_id"];before=self.counts()
        code,_=self.finish(self.child(r,p,"before"));self.assertEqual(code,71)
        self.assertEqual(Store(self.path).head("Workshop")["generation"],0)
        self.assertEqual(self.counts(),before)
        code,_=self.finish(self.child(r,p,"after"));self.assertEqual(code,72)
        self.assertEqual(Store(self.path).head("Workshop")["generation"],1)
        self.assertTrue(Store(self.path).commit(r,p)["replayed"])
        self.assertEqual(self.counts()[1],1)
    def test_concurrent_different_operations_and_exact_retry(self):
        a=self.request("Alpha");b=self.request("Beta")
        pa=self.s.preview(a)["preview_id"];pb=self.s.preview(b)["preview_id"]
        procs=[self.child(r,p,"normal") for r,p in [(a,pa),(b,pb)]]
        vals=[self.finish(v)[1] for v in procs]
        self.assertEqual(sorted(v["outcome"] for v in vals),["StaleHead","committed"])
        self.assertEqual(self.counts()[1],1)
        r=self.request("Same");pid=self.s.preview(r)["preview_id"]
        procs=[self.child(r,pid,"normal"),self.child(r,pid,"normal")]
        vals=[self.finish(v)[1] for v in procs]
        self.assertEqual(sorted(v["outcome"] for v in vals),["committed","replayed"])
        self.assertEqual(vals[0]["receipt"],vals[1]["receipt"])
        self.assertEqual(self.counts()[1],2)
    def test_check_invalid_preserved_but_not_selected(self):
        c,x,w=demo();w["schedule"][0]["term"]=3
        v=self.save(self.request(mode="check",plan=w))
        self.assertEqual(v["preview"]["status"],"invalid")
        self.assertIsNone(v["preview"]["selected_witness"])
        self.assertEqual(v["receipt"]["witness_id"],None)
        with self.assertRaises(ContractError):self.s.preview(self.request("Next","compare"))
    def test_compare_revisions_and_diagnose(self):
        self.save(self.request())
        c,x,_=demo()
        next(i for i in c["courses"] if i["id"]=="Writing")["offered"]=[2,3]
        c=catalog(c);x["catalog_revision"]=digest(c)
        v=self.save(self.request("Compare","compare",c,x))
        self.assertEqual(v["preview"]["report"]["replay"]["check"]["status"],"invalid")
        self.assertEqual(v["receipt"]["status"],"feasible")
        x["term_caps"]=[0,0,0]
        v=self.save(self.request("Explain","diagnose",c,x))
        self.assertEqual(v["receipt"]["status"],"infeasible")
        self.assertEqual(v["preview"]["report"]["status"],"subset-minimal-context-conflict")
    def test_stable_history_anchor(self):
        for i in range(6):self.save(self.request("Op"+str(i)))
        a=self.s.history("Workshop",limit=2)
        self.assertEqual(a["anchor"],6)
        self.assertEqual([v["receipt"]["generation"] for v in a["items"]],[6,5])
        self.save(self.request("New"))
        b=self.s.history("Workshop",anchor=a["anchor"],before=a["next_before"],limit=2)
        self.assertEqual([v["receipt"]["generation"] for v in b["items"]],[4,3])
        self.assertEqual(b["current_head"]["generation"],7)
        d=self.s.history("Workshop",anchor=a["anchor"],before=b["next_before"],limit=2)
        self.assertEqual([v["receipt"]["generation"] for v in d["items"]],[2,1])
        self.assertIsNone(d["next_before"])
    def test_corruption_and_workspace_isolation(self):
        v=self.save(self.request())
        self.s.create("Other")
        with self.assertRaises(StoreError):self.s.get_receipt("Other",v["receipt_id"])
        with sqlite3.connect(self.path) as db:
            oid=v["receipt"]["preview_id"]
            data=db.execute("SELECT payload FROM objects WHERE id=?",(oid,)).fetchone()[0]
            # Same-length alteration not detected by length alone.
            db.execute("UPDATE objects SET payload=? WHERE id=?",(data.replace(b'"feasible"',b'"unknown!"',1),oid))
        with self.assertRaises(CorruptStore):self.s.get_receipt("Workshop",v["receipt_id"])
        with self.assertRaises(CorruptStore):self.s.preview(self.request("Next"))
    def test_existing_unrelated_db_untouched(self):
        p=self.root/"other.db"
        with sqlite3.connect(p) as db:db.execute("CREATE TABLE original(id INTEGER)")
        with self.assertRaises(StoreError):Store.initialize(p)
        with sqlite3.connect(p) as db:self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(),[("original",)])
if __name__=="__main__":unittest.main()
