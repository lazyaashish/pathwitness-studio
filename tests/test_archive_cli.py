import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pathwitness.archive import verify_archive,export_prefix,ArchiveError,ArchiveLimit
from pathwitness.model import canonical,digest,catalog
from pathwitness.store import Store
from pathwitness.__main__ import demo_request

class Archives(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name);self.db=self.root/"test.db"
        self.s=Store.initialize(self.db);self.s.create("Workshop")
    def save(self,story,name):
        r=demo_request(self.s,"Workshop",name,story,10000)
        return self.s.commit(r,self.s.preview(r)["preview_id"])
    def one(self):
        v=self.save("baseline","Base")
        return v,export_prefix(self.s,"Workshop",v["receipt_id"])
    def test_whole_chain_and_anchor(self):
        a=self.save("baseline","Base")
        b=self.save("revision","Revision")
        c=self.save("conflict","Conflict")
        d=self.save("conditional","Conditional")
        e=self.save("invalid","Rejected")
        data=export_prefix(self.s,"Workshop",e["receipt_id"])
        self.assertEqual(data,export_prefix(Store(self.db),"Workshop",e["receipt_id"]))
        r=verify_archive(data)
        self.assertEqual(r["anchor"],"self-consistent-unanchored")
        self.assertEqual([v["status"] for v in r["reviews"]],["feasible","feasible","infeasible","unknown","invalid"])
        self.assertEqual(verify_archive(data,e["receipt_id"])["anchor"],"matched-external-head")
        with self.assertRaises(ArchiveError):verify_archive(data,d["receipt_id"])
        earlier=export_prefix(self.s,"Workshop",b["receipt_id"])
        self.assertEqual(verify_archive(earlier,b["receipt_id"])["records"],2)
        self.assertEqual(self.s.head("Workshop")["head"],e["receipt_id"])
    def test_changed_bytes_and_noncanonical_duplicates(self):
        _,data=self.one()
        obj=json.loads(data);obj["records"][0]["preview"]["status"]="invalid"
        with self.assertRaises(ArchiveError):verify_archive(canonical(obj))
        for bad in (data+b"\n",b'{"format":"x","format":"x"}',b'{"bad":NaN}',b"\xff",b'[]'):
            with self.subTest(bad=bad[:30]):
                with self.assertRaises(ArchiveError):verify_archive(bad)
    def test_semantic_rehash_does_not_pass(self):
        _,data=self.one()
        obj=json.loads(data);row=obj["records"][0]
        # Change a work counter and recompute every affected hash. A naive
        # hash-only verifier would accept this internally consistent forgery.
        row["preview"]["report"]["work"]["schedule_nodes"]+=1
        row["receipt"]["preview_id"]=digest(row["preview"])
        row["receipt_id"]=digest(row["receipt"]);obj["head"]=row["receipt_id"]
        with self.assertRaisesRegex(ArchiveError,"semantic replay"):
            verify_archive(canonical(obj))
    def test_forged_selected_witness_and_rehash(self):
        _,data=self.one()
        obj=json.loads(data);row=obj["records"][0]
        row["preview"]["selected_witness"]["schedule"][0]["term"]=3
        row["receipt"]["witness_id"]=digest(row["preview"]["selected_witness"])
        row["receipt"]["preview_id"]=digest(row["preview"])
        row["receipt_id"]=digest(row["receipt"]);obj["head"]=row["receipt_id"]
        with self.assertRaises(ArchiveError):verify_archive(canonical(obj))
    def test_json_type_coercion_is_not_exact_semantic_equality(self):
        _,data=self.one()
        for value in (True,1.0):
            obj=json.loads(data);row=obj["records"][0]
            row["receipt"]["generation"]=value
            with self.assertRaises(ArchiveError):verify_archive(canonical(obj))
            obj=json.loads(data);row=obj["records"][0]
            self.assertEqual(row["preview"]["report"]["work"]["checked_witnesses"],1)
            row["preview"]["report"]["work"]["checked_witnesses"]=value
            row["receipt"]["preview_id"]=digest(row["preview"])
            row["receipt_id"]=digest(row["receipt"]);obj["head"]=row["receipt_id"]
            with self.assertRaisesRegex(ArchiveError,"semantic replay"):
                verify_archive(canonical(obj))
    def test_missing_parent_reordered_and_duplicate_operation(self):
        self.save("baseline","Base")
        b=self.save("revision","Rev")
        obj=json.loads(export_prefix(self.s,"Workshop",b["receipt_id"]))
        variants=[]
        a=copy.deepcopy(obj);a["records"]=a["records"][1:];variants.append(a)
        a=copy.deepcopy(obj);a["records"].reverse();variants.append(a)
        a=copy.deepcopy(obj);a["records"][1]["request"]["operation_id"]="Base";variants.append(a)
        a=copy.deepcopy(obj);a["head"]="0"*64;variants.append(a)
        for a in variants:
            with self.assertRaises(ArchiveError):verify_archive(canonical(a))
    def test_size_and_work_limits(self):
        _,data=self.one()
        with patch("pathwitness.archive.MAX_ARCHIVE_BYTES",len(data)-1):
            with self.assertRaises(ArchiveLimit):verify_archive(data)
        with patch("pathwitness.archive.MAX_REPLAY_BUDGET",9999):
            with self.assertRaises(ArchiveLimit):verify_archive(data)
        with patch("pathwitness.archive.MAX_OBJECT_BYTES",1):
            with self.assertRaises(ArchiveLimit):verify_archive(data)
    def test_self_consistent_prefix_not_external_authenticity(self):
        a,data=self.one()
        other=Store.initialize(self.root/"alt.db");other.create("Workshop")
        r=demo_request(other,"Workshop","Alternative","baseline",10000)
        b=other.commit(r,other.preview(r)["preview_id"])
        other_bytes=export_prefix(other,"Workshop",b["receipt_id"])
        self.assertEqual(verify_archive(other_bytes)["anchor"],"self-consistent-unanchored")
        with self.assertRaises(ArchiveError):verify_archive(other_bytes,a["receipt_id"])

