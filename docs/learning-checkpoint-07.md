# Checkpoint 07: measured search and release documentation

The solver and deliberately independent Cartesian checker agree on fixed paired synthetic cases, including conditional-only and overlapping single-use allocation conflicts. See benchmark.md and the raw recorded timings. Inspect tools/benchmark.py, tests/reference_oracle.py and tests/test_benchmark_cases.py. Run the five-repetition benchmark; compare status and distinguish recursive solver nodes from complete Cartesian assignments. The analytic 24-course/6-term cases establish only known closed-form fixture status, not general scalability.

Practice: modify the eight-course overlapping fixture to make only five courses eligible for two groups demanding six distinct credits. Predict impossibility then make six eligible; confirm witness checker and independent oracle. Record the actual results and your own work rather than claiming the prebuilt benchmark as personal experience.
