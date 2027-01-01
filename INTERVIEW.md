# PathWitness engineering interview walkthrough

**Portfolio owner preparation:** The code is a synthetic portfolio demo developed with coding assistance. Do not claim personal implementation, real institutional adoption, or individual benchmark design unless you actually did that work. Re-run and change the system yourself before describing your contribution.

## Explain it in 90 seconds

The core problem is distinguishing an outdated plan, actual impossibility and missing information under evolving constraints. A strict canonical catalog and an explicit context identify each review. The independent checker validates a given witness; the solver explores possible schedules plus disjoint requirement assignments. Exhaustive absence, conditional possibilities and reaching a node budget are distinct results. Review operations bind exact input version and current receipt head, save atomically, and retry without duplication. The static replay shows what the engine actually did. No real academic eligibility or real data.

## Questions and tradeoffs

1. **Why separate solver and checker?** Pruning shortcuts can be wrong. The checker reads the finished plan and recomputes prerequisites, caps, allocations, credits and uncertainty independently. Positive results must pass it; small cases also compare against a separately implemented exhaustive oracle.
2. **Why is an unknown offering not infeasible?** Unknown availability is a possibility, not confirmation. A conditional witness cannot prove definite feasibility; if exhaustive search finds only conditional witnesses, report unknown rather than impossible. A one-node search also reports unknown but with a different reason.
3. **How do you prevent double counting?** A course is selected at most once and explicitly allocated to at most one elective group; a safe optimistic per-group upper bound can overestimate availability but never exclude a legal witness.
4. **What makes a revision stale?** The witness binds SHA-256 canonical catalog and context identities. Older approvals never become current by accident. A same-choice rebound is a new hypothetical witness evaluated against the new version, not an automatic migration.
5. **Why generation plus hash?** Serializable transaction/CAS prevents lost updates even if an apparent value returns; operation ID and canonical request bind idempotent retries. The retry check precedes stale-head rejection. A crash after commit can be recovered by exact replay, not a new operation.
6. **Does a hash prove authorship?** No. It proves integrity relative to a trusted external head, not signature, identity or institutional approval. An unanchored internally consistent archive may be fabricated.
7. **What does the benchmark demonstrate?** Paired status agreement and reduced exploration on deliberately controlled inputs versus a tiny unpruned reference. Complete assignments and recursive visits are not comparable counts; the algorithm is exponential in the worst case. Do not extrapolate.
8. **What would production need?** Institution-specific rule semantics and actual authorization, privacy and encryption, accessibility audits, scalable bounded optimization, human-reviewed catalog updates, role-based access and operational monitoring. This single-user loopback tool is not production.

## Personal practice (60–90 minutes)

- Reproduce the baseline→revision→save sequence in a new local database. Explain both IDs and the old witness outcome to a peer.
- Open tests/test_solver.py and add a tiny catalog with one course eligible for both two groups. Write an independent expected impossible case before running solver. Then add one authorized substitute, compare known versus pending. Capture actual observed tests and your own change.
- Use the conflict fixture and modify one cap. Predict whether lifting a particular cap is sufficient, then use the checked removal report. Explain why subset-minimal is not globally minimal.
- Run overlapping fixture benchmark, compare same statuses and distinguish work counters. Add a third term with a new fixture and manually verify small expected results.
- In a disposable DB, preview two requests against same head; save the first; prove second commit rejected; retry first exact request and inspect unchanged history. Download evidence and check against an independently recorded anchor.

Keep your changes in a separate branch; record the commands, expected versus actual result and exactly what you implemented. Add only genuinely personally demonstrated skills to your résumé.

### Personal browser reliability exercise

Run the real Chromium suite described in the README. In your own disposable local workshop, deliberately hold one preview while moving keyboard focus, then simulate a committed request whose response was lost. Explain why keeping the request identity makes recovery different from a new review; demonstrate that generation does not advance on the retry. Verify that changing the search budget removes outdated evidence and that 320px width remains usable without clipping. Record your own implementation and test output before discussing it as a personal contribution.

## A deeper extension: portable evidence under capacity

Read `docs/portable-prefix.md`, then recreate the original failure in a disposable fictional workspace using the old source: three declared 1,000,000-node solves, all individually feasible but the third prefix cannot replay. Run the same scenario with this revision; explain why refusing the third commit is different from declaring its plan infeasible. Verify the first two receipts byte-for-byte before and after rejection. Modify the test to use 600,000 plus a 700,000-node compare (costed twice), then test a 700,001-node compare. Explain how exact-retry ordering matters at capacity, the tradeoff of declared versus actual replay work, and how a future segmented archive format could preserve long histories without weakening untrusted verification. Do not claim personal implementation until you have done the exercise yourself.
