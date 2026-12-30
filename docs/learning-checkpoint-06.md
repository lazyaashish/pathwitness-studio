# Learning checkpoint 6 — evidence-based finite replay

The static demo is deliberately not a second implementation of the solver. `tools/freeze_demo.py` creates isolated SQLite workspaces, calls the real preview/commit/search/check code, captures 25 states, 19 allowed actions and eight verified complete receipt-prefix files across six fictional scenarios. The browser model permits only a recorded next transition; reset changes the replay cursor, not an actual database. HTTP and static UI share the same presenter module.

## Reproduce independently
```bash
python -m tools.freeze_demo --check
python -m http.server 8766 --bind 127.0.0.1 --directory demo
```
Open the local URL http://127.0.0.1:8766 in your browser on your own machine. No internet, backend API or browser extensions are needed. (Serve the files over local HTTP to load ES modules; double-clicking an HTML file may not work.)

1. Follow the catalog revision story through both commits and retry. Note two generations, not three.
2. Download the revision-2 evidence prefix. Copy its receipt ID from the UI, then verify with `python -m pathwitness verify demo/packs/revision-2.json --expected-head <copied-receipt-id>`.
3. In the concurrent story, reviewer B commits before A. A's old preview has generation zero; the stored generation is now one. The stale save fails and only a fresh preview can be saved.
4. Inspect the infeasible, unknown-offering, node-budget, and rejected-witness stories. Explain why only a proved exhaustive negative can establish infeasibility.
5. Re-run `python -m unittest discover -s tests -v` (67 Python tests) and `node --test tests/js/*.test.mjs` (12 tests, Node 22 used locally).
6. Personal extension: author a fictional scenario with a pending substitution, capture it through the actual service, test the transition and pack; demonstrate that the result is unknown, even if a hypothetical witness exists.

## Interview question
Why not animate a hand-written result? An unverified mock can conceal defects or claim more than the engine establishes. This demo regenerates content from exact engine inputs and verifies each complete prefix; hash identities alone are not genuine signatures or evidence of real enrollment. The finite UI is honest about not running live search. Only a locally served live workshop supports fresh requests.
