# Keeping immutable reviews portable

A review could previously be committed even when its complete evidence prefix exceeded the export verifier's limits. Three otherwise trivial fictional baseline reviews with a declared 1,000,000-node search budget each committed successfully; the third export was rejected even though each search actually visited just 15 nodes. The first two prefixes were 5,351 and 10,683 bytes in the original reproduction. The archive deliberately caps *declared* replay work, not an untrusted claimed actual counter.

The admission check now uses both the full-prefix byte bound (16 MiB) and declared replay bound (2,000,000 nodes). An explicit witness check contributes zero search work; compare contributes twice its declared budget. It calculates exact canonical UTF-8/ASCII JSON envelope lengths from immutable payload sizes and verifies prior budget inputs by digest. It does not rerun historical solvers. The check occurs under the same SQLite write transaction as compare-and-swap; prospective objects roll back on rejection. Exact successful retries return the original receipt before admission, even at capacity. The API responds with 413 and the browser shows a definite unsaved preview, not an ambiguous retry. New workspaces start independent budgets. Legacy over-limit histories are not changed; read and exact retry are available, whereas export of an oversized prefix and additional saves are rejected. Earlier valid prefixes remain portable. Use smaller budgets where possible, or start a separate workspace and retain the prior evidence.

## Independent checks

- Real 1,000,000 + 1,000,000 boundary followed by a rejected third solve; zero persistent changes, previous archive identical, exact retry works, and a zero-search explicit check remains possible.
- Compare at 600,000 + twice 700,000 = 2,000,000; a single additional declared node before the successful compare rejects without effects.
- Byte limit: exact expected full serialized archive from an independent temporary SQLite clone; byte-minus-one rejection and equality acceptance, byte-for-byte identical outputs.
- All four operation modes, two workspace identifiers and generation-number transitions; direct complete serialization independently measures each record/envelope.
- Concurrent distinct previews near capacity produce exactly one successful commit, one stale rejection, then definite capacity rejection on fresh preview. Legacy histories are preserved.
- Real HTTP 413 and prior prefix download/reverification. Native-browser journey asserts an unsaved preview, disabled save, restored keyboard focus, and functioning downloads; native testing is opt-in, and must pass in CI before release.

## Reproduce locally

```sh
python -m unittest discover -s tests -p test_portable_prefix.py -v
python -m unittest discover -s tests -p test_http.py -v
python -m tools.prefix_benchmark
```

The benchmark commits 256 synthetic 1-node-budget reviews, exports five representative prefixes, and independently verifies exact historical record counts plus declared work. See `prefix-benchmark-results.json` for one actual local run. Numbers are descriptive, not a production throughput guarantee. Admission complexity is linear in bounded prior receipt count and prior request byte lengths, with no historical solver replay; archive replay is a separate operation. The maximum count and bytes remain bounded. No real student data or actual academic advice.
