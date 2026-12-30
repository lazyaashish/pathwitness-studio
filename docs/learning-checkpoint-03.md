# Learning checkpoint 03 — transactional evidence workspace

PathWitness writes explicitly reviewed **fictional** planning artifacts, not
enrollment information or approvals.

## Architecture
`pathwitness/store.py` owns the local SQLite database and three tables:
content-addressed canonical objects, named workspace heads (generation plus
receipt hash), and an immutable-by-application receipt index (workspace,
generation, operation ID, request and preview IDs, receipt ID). A preview is a
read-only computation bound to the exact head. A committed review recomputes
the preview, independently checks its selected witness, transactionally saves
objects and receipt, and then advances the head using compare-and-swap.
Operations with the same ID and exact canonical request/preview are idempotent,
even after later changes; reused ID with changed request conflicts. Identical
catalog/context contents do not imply the same head generation (ABA defense).
An invalid witness review may be recorded, but it cannot become the selected
witness. A comparison explicitly uses a previous checked possible witness.

SQLite transactions, FULL synchronous mode and separate connections allow
rollback and contention handling in a local DB. No network/shared-drive
durability, authentication or external integrity guarantee; a DB owner can
rewrite storage. Schema identity, bounded payloads, canonical hashes, parent
links and selected-witness verification detect accidental corruption on reads.

## Run
```sh
python -m unittest discover -s tests -v
python - <<'PY'
from tempfile import TemporaryDirectory
from pathlib import Path
from pathwitness.store import Store
from pathwitness.fixtures import demo
with TemporaryDirectory() as t:
    s=Store.initialize(Path(t)/"workshop.db")
    s.create("Workshop")
    c,x,w=demo()
    r={"format":"pathwitness-commit-v1","workspace":"Workshop",
       "operation_id":"Example","expected_generation":0,"expected_head":None,
       "catalog":c,"context":x,"mode":"solve","node_budget":1000,"witness":None}
    p=s.preview(r)
    print("Before commit:",s.head("Workshop")["generation"])
    v=s.commit(r,p["preview_id"])
    print("Saved:",v["receipt"]["generation"],v["receipt"]["status"])
    print("Exact retry:",s.commit(r,p["preview_id"])["replayed"])
PY
```
Expected: 50 tests pass. Before commit 0; saved 1 feasible; exact retry True.
Tests include actual child-process exits before and after commit, actual
competing processes (one stale + one committed; exact duplicate gives one
committed + one replayed), failure rollback, history paging with fixed anchor,
invalid input and corruption detection.

## Personal extension
Add an operation that records a review of a previously saved synthetic
witness without changing its old identity; compare its resulting evidence
against a new revision's explicit hypothetical replay. Write a test for a
second edit occurring after preview. Verify the stale attempt changes no
database counts and a correctly recomputed preview saves another generation.
Then reproduce the real process-exit tests, explain which transaction boundary
protects against partial state, and distinguish lost acknowledgment from
failed commit.

## Interview questions
- Why do hashes alone not stop ABA? Why a monotonic generation?
- Why recompute the preview at commit and recheck CAS after computation?
- What does BEGIN IMMEDIATE protect? Why is expensive computation outside it?
- How does a caller identify exactly retriable operations?
- Why preserve invalid check results without treating them as valid witnesses?
- What integrity guarantees do local hashes provide and not provide?
- Why page history against a fixed anchor instead of offset from the latest head?

Assistant-authored, synthetic local demonstration; claim your own extension
only after personally implementing and reproducing it.
