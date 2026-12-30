import unittest
from pathwitness.diagnostics import explain
from pathwitness.solver import solve
from pathwitness.checker import check
from test_solver import pair,course,group,randomized
from reference_oracle import oracle
from pathwitness.model import digest

class DiagnosticTests(unittest.TestCase):
    def test_lock_plus_cap_conflict(self):
        c,x=pair([course("A",credit=3,offered=[1,2])],mandatory=["A"],
                 caps=[0,3],locks=[{"course":"A","term":1}])
        r=explain(c,x)
        self.assertEqual(r["status"],"subset-minimal-context-conflict")
        self.assertTrue(r["subset_minimal"])
        retained=[r["restrictions"][i] for i in r["retained"]]
        self.assertEqual({a["kind"] for a in retained},{"locked-term","term-cap"})
        self.assertEqual(len(retained),2)
        self.assertEqual(r["reduced_search"]["status"],"infeasible")
        for v in r["removal_witnesses"]:
            self.assertEqual(check(c,v["context"],v["witness"]),v["check"])
            self.assertEqual(v["check"]["status"],"feasible")
    def test_empty_core_when_base_model_impossible(self):
        c,x=pair([course("A")],[group("U",["A"]),group("V",["A"])],caps=[1,1])
        r=explain(c,x)
        self.assertEqual(r["status"],"base-model-infeasible")
        self.assertEqual(r["retained"],[])
        self.assertTrue(r["subset_minimal"])
        self.assertTrue(r["reduced_search"]["exhausted"])
    def test_conditional_witness_means_relaxation_possible_not_definite(self):
        c,x=pair([course("A",offered=[],unknown=[1])],mandatory=["A"],excluded=["A"])
        r=explain(c,x)
        self.assertEqual(r["status"],"subset-minimal-context-conflict")
        self.assertEqual(r["removal_witnesses"][0]["check"]["status"],"unknown")
    def test_budget_never_claims_minimality_without_witness(self):
        c,x=pair([course("A",credit=3)],mandatory=["A"],caps=[0,3],locks=[{"course":"A","term":1}])
        exact=solve(c,x)
        r=explain(c,x,exact["nodes"])
        self.assertEqual(r["status"],"nonminimal-infeasible-context")
        self.assertFalse(r["subset_minimal"])
        self.assertEqual(r["nodes"],exact["nodes"])
        self.assertTrue(r["unknown_removals"])
    def test_not_infeasible_does_not_fake_core(self):
        for c,x in (pair([course("A")],mandatory=["A"]),
                    pair([course("A",offered=[],unknown=[1])],mandatory=["A"])):
            r=explain(c,x)
            self.assertEqual(r["status"],"not-proven-infeasible")
            self.assertIsNone(r["reduced_search"])
    def test_random_minimality_and_budget(self):
        checked=0
        for seed in range(160):
            c,x=randomized(seed)
            r=explain(c,x,5000)
            self.assertLessEqual(r["nodes"],5000)
            self.assertEqual(r["nodes"],sum(e["nodes"] for e in r["experiments"]))
            if r["reduced_search"] is not None:
                self.assertEqual(oracle(c,r["reduced_context"]),"infeasible")
                self.assertEqual(r["reduced_search"]["context_id"],digest(r["reduced_context"]))
            if r["subset_minimal"]:
                self.assertEqual(len(r["retained"]),len(r["removal_witnesses"]))
                for v in r["removal_witnesses"]:
                    self.assertIn(check(c,v["context"],v["witness"])["status"],("feasible","unknown"))
                    self.assertIn(oracle(c,v["context"]),("feasible","unknown"))
                checked+=1
        self.assertGreater(checked,30)
        print("Independent subset-minimal diagnostic checks:",checked)
if __name__=="__main__":unittest.main()
