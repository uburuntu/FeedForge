# Instruction and branch profiles

[Trials](RESULTS.md) · [Machine code](LOWERING.md) · [Raw profiles and disassembly](profiles.zip) · [Collector](diagnose.py)

Callgrind (valgrind-3.24.0) profiled the linked executables from the timing archive. For each input the replay symbol ran three times, including the observer check, calibration and sample. The [parser](../itch-sparse/mechanism.py) reconciles the entry address and inclusive counts across all three calls with the profile totals. The counts include callbacks and callees. Bytes cover only the outer replay symbol.

Instructions and branches are per input frame. Misses are **simulated per 1,000 frames**. A processor may predict differently. Simulator timings do not enter the native results.

## Fully selected

`rate-10000` · 131,072 frames · 131,072 events

| Compiler | Path | Bytes | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|
| gcc | Default | 1,077 | 63.83 | 6.50 | 0.000 | 566.69 | 0.00 |
| gcc | Replay | 1,539 | 72.50 | 6.83 | 0.000 | 388.70 | 0.00 |
| gcc | Fused | 1,442 | 74.50 | 6.83 | 0.000 | 388.71 | 0.00 |
| gcc | itch-book | 576 | 64.83 | 6.50 | 0.000 | 567.84 | 0.00 |
| clang | Default | 1,354 | 140.50 | 6.00 | 1.000 | 0.01 | 500.62 |
| clang | Replay | 1,285 | 69.00 | 5.00 | 0.000 | 0.05 | 0.00 |
| clang | Fused | 1,753 | 63.00 | 5.00 | 0.000 | 0.04 | 0.00 |
| clang | itch-book | 483 | 74.83 | 8.00 | 0.000 | 388.13 | 0.00 |

## Sparse December shuffle

`2019-12-30-shuffled` · 1,048,576 frames · 27,474 events

| Compiler | Path | Bytes | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|
| gcc | Default | 1,077 | 41.59 | 8.93 | 0.974 | 26.70 | 584.77 |
| gcc | Replay | 1,539 | 14.08 | 4.21 | 0.000 | 32.58 | 0.00 |
| gcc | Fused | 1,442 | 14.21 | 4.21 | 0.000 | 53.10 | 0.00 |
| gcc | itch-book | 576 | 31.87 | 7.95 | 0.000 | 26.70 | 0.00 |
| clang | Default | 1,354 | 36.79 | 6.00 | 1.000 | 0.00 | 620.68 |
| clang | Replay | 1,285 | 14.80 | 4.15 | 0.000 | 51.74 | 0.00 |
| clang | Fused | 1,753 | 14.69 | 4.15 | 0.000 | 51.77 | 0.00 |
| clang | itch-book | 483 | 37.01 | 8.97 | 0.000 | 26.68 | 0.00 |

## Fully selected, event-specific arithmetic

`rate-10000` · 131,072 frames · 131,072 events

| Compiler | Path | Bytes | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|
| clang | Default | 1,587 | 98.83 | 6.00 | 1.000 | 0.02 | 500.62 |
| clang | Replay | 1,562 | 87.67 | 7.33 | 0.000 | 566.54 | 0.00 |
| clang | Fused | 1,992 | 59.00 | 6.33 | 0.000 | 566.71 | 0.00 |
| clang | itch-book | 315 | 77.67 | 8.50 | 0.000 | 388.71 | 0.00 |
