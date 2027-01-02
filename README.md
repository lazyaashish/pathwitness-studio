# PathWitness Studio

A local, synthetic course-planning evidence workshop: distinguish a checked feasible plan, a conditional possibility, a proven contradiction, a stale revision and an unfinished search. A plan is not a graduation decision.

The problem: a student may receive a changed course offering, prerequisite rule or exception after building a plan. A generic checklist can hide the difference between a genuine conflict and an unanswered question. PathWitness makes the exact input revision and a reproducible witness visible, presents a same-choice replay separately from an alternative search, and keeps an immutable evidence history. The experimental product is a complement to, not a replacement for, actual degree audit systems. See [selection evidence](docs/selection.md).

**All data are fictional.** This is a portfolio demonstration developed with coding assistance; it is not an institutional service or advice.

## Two-minute walkthrough

1. Start the local workshop and select **Baseline**. Preview a checked schedule and single-use allocations, then save it.
2. Select **Revision**. The previous witness remains tied to its original revision; the earlier choices are separately assessed against the new revision, while a fresh search may find another plan. Inspect the catalog and context identities before saving.
3. Select **Conflict** to inspect the proven infeasible result and the hypothetical restriction-removal witnesses. Select **Conditional** to see an unknown offering instead of treating hope as fact.
4. Set a one-node budget to see an unfinished search. Increase the budget independently and compare.
5. Open receipt history, inspect a historical head, download the exact evidence prefix and verify it independently using the CLI.

The static demo contains six finite interactive stories generated from the real local engine, not a live solver; it includes eight independently verified downloadable prefixes. Use `python -m http.server 8766 --bind 127.0.0.1 --directory demo` from the source tree and open `http://127.0.0.1:8766/`. Do not double-click the HTML as a local file, since browsers may reject ES modules under file URLs.

## Setup

Python 3.10+ (standard library only at runtime); Node 20+ for JavaScript tests. From this repository:

```sh
python -m venv .venv
# POSIX: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pathwitness init workshop.sqlite workshop
python -m pathwitness.server workshop.sqlite workshop --port 8765
```

Open `http://127.0.0.1:8765/` exactly (the server checks Host and the same Origin for mutations). Choose a scenario, preview, then save. Repeat with a new operation ID for a new review. If the server cannot bind, select another unused port and open the exact address printed. The database is local; use a fresh disposable file to reset the exercise. Do not delete a database containing evidence that you want to keep. To install the wheel, run `python -m pip install .` in an environment with ordinary build dependencies installed.

## CLI example

Use a different fresh database from an existing workshop if following this from scratch.

```sh
python -m pathwitness init example.sqlite sample
python -m pathwitness demo-request example.sqlite sample op1 > request.json
python -m pathwitness preview example.sqlite request.json > review.json
```

Read the exact `preview_id` in review.json. Replace PREVIEW_ID with that 64-character value:
```sh
python -m pathwitness commit example.sqlite request.json PREVIEW_ID
python -m pathwitness history example.sqlite sample
```
Copy the returned receipt ID (the new head) into HEAD_ID:
```sh
python -m pathwitness export example.sqlite sample HEAD_ID evidence.json
python -m pathwitness verify evidence.json --expected-head HEAD_ID
```
The verifier checks every review prefix and reports an externally supplied anchor match. Omitting the anchor validates internal consistency only; it does not establish authorship or provenance. Export refuses to overwrite an existing file. The same request and preview ID can be retried after a lost response; a new operation with stale expected head cannot advance history.

## Architecture

| Layer | Responsibility |
|---|---|
| `model.py` | Strict bounded schemas; canonicalization; distinct course and requirement IDs; exact revision/context hashes. |
| `checker.py` | Independently validate a supplied schedule and allocation, list concrete contradictions/uncertainties; no search. |
| `solver.py` | Deterministic exact bounded search. Dependency-first course ordering, term domains, optimistic credit/requirement bounds, single-use group allocation. Every candidate is passed to the checker. |
| `diagnostics.py` | Explain a proven conflict by deletion filtering permitted context restrictions, recording checked removal witnesses. |
| `revisions.py` | Structural diff, explicit context migration preview, old witness identity check and hypothetical same-choice replay versus new search. |
| `store.py` | SQLite content-addressed immutable review objects, workspace generation and head compare-and-swap (CAS), one transaction for receipt and head, stable history, idempotent retries. |
| `archive.py` | Full canonical JSON evidence prefix; strict bounds and deterministic replay of every receipt, independent witness check, optional external anchor. |
| `__main__.py`, `server.py`, `web/` | Runnable CLI, local HTTP API, accessible-intended native controls and transparent evidence views. |
| `tools/freeze_demo.py`, `demo/` | Finite static replay generated from actual database and engine operations, exact archive packs. |
| `tests/reference_oracle.py` | Deliberately unpruned independent Cartesian enumerator for tiny synthetic cases. |

### Model and result semantics

Courses earn integer credits once. Each selected course can satisfy at most one named elective requirement (including completed courses). Every selected future course must be offered in its term, respect the per-term credit cap and have at least one strictly earlier alternative for every named prerequisite clause. Unknown offerings are possible, not confirmed. An approved substitution qualifies only on the exact catalog version and before its expiry; pending is conditional, revoked or stale never qualifies. Completed history is explicitly supplied rather than re-litigated. The entire union prerequisite graph must be acyclic; unsupported cycles are contract errors.

