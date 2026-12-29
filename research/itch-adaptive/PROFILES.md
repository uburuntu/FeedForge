# Instruction paths on sparse and dense matches

[Findings](README.md) · [Profile archive](profiles.zip) · [Collector](diagnose.py)

These follow-up profiles use the same timed executables after the native trials. Callgrind (valgrind-3.24.0) counts instructions and models branch prediction. Counts cover three complete replay calls including callees. Every input has 131,072 frames totaling 4,718,592 bytes. The two 50% streams have different payload populations. The window variant has separately compiled block functions and lacks a comparable single entry point. We excluded it from this diagnostic.

Instructions, conditional branches and indirect branches are per frame. Misses are **simulated misses per 1,000 frames**. No simulator duration is a performance estimate. The [methods](../itch-sparse/MECHANISM.md) explain the limits of inference on this VM.

## 2.62% selected

| Compiler | Path | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|
| gcc | switch | 41.60 | 8.93 | 0.974 | 26.53 | 703.79 |
| gcc | book | 31.89 | 7.96 | 0.000 | 26.50 | 0.00 |
| gcc | table | 34.81 | 8.93 | 0.000 | 26.52 | 0.00 |
| gcc | cursor | 14.04 | 4.22 | 0.000 | 41.75 | 0.04 |
| gcc | simd | 34.62 | 8.93 | 0.000 | 26.52 | 0.00 |
| gcc | run | 14.66 | 4.35 | 0.000 | 49.18 | 0.00 |
| gcc | run_simd | 14.48 | 4.35 | 0.000 | 49.18 | 0.00 |
| clang | switch | 36.79 | 6.00 | 1.000 | 0.04 | 736.65 |
| clang | book | 37.02 | 8.97 | 0.000 | 26.54 | 0.00 |
| clang | table | 39.44 | 7.97 | 0.000 | 26.52 | 0.00 |
| clang | cursor | 16.95 | 4.21 | 0.026 | 27.02 | 13.21 |
| clang | simd | 38.83 | 7.97 | 0.000 | 26.51 | 0.00 |
| clang | run | 17.34 | 4.33 | 0.000 | 36.82 | 0.00 |
| clang | run_simd | 16.77 | 4.33 | 0.000 | 36.83 | 0.00 |

## 50% shuffled

| Compiler | Path | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|
| gcc | switch | 52.42 | 7.75 | 0.500 | 587.62 | 361.06 |
| gcc | book | 47.92 | 7.25 | 0.000 | 586.17 | 0.00 |
| gcc | table | 49.42 | 7.75 | 0.000 | 587.61 | 0.00 |
| gcc | cursor | 50.92 | 8.25 | 0.000 | 782.02 | 0.03 |
| gcc | simd | 45.92 | 7.75 | 0.000 | 587.61 | 0.00 |
| gcc | run | 50.95 | 8.01 | 0.000 | 761.68 | 0.00 |
| gcc | run_simd | 47.45 | 8.01 | 0.000 | 761.67 | 0.00 |
| clang | switch | 87.25 | 6.00 | 1.000 | 0.04 | 805.76 |
| clang | book | 55.42 | 8.50 | 0.000 | 577.74 | 0.00 |
| clang | table | 83.50 | 7.50 | 0.000 | 579.21 | 0.00 |
| clang | cursor | 88.42 | 8.00 | 0.500 | 499.80 | 249.19 |
| clang | simd | 72.00 | 7.50 | 0.000 | 579.20 | 0.00 |
| clang | run | 84.28 | 8.01 | 0.000 | 637.21 | 0.00 |
| clang | run_simd | 73.03 | 8.01 | 0.000 | 637.22 | 0.00 |

## 50% in alternating 64-frame phases

| Compiler | Path | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|
| gcc | switch | 52.42 | 7.75 | 0.500 | 382.48 | 360.44 |
| gcc | book | 47.92 | 7.25 | 0.000 | 387.12 | 0.00 |
| gcc | table | 49.42 | 7.75 | 0.000 | 382.48 | 0.00 |
| gcc | cursor | 50.92 | 8.25 | 0.000 | 357.82 | 0.00 |
| gcc | simd | 45.92 | 7.75 | 0.000 | 382.47 | 0.00 |
| gcc | run | 40.05 | 5.61 | 0.000 | 396.25 | 0.00 |
| gcc | run_simd | 36.55 | 5.61 | 0.000 | 396.25 | 0.00 |
| clang | switch | 87.25 | 6.00 | 1.000 | 0.04 | 636.85 |
| clang | book | 55.42 | 8.50 | 0.000 | 286.57 | 0.00 |
| clang | table | 83.50 | 7.50 | 0.000 | 293.52 | 0.00 |
| clang | cursor | 88.42 | 8.00 | 0.500 | 73.35 | 250.43 |
| clang | simd | 72.00 | 7.50 | 0.000 | 293.53 | 0.00 |
| clang | run | 73.61 | 5.83 | 0.000 | 304.72 | 0.00 |
| clang | run_simd | 62.14 | 5.83 | 0.000 | 304.72 | 0.00 |

## 100% selected

| Compiler | Path | Instructions | Conditional | Indirect | Conditional misses | Indirect misses |
|---|---|---:|---:|---:|---:|---:|
| gcc | switch | 63.83 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | book | 64.83 | 6.50 | 0.000 | 567.83 | 0.00 |
| gcc | table | 64.83 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | cursor | 89.83 | 12.50 | 0.000 | 566.90 | 0.00 |
| gcc | simd | 57.83 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | run | 64.83 | 6.50 | 0.000 | 566.70 | 0.00 |
| gcc | run_simd | 57.83 | 6.50 | 0.000 | 566.70 | 0.00 |
| clang | switch | 140.50 | 6.00 | 1.000 | 0.03 | 500.62 |
| clang | book | 74.83 | 8.00 | 0.000 | 388.13 | 0.00 |
| clang | table | 130.00 | 7.00 | 0.000 | 388.99 | 0.00 |
| clang | cursor | 163.83 | 12.00 | 1.000 | 0.06 | 500.62 |
| clang | simd | 107.00 | 7.00 | 0.000 | 389.00 | 0.00 |
| clang | run | 131.00 | 7.00 | 0.000 | 388.98 | 0.00 |
| clang | run_simd | 108.00 | 7.00 | 0.000 | 388.99 | 0.00 |
