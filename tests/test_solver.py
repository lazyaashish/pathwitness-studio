import random,unittest
from collections import Counter
from unittest.mock import patch
from pathwitness.model import catalog,context,digest,ContractError
from pathwitness.fixtures import demo
from pathwitness.solver import solve
from pathwitness.checker import check
from reference_oracle import oracle

def pair(courses,requirements=(),mandatory=(),minimum=0,terms=2,completed=(),
         excluded=(),locks=(),caps=None,subs=()):
    cat=catalog({"format":"pathwitness-catalog-v1","name":"Fixture",
                 "term_count":terms,"courses":list(courses),"requirements":list(requirements),
                 "mandatory":list(mandatory),"min_total_credits":minimum})
    rev=digest(cat)
    ctx=context({"format":"pathwitness-context-v1","catalog_revision":rev,
                 "completed":list(completed),"excluded":list(excluded),
                 "term_caps":list(caps) if caps is not None else [12]*terms,
                 "locked":list(locks),"substitutions":[dict(s,catalog_revision=rev if s.get("catalog_revision") is None else s["catalog_revision"]) for s in subs]},cat)
    return cat,ctx

def course(k,credit=1,offered=(1,2),unknown=(),prereqs=()):
    return {"id":k,"credits":credit,"offered":list(offered),"unknown":list(unknown),
            "prerequisites":[{"id":f"Clause{i}","any_of":list(p)} for i,p in enumerate(prereqs)]}

def group(q,eligible=(),credits=1,n=1):
    return {"id":q,"eligible":list(eligible),"min_credits":credits,"min_courses":n}

def sub(k,q,status="approved",until=2,rev=None):
    return {"id":k+"_"+q,"course":k,"requirement":q,"catalog_revision":rev,
            "status":status,"valid_through_term":until}

def randomized(seed):
    r=random.Random(seed)
    # Non-alphabetical DAG order detects incorrect alphabetical search.
    keys=list("ABCDE")[:r.randrange(2,6)];r.shuffle(keys)
    T=r.randrange(1,4);cs=[]
    for i,k in enumerate(keys):
        offers=[];unknown=[]
        for t in range(1,T+1):
            state=r.randrange(3)
            if state==1:offers.append(t)
            if state==2:unknown.append(t)
        parents=keys[:i]
        clauses=[r.sample(parents,r.randrange(1,len(parents)+1))
                 for _ in range(r.randrange(3))] if parents else []
        cs.append(course(k,r.randrange(1,4),offers,unknown,clauses))
    gs=[group(q,r.sample(keys,r.randrange(len(keys)+1)),r.randrange(4),r.randrange(1,3))
        for q in list("UV")[:r.randrange(3)]]
    done=[k for k in keys if r.random()<.20]
    exclusion=[k for k in keys if k not in done and r.random()<.16]
    locks=[{"course":k,"term":r.randrange(1,T+1)} for k in keys
           if k not in done+exclusion and r.random()<.18]
    mandatory=[k for k in keys if r.random()<.30]
    subs=[sub(k,g["id"],r.choice(["approved","pending","revoked"]),r.randrange(T+1),
              "0"*64 if r.random()<.2 else None)
          for k in keys for g in gs if r.random()<.25]
    return pair(cs,gs,mandatory,r.randrange(8),T,done,exclusion,locks,
                [r.randrange(7) for _ in range(T)],subs)

