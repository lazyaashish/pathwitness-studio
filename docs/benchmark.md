# Reproducible synthetic benchmark

Recorded locally on Python 3.12.16 (Linux-6.18.64-x86_64-with-glibc2.41). Five repetitions per method; raw individual samples and digests are in benchmark-results.json. No timing thresholds or universal speedup claims. Each case compares statuses on the exact same input and independently validates any witness.

## Paired comparisons

|Courses|Terms|Case|Status|Solver median ms|Oracle median ms|Solver nodes|Oracle term assignments|Oracle allocation assignments|
|---:|---:|---|---|---:|---:|---:|---:|---:|
|6|2|feasible|feasible|1.987|1.572|10|378|246|
|6|2|infeasible|infeasible|0.668|7.649|6|729|0|
|6|2|conditional|unknown|1.658|5.437|12|729|729|
|8|2|feasible|feasible|1.680|20.358|12|3321|2190|
|8|2|infeasible|infeasible|0.460|34.196|8|6561|0|
|8|2|conditional|unknown|0.958|43.845|14|6561|6561|
|10|2|feasible|feasible|0.554|381.171|14|29646|19686|
|10|2|infeasible|infeasible|1.156|295.324|10|59049|0|
|10|2|conditional|unknown|0.964|510.865|16|59049|59049|
|8|2|overlap-feasible|feasible|0.584|35.076|18|3321|3321|
|8|2|overlap-infeasible|infeasible|47.810|2083.938|6831|6561|459270|

## Analytic full-size stress

Exactly 24 mandatory unit-credit courses, four per term, six terms; two disjoint groups. The feasible fixture has sufficient capacity, infeasible fixture has only three slots in the last term, and conditional fixture has one unknown last-term offering. All three one-node searches reported unknown/node-budget. No Cartesian enumeration is attempted at this size.

|Case|Expected and observed status|Median ms|Solver nodes|
|---|---|---:|---:|
|feasible|feasible|4.832|34|
|infeasible|infeasible|1.222|24|
|conditional|unknown|2.418|42|

## Interpret cautiously

Synthetic mandatory-course cases, many with one legal term each; two overlap fixtures permit two terms and shared requirement eligibility. Cartesian enumerates even illegal assignments; solver nodes and oracle complete assignments are different units. Status agreement only; search need not yield identical witnesses. Timings include Python validation and search; independent witness recheck is outside timing. No worst-case, real catalog, optimization or production claim.

Most fixtures force a single term per mandatory course; the overlap fixtures permit two terms and share eligibility across two requirements. The infeasible overlap case demands six distinct group allocations from only five eligible courses. These are controlled comparisons against a deliberately unpruned reference, not a high-performance optimizer or extrapolation. Inputs are synthetic, and timing varies with environment/load. No production, student-outcome, or real catalog performance claim. The independent Cartesian implementation shares neither the solver pruning nor checker helpers. The model builders and input syntax are shared to compare exact inputs. Reproduction: `python -m tools.benchmark --repeats 5`.
