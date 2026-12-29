# Instruction paths for dense and sparse matches

[Findings](README.md) · [Raw profiles and assembly](profiles.zip) · [Collector](diagnose.py)

These follow-up profiles use the same linked executables as the native trials. Callgrind (valgrind-3.24.0) counted instructions and modeled branches in three complete replays per case, including callees. The [profile checks](../itch-sparse/MECHANISM.md) reconcile entry addresses, call counts and inclusive event totals. No simulator timing enters the benchmark.

Instructions, stack references and branches are per input frame. Misses are **modeled misses per 1,000 frames**. Stack counts use the execution frequency of instructions in the replay symbol with explicit `%rsp`-based operands, excluding LEA and NOP. They omit implicit stack effects, other base registers and callees. They cannot establish a spill cost.

Bytes cover only the identifiable replay symbol, including its error paths. The clustered stream uses the same records as [repeat](POPULATIONS.md) and a different seed from the original shuffle. Compare implementations within each input.

## 100% selected, original shuffle

`rate-10000` · 131,072 frames · 131,072 events · 4,718,592 input bytes

| Compiler | Path | Code bytes | Instructions | Stack | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| gcc | switch | 1,077 | 63.83 | 0.00 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | book | 576 | 64.83 | 4.00 | 6.50 | 0.000 | 567.83 | 0.00 |
| gcc | cursor | 1,178 | 89.83 | 0.00 | 12.50 | 0.000 | 566.90 | 0.00 |
| gcc | run | 973 | 64.83 | 0.00 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | run_simd | 909 | 57.83 | 0.00 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | split | 1,491 | 67.50 | 0.00 | 6.83 | 0.000 | 388.69 | 0.00 |
| gcc | shared | 1,570 | 99.50 | 0.00 | 6.83 | 0.000 | 388.71 | 0.00 |
| gcc | fused | 1,442 | 74.50 | 0.00 | 6.83 | 0.000 | 388.69 | 0.00 |
| clang | switch | 1,354 | 140.50 | 23.00 | 6.00 | 1.000 | 0.03 | 500.62 |
| clang | book | 483 | 74.83 | 4.00 | 8.00 | 0.000 | 388.13 | 0.00 |
| clang | cursor | 1,434 | 163.83 | 26.00 | 12.00 | 1.000 | 0.06 | 500.62 |
| clang | run | 1,426 | 131.00 | 15.00 | 7.00 | 0.000 | 388.98 | 0.00 |
| clang | run_simd | 1,365 | 108.00 | 10.00 | 7.00 | 0.000 | 388.99 | 0.00 |
| clang | split | 1,765 | 65.84 | 0.00 | 6.83 | 0.000 | 388.95 | 0.00 |
| clang | shared | 1,850 | 97.00 | 0.00 | 5.00 | 0.000 | 0.04 | 0.00 |
| clang | fused | 1,753 | 63.00 | 0.00 | 5.00 | 0.000 | 0.04 | 0.00 |

## 100% selected, clustered in blocks of 128

`cluster` · 131,072 frames · 131,072 events · 4,718,592 input bytes

| Compiler | Path | Code bytes | Instructions | Stack | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| gcc | switch | 1,077 | 63.83 | 0.00 | 6.50 | 0.000 | 46.92 | 0.00 |
| gcc | book | 576 | 64.83 | 4.00 | 6.50 | 0.000 | 23.47 | 0.00 |
| gcc | cursor | 1,178 | 89.83 | 0.00 | 12.50 | 0.000 | 62.60 | 0.00 |
| gcc | run | 973 | 64.83 | 0.00 | 6.50 | 0.000 | 46.92 | 0.00 |
| gcc | run_simd | 909 | 57.83 | 0.00 | 6.50 | 0.000 | 46.92 | 0.00 |
| gcc | split | 1,491 | 67.50 | 0.00 | 6.83 | 0.000 | 46.94 | 0.00 |
| gcc | shared | 1,570 | 99.50 | 0.00 | 6.83 | 0.000 | 46.97 | 0.00 |
| gcc | fused | 1,442 | 74.50 | 0.00 | 6.83 | 0.000 | 46.95 | 0.00 |
| clang | switch | 1,354 | 140.50 | 23.00 | 6.00 | 1.000 | 0.03 | 23.44 |
| clang | book | 483 | 74.83 | 4.00 | 8.00 | 0.000 | 62.51 | 0.00 |
| clang | cursor | 1,434 | 163.83 | 26.00 | 12.00 | 1.000 | 0.06 | 23.44 |
| clang | run | 1,426 | 131.00 | 15.00 | 7.00 | 0.000 | 46.88 | 0.00 |
| clang | run_simd | 1,365 | 108.00 | 10.00 | 7.00 | 0.000 | 46.89 | 0.00 |
| clang | split | 1,765 | 65.84 | 0.00 | 6.83 | 0.000 | 46.92 | 0.00 |
| clang | shared | 1,850 | 97.00 | 0.00 | 5.00 | 0.000 | 0.04 | 0.00 |
| clang | fused | 1,753 | 63.00 | 0.00 | 5.00 | 0.000 | 0.03 | 0.00 |

