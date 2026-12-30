"""Reproducible synthetic status checks; no timing thresholds or real catalog."""
import argparse
import json
import platform
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

# Test-only reference is deliberately separate from the shipped solver.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
from reference_oracle import oracle
from test_solver import pair, course, group
from pathwitness.solver import solve
from pathwitness.checker import check
from pathwitness.model import digest

def small(n, kind):
    keys=[f"C{i:02d}" for i in range(n)]
    # All courses mandatory, unit credits; forced half per term.
    # Overload by one => impossible, unknown last offering => conditional.
    # Explicit two disjoint required course sets test allocation.
    cs=[course(k,offered=([1] if i<n//2 else [] if kind=="conditional" and i==n-1 else [2]),
               unknown=([2] if kind=="conditional" and i==n-1 else []))
        for i,k in enumerate(keys)]
    return pair(cs,[group("First",[keys[0]]),group("Last",[keys[-1]])],
                mandatory=keys,minimum=n,caps=[n//2,n//2-(kind=="infeasible")])
def overlapping(kind):
    keys=[f"C{i:02d}" for i in range(8)]
    # Multiple legal term choices; both groups overlap over either all eight
    # or only five of the mandatory courses. The latter cannot supply six
    # distinct memberships. This exercises allocation and schedule search.
    elig=keys if kind=="feasible" else keys[:5]
    n=4 if kind=="feasible" else 3
    return pair([course(k) for k in keys],
                [group("First",elig,n,n),group("Last",elig,n,n)],
                mandatory=keys,minimum=8,caps=[4,4])

def large(kind):
    keys=[f"C{i:02d}" for i in range(24)]
    cs=[course(k,offered=[] if kind=="conditional" and i==23 else [i//4+1],
               unknown=[6] if kind=="conditional" and i==23 else [])
        for i,k in enumerate(keys)]
    return pair(cs,[group("Early",keys[:4],4,4),group("Late",keys[-4:],4,4)],
                mandatory=keys,minimum=24,terms=6,caps=[4]*5+[3 if kind=="infeasible" else 4])
def measure(fn,repeats):
    times=[]; result=None
    for _ in range(repeats):
        start=perf_counter_ns()
        current=fn()
        times.append(round((perf_counter_ns()-start)/1e6,6))
        if result is not None and result!=current:
            raise AssertionError("non-deterministic output")
        result=current
    return result,{"samples_ms":times,"median_ms":round(statistics.median(times),6)}
def verify(c,x,r,expected):
    assert r["status"]==expected,(expected,r)
    assert r["nodes"]<=r["node_budget"]
    if expected=="infeasible":
        assert r["exhausted"] and r["witness"] is None
    else:
        assert check(c,x,r["witness"])==r["check"]
        assert r["check"]["status"]==expected
    if expected=="unknown":
        assert r["exhausted"] and r["reason"]=="conditional-only"
def run(repeats=5):
    rows=[]
    for n in [6,8,10]:
        for kind in ["feasible","infeasible","conditional"]:
            c,x=small(n,kind);expected="unknown" if kind=="conditional" else kind
            r,st=measure(lambda:solve(c,x),repeats)
            counts={}
            actual,ot=measure(lambda:oracle(c,x,counts),repeats)
            assert actual==expected,(n,kind,actual)
            verify(c,x,r,expected)
            rows.append({"courses":n,"terms":2,"case":kind,"catalog":digest(c),"context":digest(x),
                         "status":expected,"solver":dict(st,nodes=r["nodes"],work=r["work"]),
                         "cartesian":dict(ot,**counts)})
    for kind in ["feasible","infeasible"]:
        c,x=overlapping(kind)
        r,st=measure(lambda:solve(c,x),repeats)
        counts={}
        actual,ot=measure(lambda:oracle(c,x,counts),repeats)
        assert actual==kind
        verify(c,x,r,kind)
        rows.append({"courses":8,"terms":2,"case":"overlap-"+kind,"catalog":digest(c),"context":digest(x),
                     "status":kind,"solver":dict(st,nodes=r["nodes"],work=r["work"]),
                     "cartesian":dict(ot,**counts)})
    large_rows=[]
    for kind in ["feasible","infeasible","conditional"]:
        c,x=large(kind);expected="unknown" if kind=="conditional" else kind
        r,st=measure(lambda:solve(c,x),repeats)
        # Analytic oracle: one legal or unknown term for every mandatory course;
        # exactly four unit-credit courses every term; disjoint groups.
        verify(c,x,r,expected)
        limited=solve(c,x,1)
        assert limited["status"]=="unknown" and limited["reason"]=="node-budget"
        large_rows.append({"courses":24,"terms":6,"case":kind,"status":expected,"catalog":digest(c),
                           "context":digest(x),"solver":dict(st,nodes=r["nodes"],work=r["work"]),
                           "one_node_status":limited["status"],"one_node_reason":limited["reason"]})
    return {"format":"pathwitness-benchmark-v1","python":platform.python_version(),
            "platform":platform.platform(),"repetitions":repeats,"paired":rows,
            "analytic_stress":large_rows,
            "limitations":"Synthetic mandatory-course cases, many with one legal term each; two overlap fixtures permit two terms and shared requirement eligibility. Cartesian enumerates even illegal assignments; solver nodes and oracle complete assignments are different units. Status agreement only; search need not yield identical witnesses. Timings include Python validation and search; independent witness recheck is outside timing. No worst-case, real catalog, optimization or production claim."}
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repeats",type=int,default=5,choices=range(3,11))
    args=ap.parse_args()
    print(json.dumps(run(args.repeats),indent=2,sort_keys=True))
