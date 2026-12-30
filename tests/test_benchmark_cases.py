"""Check the analytic fixture semantics independent of wall-clock timing."""
import unittest
from tools.benchmark import small, large, overlapping, verify
from pathwitness.solver import solve
from reference_oracle import oracle

class BenchmarkCases(unittest.TestCase):
    def test_paired_oracle_with_counters(self):
        for kind in ("feasible","infeasible","conditional"):
            c,x=small(6,kind)
            expected="unknown" if kind=="conditional" else kind
            counts={}
            self.assertEqual(oracle(c,x,counts),expected)
            self.assertGreater(counts["term_assignments"],0)
            if kind!="feasible":
                self.assertEqual(counts["term_assignments"],3**6)
            self.assertEqual(counts["allocation_assignments"]==0,kind=="infeasible")
            verify(c,x,solve(c,x),expected)

    def test_full_size_fixture_analytic_status_and_one_node_limit(self):
        for kind in ("feasible","infeasible","conditional"):
            c,x=large(kind)
            self.assertEqual(len(c["courses"]),24)
            self.assertEqual(c["term_count"],6)
            self.assertEqual(c["min_total_credits"],24)
            status="unknown" if kind=="conditional" else kind
            verify(c,x,solve(c,x),status)
            low=solve(c,x,1)
            self.assertEqual((low["status"],low["reason"],low["nodes"]),("unknown","node-budget",1))

    def test_overlap_cannot_count_same_course_twice(self):
        c,x=overlapping("infeasible")
        self.assertEqual(len(c["requirements"][0]["eligible"]),5)
        self.assertEqual(c["requirements"][0]["min_courses"]+c["requirements"][1]["min_courses"],6)
        verify(c,x,solve(c,x),"infeasible")
        c,x=overlapping("feasible")
        r=solve(c,x)
        verify(c,x,r,"feasible")
        self.assertEqual(len({a["course"] for a in r["witness"]["allocations"]}),8)
