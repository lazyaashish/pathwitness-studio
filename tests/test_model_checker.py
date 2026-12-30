import copy,unittest
from pathwitness.model import *
from pathwitness.checker import check
from pathwitness.fixtures import demo

class Contracts(unittest.TestCase):
    def test_reordering_is_identity_preserving(self):
        c,x,w=demo();r=revision(c);c["courses"].reverse();c["requirements"].reverse()
        self.assertEqual(revision(c),r)
        self.assertEqual(check(c,x,w)["status"],"feasible")
    def test_invalid_catalogs(self):
        for mutation in (
            lambda c:c["courses"].append(c["courses"][0]),
            lambda c:c["courses"][0].__setitem__("credits",True),
            lambda c:c["courses"][0].__setitem__("unknown",c["courses"][0]["offered"]),
            lambda c:c["courses"][0].__setitem__("prerequisites",[{"id":"self","any_of":[c["courses"][0]["id"]]}]),
            lambda c:c["courses"][0].__setitem__("prerequisites",[{"id":"absent","any_of":["NoCourse"]}]),
            lambda c:c.__setitem__("unknown","bad")):
            c,_,_=demo();mutation(c)
            with self.assertRaises(ContractError):catalog(c)
    def test_json_reject_duplicates_bool_and_nonfinite(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'\xff',b''):
            with self.assertRaises(ContractError):decode(raw)
        with self.assertRaises(ContractError):integer(False,0,1)
    def test_context_identity_and_duplicate_locks(self):
        c,x,_=demo();x["catalog_revision"]="0"*64
        with self.assertRaises(ContractError):context(x,c)
        c,x,_=demo();x["locked"]=[{"course":"Design","term":1},{"course":"Design","term":2}]
        with self.assertRaises(ContractError):context(x,c)

class WitnessTests(unittest.TestCase):
    def codes(self,r):return {i["code"] for i in r["issues"]}
    def ucodes(self,r):return {i["code"] for i in r["uncertainties"]}
    def refresh(self,c,x,w):
        x["catalog_revision"]=revision(c);x=context(x,catalog(c))
        w["catalog_revision"]=revision(c);w["context_id"]=digest(x)
        return c,x,w
    def test_feasible_exact_witness(self):
        c,x,w=demo();r=check(c,x,w)
        self.assertEqual(r["status"],"feasible");self.assertEqual(r["total_credits"],12)
        self.assertEqual([t["credits"] for t in r["terms"]],[3,3,3])
        self.assertEqual([v["confirmed_credits"] for v in r["requirements"]],[3,3])
    def test_stale_id_never_valid(self):
        c,x,w=demo();c["name"]="Changed";x["catalog_revision"]=revision(c)
        self.assertEqual(self.codes(check(c,x,w)),{"stale-witness-identity"})
    def test_same_term_prerequisite_and_not_offered(self):
        c,x,w=demo();w["schedule"][0]["term"]=3
        r=check(c,x,w);self.assertEqual(r["status"],"invalid")
        self.assertTrue({"prerequisite-not-earlier","course-not-offered"}<=self.codes(r))
    def test_or_alternative_must_be_earlier(self):
        c,x,w=demo();x["completed"]=[];w["schedule"].append({"course":"Bridge","term":2})
        c,x,w=self.refresh(c,x,w)
        self.assertIn("prerequisite-not-earlier",self.codes(check(c,x,w)))
        w["schedule"][-1]["term"]=1;x["term_caps"][0]=6;c,x,w=self.refresh(c,x,w)
        self.assertEqual(check(c,x,w)["status"],"feasible")
    def test_double_count_and_duplicate_course(self):
        c,x,w=demo();w["allocations"].append({"course":"Studio","requirement":"Reflection"})
        w["schedule"].append({"course":"Writing","term":2})
        r=check(c,x,w);self.assertTrue({"double-count-allocation","duplicate-course"}<=self.codes(r))
    def test_lock_cap_exclusion_missing_mandatory(self):
        c,x,w=demo();x["locked"]=[{"course":"Design","term":1}];x["term_caps"][0]=0
        x["excluded"]=["Studio"];c,x,w=self.refresh(c,x,w)
        self.assertTrue({"lock-not-satisfied","term-credit-cap","excluded-course"}<=self.codes(check(c,x,w)))
        w["schedule"]=[v for v in w["schedule"] if v["course"]!="Studio"]
        self.assertTrue({"mandatory-course-missing","total-credit-shortfall","allocation-course-not-taken"}<=self.codes(check(c,x,w)))
    def test_unknown_offering_never_feasible(self):
        c,x,w=demo();w["schedule"][2]={"course":"Fieldwork","term":3}
        w["allocations"][1]={"course":"Fieldwork","requirement":"Reflection"}
        r=check(c,x,w);self.assertEqual(r["status"],"unknown")
        self.assertEqual(self.ucodes(r),{"offering-unknown"})
    def test_revision_scoped_pending_revoked_expired_substitution(self):
        c,x,w=demo();w["schedule"][2]={"course":"Analysis","term":2}
        w["allocations"][1]={"course":"Analysis","requirement":"Reflection"}
        for status,until,rev,expected,code in [
            ("approved",2,revision(c),"feasible",None),
            ("pending",2,revision(c),"unknown","pending-substitution"),
            ("revoked",2,revision(c),"invalid","revoked-substitution"),
            ("approved",1,revision(c),"invalid","expired-substitution"),
            ("approved",3,"0"*64,"invalid","stale-substitution")]:
            x["substitutions"]=[{"id":"x","catalog_revision":rev,"course":"Analysis",
                "requirement":"Reflection","valid_through_term":until,"status":status}]
            c,x,w=self.refresh(c,x,w);r=check(c,x,w);self.assertEqual(r["status"],expected)
            if code:self.assertIn(code,self.codes(r)|self.ucodes(r))
    def test_unknown_course_and_outside_horizon(self):
        c,x,w=demo();w["schedule"].append({"course":"MadeUp","term":1});w["schedule"][0]["term"]=4
        r=check(c,x,w);self.assertTrue({"unknown-course","term-out-of-horizon"}<=self.codes(r))

if __name__=="__main__":unittest.main()