Results are **feasible** (checked definite witness), **infeasible** (fully exhausted bounded closed-model search with no possible witness), **unknown** (only conditional witnesses, exhausted budget or checker disagreement), or **invalid** (a supplied witness has concrete contradictions). The search is not an optimizer; it does not rank plans. Node count measures recursive search visits rather than time. A subset-minimal diagnostic is not a globally smallest explanation, and if a proof cannot be completed the result says so.

### Local API

- GET `/api/head`, `/api/history?anchor=2&limit=8`, `/api/receipt?id=...`, `/api/export?id=...`
- GET `/api/demo-request?story=baseline&operation=op1&budget=10000`: read-only exact request construction.
- POST `/api/preview` with `{"request": ...}`; POST `/api/commit` with `{"request": ..., "preview_id":"..."}`.
- Request contract: `format:"pathwitness-commit-v1"`, workspace, operation_id, expected_generation, expected_head, catalog, context, mode (solve/check/diagnose/compare), node_budget, witness (null except explicit check). Catalog and context are canonical schema objects; use emitted demo requests as exact examples, not inferred object shapes.
- 400 invalid contract, 403 unexpected Host/Origin or workspace scope, 409 stale head/operation conflict, 413 storage or verified-prefix capacity, 500 local corruption/error. Failed previews do not mutate; a deliberately saved invalid witness records findings as evidence, not approval.

## Verification

```sh
python -m unittest discover -s tests -v
node --test tests/js/*.test.mjs
python -m tools.freeze_demo --check
python -m tools.benchmark --repeats 5
```

The tests include independent Cartesian status comparison on 240 seeded tiny catalogs, 132 independently checked subset-minimal diagnostic cores, strict contracts, stable ordering, pending versus approved authorization, exact budget boundaries, stale/ABA/head conflicts, concurrent SQLite writers, abrupt exits before/after commit, historical archive verification and forged data rejection, real CLI/HTTP subprocess paths and static replay transitions. Benchmarks compare paired cases with independent reference status and verify witnesses; they include a bounded 24-course analytic stress series. See [raw results](docs/benchmark-results.json) and [benchmark interpretation](docs/benchmark.md). Node counts and Cartesian complete assignments are different work units. The [portable-prefix admission regression and benchmark](docs/portable-prefix.md) exercise exact export limits, atomic refusal and legacy history without modifying previously saved evidence.

## Boundaries and privacy

The model is intentionally limited to 24 courses, six terms, eight groups and 32 substitution records with strict ASCII IDs and integer fields; JSON transported at most 256 KiB including the HTTP wrapper. Up to one million search nodes; finite budget may yield unknown. Each local database supports 32 workspaces and 256 receipts per workspace; objects <=2 MiB, total journal payload <=64 MiB. Archive <=16 MiB with a 2-million declared-node replay bound (compare counts twice, explicit check counts zero). A new save must fit both exact canonical prefix limits, or it rolls back with an explicit capacity error; it also refuses to extend a prefix with corrupt historical object identities or witness checks. Read-only previews can remain available when an older detached object is corrupt; the save and export fail rather than rewriting evidence. A lower search budget or a new workspace can be used without losing prior evidence. Old workspaces that already exceeded these bounds remain readable and exact retries recover the original receipt; earlier exportable prefixes remain verifiable, but an over-limit legacy full prefix cannot be exported or extended under this contract. Canonical SHA-256 receipts detect changes relative to an independently known head, not signatures or authentication. Store under the user's ordinary local file protections; no encryption, multi-user authorization, remote deployment or institutional integration. HTTP is a loopback-only single-user workshop with strict same-origin checks and bounded input, not a comprehensive security/denial-of-service defense. No real student data, actual academic planning or graduation recommendation. The interfaces use native labelled controls and visible status; no formal accessibility conformance or assistive-technology certification is asserted.

See [interview guide](INTERVIEW.md) for architecture questions, reproduction, tradeoffs and a personal extension exercise.

### Clean wheel check

The release was also installed offline into a fresh Python environment, then exercised from outside the checkout. The installed CLI and HTTP server produced an identical anchored evidence prefix; a conditional review added a third receipt and the installed verifier checked that prefix. All 16 packaged runtime files matched the source, including five HTTP assets. See [recorded install validation](docs/install-validation.json). To reproduce on POSIX (build dependencies need to be installed or available):

```sh
python -m pip wheel --no-deps . -w dist
python -m venv /tmp/pathwitness-install
/tmp/pathwitness-install/bin/python -m pip install --no-index --no-deps dist/*.whl
python -m tools.verify_install /tmp/pathwitness-install/bin/python dist/*.whl
```

CI configuration repeats the source tests and installed-wheel checks; hosted execution status must be read from the repository rather than inferred from this configuration.

**Native Chromium gate (optional test dependency; local workspace and static replay only):**

```sh
python -m pip install '.[browser-test]'
python -m playwright install chromium
PW_BROWSER=1 python -m unittest discover -s tests -p test_browser.py -v
```

The browser suite checks scope invalidation, stale two-tab commits, commit-response loss and same-operation recovery, displaced versus intentionally moved keyboard focus, stable receipt pagination/export, 320–1280px reflow, and the actual finite replay of all 25 states, 19 transitions and eight exact evidence prefixes. The local workshop clears outdated unsaved results on selection changes; historical or rejected previews are explicitly labelled. These checks do not establish accessibility conformance or institutional approval.
