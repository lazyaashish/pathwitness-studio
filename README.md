# PathWitness Studio

Version-bound course-plan feasibility workshop with exact bounded search, independent witness checking, explainable conflicts, revision comparisons and durable evidence history. All curriculum examples are fictional. This portfolio demonstration was developed with coding assistance and is not academic or institutional advice.

**Complete runnable source distribution:** [Download PathWitness Studio source (ZIP)](pathwitness-studio-source.zip?raw=true). The archive contains the full, verified 63-file source tree, including Python/JavaScript, tests, demos and documentation. This repository currently distributes the source as a ZIP so the original directory structure is preserved; the unpacked source tree and hosted CI status are not yet available here.

## Run locally

Extract the archive into a new directory, enter that directory, and read its full `README.md`. Python 3.10+ is required (standard library only at runtime); Node 20+ is needed for JavaScript tests.

```sh
python -m pathwitness init workshop.sqlite workshop
python -m pathwitness.server workshop.sqlite workshop --port 8765
```

Open `http://127.0.0.1:8765/`. Preview and save a baseline, then examine a catalog revision, an exhausted search and a conditional offering. The local engine supports deterministic receipts, checked schedule/witness replay, immutable version identity and conflict diagnosis.

## Verification

From the extracted source directory:

```sh
python -m unittest discover -s tests -v
node --test tests/js/*.test.mjs
python -m tools.freeze_demo --check
```

Local release verification passed 82 tests (70 Python, 12 JavaScript), with 240 independent tiny-catalog comparisons and 132 independently checked subset-minimal diagnostics. Clean offline wheel installation and real CLI/HTTP reproduction were verified. All data and measurements are synthetic. See the full documentation and benchmark outputs inside the archive; [interview guide](INTERVIEW.md).

Archive SHA-256: `4025d4c5929abf5363031086aa5e1066fd32934ecefb930f342d46df147049d4`.
