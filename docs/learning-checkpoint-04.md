# Learning checkpoint 04 — portable review evidence and CLI

## What changed
`pathwitness/archive.py` exports the exact full prefix through a chosen
receipt as canonical bounded JSON, not a ZIP or executable document. It
independently validates workspace, ordering, stable IDs, exact input,
operation uniqueness, every parent and hash, then recomputes each review
(solve/check/diagnose/compare) in chronological order. A comparison must use
the previous **verified** record, not a caller-supplied unbound witness.
Recomputing output matters: an attacker can edit a report and recompute its
hash. Canonical byte equality also catches Python's surprising `True == 1`
and `1.0 == 1` equivalence. An independently supplied expected head verifies
which exact prefix is being reviewed; no anchor means self-consistency only.
No actual signature or database import is provided. Limits: 16MiB archives,
256 records, 2MiB review output, declared total search replay work 2 million
nodes (compare reserves twice its supplied budget). A prefix above a bound
is not verified; no claim of full verification for that case.

`python -m pathwitness` provides a real CLI. Keep individual request bytes,
preview and receipt. Always use a fresh operation ID for a new review;
retry an identical request with its original preview ID.

## Reproduce the complete story
In a fresh directory (where the package is importable), use:
```sh
python -m pathwitness init workshop.db Workshop
python -m pathwitness demo-request workshop.db Workshop Base > base.json
python -m pathwitness preview workshop.db base.json > base-preview.json
BASE_ID=$(python -c 'import json; print(json.load(open("base-preview.json"))["preview_id"])')
python -m pathwitness commit workshop.db base.json "$BASE_ID" > base-receipt.json
python -m pathwitness demo-request workshop.db Workshop Revision --story revision > revision.json
python -m pathwitness preview workshop.db revision.json > revision-preview.json
REV_ID=$(python -c 'import json; print(json.load(open("revision-preview.json"))["preview_id"])')
python -m pathwitness commit workshop.db revision.json "$REV_ID" > revision-receipt.json
HEAD=$(python -c 'import json; print(json.load(open("revision-receipt.json"))["receipt_id"])')
python -m pathwitness history workshop.db Workshop
python -m pathwitness export workshop.db Workshop "$HEAD" review.json
python -m pathwitness verify review.json --expected-head "$HEAD"
python -m unittest discover -s tests -v
```
Expected: first receipt feasible; second prior same-choice replay invalid
because Writing is no longer offered in the old term, but new search finds
a feasible alternative. Verified two-record prefix, matched-external-head.
Run the same commit again with the same request and preview ID to see
`replayed: true` and unchanged generation. An incorrect anchor fails.
A no-anchor verification reports self-consistent-unanchored. CLI refuses an
existing export path, preserving original data. 59 tests currently pass.

## Personal exercise
Create a private fictional third revision with a pending substitution, then
compare using an explicit context. Verify the result and inspect uncertainty.
Make a copy of the portable JSON and change the status or a count; even if
hashes are recalculated, semantic replay must reject the altered review. Test
the bool-versus-int case, a missing parent, and an independently known prior
head. Do not edit the actual SQLite data or treat this as an institutional
decision system.

## Interview questions
- Why is a self-consistent hash chain not an authentic proof of origin?
- What does deterministic recomputation verify that a hash cannot?
- Why cap *declared* work rather than trust archive-supplied actual node counts?
- Why compare canonical bytes rather than language-level object equality?
- Why export a full chronological prefix, and why reject missing parents?
- Why does the CLI not allow an archive to overwrite the active workspace?

Assistant-authored synthetic evidence; personal contributions must be demonstrated
before adding stronger résumé claims.