## Sparse matches, shuffled December frequencies

`2019-12-30-shuffled` · 1,048,576 frames · 27,474 events · 32,194,986 input bytes

| Compiler | Path | Code bytes | Instructions | Stack | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| gcc | switch | 1,077 | 41.59 | 0.00 | 8.93 | 0.974 | 26.70 | 584.77 |
| gcc | book | 576 | 31.87 | 0.10 | 7.95 | 0.000 | 26.70 | 0.00 |
| gcc | cursor | 1,178 | 14.03 | 0.00 | 4.21 | 0.000 | 33.07 | 0.01 |
| gcc | run | 973 | 14.65 | 0.00 | 4.34 | 0.000 | 34.45 | 0.00 |
| gcc | run_simd | 909 | 14.47 | 0.00 | 4.34 | 0.000 | 34.45 | 0.00 |
| gcc | split | 1,491 | 13.92 | 0.00 | 4.21 | 0.000 | 53.10 | 0.00 |
| gcc | shared | 1,570 | 14.81 | 0.05 | 4.21 | 0.000 | 53.11 | 0.00 |
| gcc | fused | 1,442 | 14.21 | 0.00 | 4.21 | 0.000 | 53.10 | 0.00 |
| clang | switch | 1,354 | 36.79 | 0.60 | 6.00 | 1.000 | 0.01 | 620.68 |
| clang | book | 483 | 37.01 | 2.05 | 8.97 | 0.000 | 26.68 | 0.00 |
| clang | cursor | 1,434 | 16.96 | 0.68 | 4.21 | 0.026 | 26.91 | 8.12 |
| clang | run | 1,426 | 17.34 | 0.47 | 4.33 | 0.000 | 32.40 | 0.00 |
| clang | run_simd | 1,365 | 16.76 | 0.34 | 4.33 | 0.000 | 32.40 | 0.00 |
| clang | split | 1,765 | 14.75 | 0.00 | 4.21 | 0.000 | 52.76 | 0.00 |
| clang | shared | 1,850 | 15.58 | 0.00 | 4.15 | 0.000 | 51.77 | 0.00 |
| clang | fused | 1,753 | 14.69 | 0.00 | 4.15 | 0.000 | 51.77 | 0.00 |

## 50% selected, shuffled

`rate-5000` · 131,072 frames · 65,536 events · 4,718,592 input bytes

| Compiler | Path | Code bytes | Instructions | Stack | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| gcc | switch | 1,077 | 52.42 | 0.00 | 7.75 | 0.500 | 587.62 | 361.06 |
| gcc | book | 576 | 47.92 | 2.00 | 7.25 | 0.000 | 586.17 | 0.00 |
| gcc | cursor | 1,178 | 50.92 | 0.00 | 8.25 | 0.000 | 782.02 | 0.03 |
| gcc | run | 973 | 50.95 | 0.00 | 8.01 | 0.000 | 761.68 | 0.00 |
| gcc | run_simd | 909 | 47.45 | 0.00 | 8.01 | 0.000 | 761.67 | 0.00 |
| gcc | split | 1,491 | 44.26 | 0.00 | 6.67 | 0.000 | 692.63 | 0.00 |
| gcc | shared | 1,570 | 60.76 | 0.50 | 6.67 | 0.000 | 692.67 | 0.00 |
| gcc | fused | 1,442 | 48.76 | 0.00 | 6.67 | 0.000 | 692.64 | 0.00 |
| clang | switch | 1,354 | 87.25 | 11.50 | 6.00 | 1.000 | 0.04 | 805.76 |
| clang | book | 483 | 55.42 | 3.00 | 8.50 | 0.000 | 577.74 | 0.00 |
| clang | cursor | 1,434 | 88.42 | 13.00 | 8.00 | 0.500 | 499.80 | 249.19 |
| clang | run | 1,426 | 84.28 | 8.25 | 8.01 | 0.000 | 637.21 | 0.00 |
| clang | run_simd | 1,365 | 73.03 | 5.75 | 8.01 | 0.000 | 637.22 | 0.00 |
| clang | split | 1,765 | 42.93 | 0.00 | 6.67 | 0.000 | 693.07 | 0.00 |
| clang | shared | 1,850 | 58.76 | 0.00 | 5.75 | 0.000 | 500.04 | 0.00 |
| clang | fused | 1,753 | 41.76 | 0.00 | 5.75 | 0.000 | 500.05 | 0.00 |
