# Learning checkpoint 02 — exact planning witnesses and revision impact

This is an assistant-authored, fictional planning workshop. Reproduce and
modify it yourself before claiming your own implementation or expertise.

## What changed
- `pathwitness/solver.py`: dependency-first enumeration of scheduled term or
  absence, with one independent allocation per selected course. A complete
  witness is checked by the separate checker. Search counts both schedule and
  allocation nodes. The optimistic bounds for remaining credits and requirement
  counts deliberately ignore competing demands, so they can reject only
  impossible branches, not possible ones. A definite witness exits early;
  conditional candidates never imply a definite result. Exhausting the budget
  is not an infeasibility proof.
- `pathwitness/revisions.py`: stable-ID structural catalog diff, migration
  preview that refuses incomplete contexts, stale substitution retention,
  explicitly supplied new context, hypothetical same-choice replay, and separate
  exact searches before/after. An old witness is still bound to old identity.
- `pathwitness/diagnostics.py`: a bounded deletion filter over only context
  caps, locks, and exclusions. Each removed constraint is omitted only after
  exact infeasibility remains; retained constraints need individually checked
  possible witnesses when removed from the final reduced context. This proves
  subset minimality of the retained restrictions, not globally smallest core,
  nor the cause of a real policy dispute. Caps relax to 72 (contract maximum).
- `tests/reference_oracle.py`: independent tiny complete Cartesian
  enumeration, separate full-assignment arithmetic; no incremental solver
  pruning.

## Reproduce
From the project directory:
```sh
python -m unittest discover -s tests -v
python - <<'PY'
from pathwitness.fixtures import demo
from pathwitness.solver import solve
from pathwitness.revisions import compare
from pathwitness.model import catalog,digest
import copy
c,x,w=demo()
r=solve(c,x); print(r['status'],r['nodes'])
print(solve(c,x,1)['status'])
n=copy.deepcopy(c)
next(k for k in n['courses'] if k['id']=='Writing')['offered']=[2,3]
n=catalog(n); y={**x,'catalog_revision':digest(n)}
r=compare(c,x,w,n,y)
print(r['before_check']['status'],r['replay']['check']['status'],r['after_search']['status'])
PY
```
Expected: 38 tests pass; 240 independent small search cases (198 infeasible,
24 feasible, 18 conditional); 132 independent subset-minimal checks from 160
seeded diagnostic cases. Demo prints `feasible 15`, `unknown`, and
`feasible invalid feasible`. Results are synthetic, not real college policy.

## Personally build or extend
1. Add a fixture containing two overlapping elective groups and exactly one
   shared eligible course. Prove the solver cannot allocate it twice. Add one
   different eligible course, and verify a complete witness exists. Test both
   outputs against the independent oracle.
2. Create your own fixture with an unknown offering and a pending substitution.
   Verify the solver cannot return feasible merely because a future possibility
   exists, then resolve one condition at a time by changing the explicit inputs.
3. Add a fixture with two disagreeing restrictions (a locked course in a term
   with insufficient credit cap), and show each removal witness. Reduce the
   search budget and verify the program does not claim minimality.

## Interview questions
- Why is scheduling plus elective allocation harder than counting credits?
- Why does a DAG over all OR alternatives simplify complete enumeration, and
  what satisfiable cyclic catalogs are outside our input contract?
- Can an unknown offering or pending substitution establish a definite plan?
- Why is a solver result different from the independently checked witness?
- What is the difference between a subset-minimal context conflict and a
  minimum-cardinality core? Why is a budget-exhausted trial not proof?
- Why does the old plan fail identity checking after revision, even if its
  choices are still feasible? What does the hypothetical replay actually mean?

No claim of optimization, hardware testing, real degree eligibility, or
personal implementation is warranted by these files alone.