class SolverTests(unittest.TestCase):
    def assert_solution(self,cat,ctx,expected,budget=100_000):
        r=solve(cat,ctx,budget)
        self.assertEqual(r["status"],expected,r)
        self.assertLessEqual(r["nodes"],budget)
        self.assertEqual(r["nodes"],r["work"]["schedule_nodes"]+r["work"]["allocation_nodes"])
        if r["witness"] is not None:
            self.assertEqual(check(cat,ctx,r["witness"]),r["check"])
            self.assertEqual(r["check"]["status"],expected)
        if expected=="infeasible":
            self.assertTrue(r["exhausted"])
            self.assertIsNone(r["witness"])
        return r

    def test_demo_and_determinism(self):
        c,x,_=demo()
        a=self.assert_solution(c,x,"feasible")
        c["courses"].reverse();c["requirements"].reverse()
        self.assertEqual(solve(c,x),a)

    def test_single_course_cannot_double_count(self):
        c,x=pair([course("A",3)], [group("U",["A"],3),group("V",["A"],3)])
        self.assert_solution(c,x,"infeasible")

    def test_or_clause_and_topological_order(self):
        c,x=pair([course("A",offered=[2],prereqs=[["Z","Y"]]),
                  course("Z",offered=[2]),course("Y",offered=[1])],
                 mandatory=["A"],caps=[1,1])
        r=self.assert_solution(c,x,"feasible")
        self.assertEqual(r["witness"]["schedule"],[{"course":"A","term":2},{"course":"Y","term":1}])
        x["excluded"]=["Y"]
        self.assert_solution(c,x,"infeasible")

    def test_allocation_backtracking(self):
        c,x=pair([course("A"),course("B")],[group("U",["A","B"]),group("V",["A"])],
                 mandatory=["A","B"])
        r=self.assert_solution(c,x,"feasible")
        self.assertEqual(r["witness"]["allocations"],[{"course":"A","requirement":"V"},{"course":"B","requirement":"U"}])

    def test_total_distinct_credits_completed(self):
        c,x=pair([course("A",3),course("B",2)],minimum=5,completed=["A"])
        r=self.assert_solution(c,x,"feasible")
        self.assertEqual(r["check"]["total_credits"],5)
        self.assertEqual([a["course"] for a in r["witness"]["schedule"]],["B"])
        x["excluded"]=["B"]
        self.assert_solution(c,x,"infeasible")

    def test_pending_and_offering_unknown(self):
        c,x=pair([course("A",offered=[],unknown=[1])],
                 [group("U")],mandatory=["A"],subs=[sub("A","U","pending")])
        r=self.assert_solution(c,x,"unknown")
        self.assertEqual(r["reason"],"conditional-only")
        self.assertTrue(r["exhausted"])
        self.assertEqual({i["code"] for i in r["check"]["uncertainties"]},
                         {"offering-unknown","pending-substitution","requirement-awaits-substitution"})
        x["substitutions"][0]["status"]="revoked"
        self.assert_solution(c,x,"infeasible")

    def test_approved_expired_stale_and_completed(self):
        cases=[("approved",2,None,"feasible"),("approved",0,None,"infeasible"),
               ("pending",2,None,"unknown"),("approved",2,"0"*64,"infeasible")]
        for status,until,rev,expected in cases:
            with self.subTest(status=status,until=until,rev=rev):
                c,x=pair([course("A",offered=[1])],[group("U")],
                         subs=[sub("A","U",status,until,rev)])
                self.assert_solution(c,x,expected)
        c,x=pair([course("A",offered=[])],[group("U")],completed=["A"],
                 subs=[sub("A","U",until=0)])
        self.assert_solution(c,x,"feasible")

    def test_budget_before_and_after_conditional(self):
        c,x=pair([course("A",offered=[1]),course("B",offered=[],unknown=[1])],minimum=1)
        self.assertEqual(solve(c,x)["status"],"feasible")
        first=solve(c,x,1)
        self.assertEqual((first["status"],first["reason"],first["witness"]),("unknown","node-budget",None))
        observations=[solve(c,x,n) for n in range(1,solve(c,x)["nodes"])]
        candidates=[r for r in observations if r["witness"] is not None]
        self.assertTrue(candidates)
        self.assertTrue(all(r["status"]=="unknown" and r["reason"]=="node-budget" and not r["exhausted"] for r in candidates))
        with self.assertRaises(ContractError):solve(c,x,True)

    def test_exact_budget_boundary(self):
        c,x=pair([course("A")],[group("U",["A"]),group("V",["A"])])
        r=solve(c,x)
        self.assertEqual(solve(c,x,r["nodes"])["status"],"infeasible")
        self.assertEqual(solve(c,x,r["nodes"]-1)["status"],"unknown")

    def test_checker_disagreement_fails_closed(self):
        c,x,_=demo()
        with patch("pathwitness.solver.check",return_value={"status":"invalid"}):
            r=solve(c,x)
        self.assertEqual(r["status"],"unknown")
        self.assertEqual(r["reason"],"checker-disagreement")
        self.assertIsNone(r["witness"])
        self.assertFalse(r["exhausted"])

    def test_seeded_independent_cartesian_oracle(self):
        counts=Counter()
        for seed in range(240):
            c,x=randomized(seed);expected=oracle(c,x);counts[expected]+=1
            with self.subTest(seed=seed):
                r=self.assert_solution(c,x,expected)
                if expected=="unknown":
                    self.assertEqual(r["reason"],"conditional-only")
                    self.assertIsNotNone(r["witness"])
                if r["nodes"]>1:
                    low=solve(c,x,r["nodes"]-1)
                    self.assertIn(low["status"],["unknown","feasible"])
                    if low["status"]=="feasible":
                        self.assertEqual(expected,"feasible")
        self.assertTrue(all(counts[x]>0 for x in ("feasible","unknown","infeasible")),counts)
        print("Independent reference cases:",dict(counts))

if __name__=="__main__":unittest.main()
