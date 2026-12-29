# Does the decoder adapt when the mix changes?

Each stream contains the **same 131,072 records**, including all field values. The matches pipeline emits 65,536 events per pass over 4,718,592 bytes. A whole-stream average therefore gives exactly 50% selection in every case. The order controls how much recent history can tell the decoder about the next frame.

| Input | First phase | Frames per phase | Transitions per pass | Sparse events per phase | Dense events per phase |
|---|---|---:|---:|---:|---:|
| `rise` | Sparse | 65,536 | 1 | 1,717 | 63,819 |
| `fall` | Dense | 65,536 | 1 | 1,717 | 63,819 |
| `burst` | Sparse | 4,096 | 31 | 93–132 | 3,977–4,001 |
| `churn` | Sparse | 64 | 2,047 | 0–8 | 57–64 |

[The generator](regimes.py) shuffles two independent 65,536-frame sources. Sparse selects 2.62% and dense selects 97.38%. Both use the [constant-byte sweep design](../itch-comparison/dispatch/inputs.py) with integer tag counts adjusted for the smaller source size. Selected frames use E, C and P. Skips use A, D, F, I, U and X. Each source averages exactly 36 bytes per frame, including the two-byte prefix.

The generator cuts each source into equal frame counts and alternates chunks without reordering within a source. The selection fractions and byte counts can vary locally. The transition count excludes the boundary between timed passes. The replay API receives one continuous span without phase markers or hints.

The [frozen references](regimes.json) contain an input digest, histogram, four observer words, counts and an ordered trace digest for each case. An [independent parser](../itch-comparison/reference.py) reads the actual wire bytes to compute the expected results. To inspect the selection sequence with Python 3.11+ from this directory, run the following.

```sh
python3 - <<'PY'
import regimes

for case, width in regimes.PHASE.items():
    selected = regimes.selected(case)
    counts = [sum(selected[i:i+width]) for i in range(0, len(selected), width)]
    print(case, len(counts) - 1, "transitions", counts[:8], "events in first phases")
PY
```

These are synthetic stress tests. Permuting records also changes alignment and branch history. Differences between inputs cannot isolate the cost of a mode transition. Compare decoders on the same stream. The uniformly shuffled 50% sweep has a separate record population and serves as context only.