class CLITest(unittest.TestCase):
    def test_real_cli_full_story(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);db=root/"local.db";archive=root/"review.json"
            def run(*args,expected=0):
                p=subprocess.run([sys.executable,"-m","pathwitness",*map(str,args)],capture_output=True,text=True,timeout=20)
                self.assertEqual(p.returncode,expected,p.stdout+p.stderr)
                return json.loads(p.stdout if expected==0 else p.stderr)
            self.assertEqual(run("init",db,"Workshop")["generation"],0)
            def review(op,story):
                req=root/(op+".json")
                req.write_bytes(canonical(run("demo-request",db,"Workshop",op,"--story",story)))
                p=run("preview",db,req)
                self.assertEqual(run("head",db,"Workshop")["generation"],json.loads(req.read_text())["expected_generation"])
                result=run("commit",db,req,p["preview_id"])
                self.assertFalse(result["replayed"])
                self.assertTrue(run("commit",db,req,p["preview_id"])["replayed"])
                return result
            base=review("First","baseline");second=review("Next","revision")
            self.assertEqual(second["preview"]["report"]["replay"]["check"]["status"],"invalid")
            self.assertEqual(second["receipt"]["status"],"feasible")
            self.assertEqual(run("history",db,"Workshop","--limit",1)["next_before"],2)
            self.assertEqual(run("receipt",db,"Workshop",base["receipt_id"])["receipt"]["status"],"feasible")
            run("export",db,"Workshop",second["receipt_id"],archive)
            self.assertEqual(run("verify",archive,"--expected-head",second["receipt_id"])["records"],2)
            original=archive.read_bytes()
            run("export",db,"Workshop",second["receipt_id"],archive,expected=2)
            self.assertEqual(archive.read_bytes(),original)
            self.assertEqual(run("verify",archive,"--expected-head","0"*64,expected=2)["error"],"ArchiveError")

if __name__=="__main__":unittest.main()
