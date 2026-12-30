# Learning checkpoint 01: version-bound constraint contracts

The objective is not to give graduation advice. Course names/rules are all fictional, and a witness is a schedule and allocation that satisfies precisely the input model. The same schedule might no longer be valid after a rule changes.

Run `python -m unittest discover -s tests -v`. There are 13 passing first-stage tests. Read model.py, fixtures.py and checker.py. Catalog content has a SHA-256 revision after normalizing list order; term caps/locks/completion/exclusions/substitution records are a separate context hash. A submitted witness is bound to both. It must respect strict earlier prerequisites (AND of clauses, OR within each), one scheduled occurrence, required courses, total credits and per-term caps, and explicitly allocate each course at most once to elective requirement buckets. Declared already-completed courses are synthetic inputs, not inferred from grades. No arbitrary catalog cycles are supported.

Try changing Design from term 2 to term 3 and inspect the two separate failures (not offered, Studio prerequisite not earlier). Change the catalog name, update context revision but not the witness identity, and see stale-witness-identity. Try Fieldwork term 3, an unknown offering: checker reports unknown, not feasible. Add a synthetic pending substitution for Analysis -> Reflection and compare against approved, stale, revoked and expired cases. Re-run tests and describe your own changes, not code you did not write.

Next: implement exact bounded search independently from checker with an exhaustive tiny oracle. Track node budgets, distinguish no witness found from proven infeasible in the closed model and retain conditional witnesses. No public release or resume change now.
