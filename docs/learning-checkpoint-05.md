# Learning checkpoint 5 — review through the browser
The loopback workshop uses the same core as the CLI: no second search implementation in JavaScript. HTTP requests carry exact normalized inputs and preview identity. The frontend presents checked results, then explicitly saves immutable review evidence. It is not an enrollment service.

## Reproduce
```bash
python -m pathwitness init workshop.db Workshop
python -m pathwitness.server workshop.db Workshop --port 8765
```
Open http://127.0.0.1:8765 on the machine running the server.
1. Preview Baseline; the workspace generation must remain zero.
2. Save; generation advances to one. Choose Revision and preview: original identity is stale, replaying choices is contradictory, alternative search is feasible. Save and download the prefix.
3. Try Conflict and Conditional separately. Notice that impossible within the model is distinct from unknown.
4. Select 1 maximum node and preview Baseline. Unknown is not a rejected plan.
5. Run `python -m unittest discover -s tests -v` (64 Python tests) and `node --test tests/js/*.test.mjs` (six Node tests using outputs from the real Python engine).

## Architecture / personal exercise
Read `server.py`, `web/view.mjs`, `web/app.mjs` and `tests/test_http.py`. Add a test for a response lost after saving: repeat the *same* request/preview ID, expect the same receipt and generation. Then use a new operation against an obsolete head; expect conflict and no duplicate. Explain why retry with a changed operation is not equivalent. Add a new accessible presenter test showing unknown offering vs unmet requirement. Run tests yourself before claiming familiarity.
## Limits
HTTPServer handles loopback requests serially; no authentication, remote multi-user service, production security or browser conformance claim. The transport accepts bounded fictional contracts, and this UI exposes only authored fixtures. Origin/Host checks, no cross-origin support, restrictive CSP, escaped text and bounded input prevent common accidental trust-boundary violations, not hostile local processes. Socket timeout is per I/O, not a complete slow-client defense. Actual browser appearance/keyboard behavior still needs independent verification.
