# Does the callback change the result?

This Clang follow-up reruns four decoders with each of two observers. Every comparison pairs **the same observer** on the same stream and CPU in the same block.

| Observer | Dense lead vs itch-book | December vs Run + SSSE3 ≤1.05× | August vs Run + SSSE3 ≤1.05× | Cluster lead vs itch-book |
|---|---|---|---|---|
| uniform | yes | yes | yes | yes |
| varied | yes | yes | yes | yes |

## Time per input frame

Each cell is the median of three session medians in nanoseconds. Lower is better.

| Stream | Observer | itch-book | Run + SSSE3 | Split | Fused |
|---|---|---:|---:|---:|---:|
| rate-10000 | uniform | 7.019 | 9.349 | 5.573 | 3.465 |
| rate-10000 | varied | 6.760 | 6.577 | 5.827 | 5.756 |
| 2019-12-30-shuffled | uniform | 3.202 | 2.514 | 2.348 | 2.298 |
| 2019-12-30-shuffled | varied | 3.320 | 2.565 | 2.313 | 2.312 |
| 2019-08-30-shuffled | uniform | 3.308 | 2.464 | 2.406 | 2.392 |
| 2019-08-30-shuffled | varied | 3.400 | 2.528 | 2.547 | 2.342 |
| cluster | uniform | 4.743 | 6.370 | 3.762 | 3.453 |
| cluster | varied | 4.598 | 4.694 | 3.266 | 3.441 |

## Paired Fused time divided by control time

Ratios below one favor Fused. A lead requires ≤0.95× in all three sessions and at least 18 faster pairs. Within means every session ratio is ≤1.05×. The screens apply separately to each comparison.

| Stream | Observer | Control | Session ratios | Median | Faster | Screen |
|---|---|---|---:|---:|---:|---|
| rate-10000 | uniform | book | 0.4758 / 0.4930 / 0.5025 | 0.4930× | 24/24 | lead |
| rate-10000 | uniform | run_simd | 0.3718 / 0.3749 / 0.3659 | 0.3718× | 24/24 | lead |
| rate-10000 | uniform | split | 0.6210 / 0.6084 / 0.6038 | 0.6084× | 24/24 | lead |
| rate-10000 | varied | book | 0.8387 / 0.8433 / 0.8113 | 0.8387× | 24/24 | lead |
| rate-10000 | varied | run_simd | 0.8226 / 0.8737 / 0.8637 | 0.8637× | 23/24 | lead |
| rate-10000 | varied | split | 0.9683 / 0.9623 / 0.9768 | 0.9683× | 17/24 | within |
| 2019-12-30-shuffled | uniform | book | 0.7014 / 0.7219 / 0.6947 | 0.7014× | 24/24 | lead |
| 2019-12-30-shuffled | uniform | run_simd | 0.9079 / 0.9129 / 0.9240 | 0.9129× | 21/24 | lead |
| 2019-12-30-shuffled | uniform | split | 0.9572 / 1.0102 / 0.9545 | 0.9572× | 13/24 | within |
| 2019-12-30-shuffled | varied | book | 0.6554 / 0.6951 / 0.6564 | 0.6564× | 24/24 | lead |
| 2019-12-30-shuffled | varied | run_simd | 0.9196 / 0.8710 / 0.9173 | 0.9173× | 22/24 | lead |
| 2019-12-30-shuffled | varied | split | 1.0121 / 0.9519 / 1.0147 | 1.0121× | 13/24 | within |
| 2019-08-30-shuffled | uniform | book | 0.7309 / 0.7181 / 0.6958 | 0.7181× | 24/24 | lead |
| 2019-08-30-shuffled | uniform | run_simd | 0.9285 / 1.0006 / 0.9749 | 0.9749× | 17/24 | within |
| 2019-08-30-shuffled | uniform | split | 0.9582 / 0.9899 / 0.9901 | 0.9899× | 13/24 | within |
| 2019-08-30-shuffled | varied | book | 0.7066 / 0.7384 / 0.7240 | 0.7240× | 24/24 | lead |
| 2019-08-30-shuffled | varied | run_simd | 0.9545 / 0.9486 / 0.9305 | 0.9486× | 19/24 | within |
| 2019-08-30-shuffled | varied | split | 1.0340 / 1.0261 / 0.9609 | 1.0261× | 14/24 | within |
| cluster | uniform | book | 0.7495 / 0.7431 / 0.7503 | 0.7495× | 23/24 | lead |
| cluster | uniform | run_simd | 0.5477 / 0.5271 / 0.5228 | 0.5271× | 24/24 | lead |
| cluster | uniform | split | 0.9763 / 0.9126 / 0.9223 | 0.9223× | 19/24 | within |
| cluster | varied | book | 0.7189 / 0.7083 / 0.7157 | 0.7157× | 24/24 | lead |
| cluster | varied | run_simd | 0.6755 / 0.7272 / 0.7359 | 0.7272× | 24/24 | lead |
| cluster | varied | split | 0.9683 / 0.9927 / 1.0146 | 0.9927× | 12/24 | within |

## What changed

The uniform observer reuses the four timed binaries, checked against [their hashes](measurements.zip).
For the varied observer, [consumer.py](consumer.py) changes only `Trace::match` in a disposable
copy of the [harness](../itch-comparison/verify.hpp). Both observers update the same four
64-bit words from tag, stock locate, timestamp, shares and match number. Both count events.
The uniform update rotates a word left by 13 then adds the field and one, modulo 2⁶⁴.
Tag and match number share word zero. Varied keeps the header updates and all E updates.
For C, XOR shares and match number into their respective words, then rotate by 7 and 19.
For P, add instead, then rotate by 17 and 5. Clang is free to inline and combine operations.
Changing arithmetic can affect both callback cost and the generated decoder code.

All streams are synthetic. `rate-10000` interleaves E/C/P, `cluster` groups a separate
100%-selected stream by tag within 128-frame windows, and the two sparse streams use shuffled historical
frequencies. Offline verification regenerates each input and ordered 21-byte event trace,
checks both hashes and computes the varied observer independently in Python.
Every process must match the reference counts, byte size and four final words.

## Measurement and replication

Debian clang version 19.1.7 (3+b1), `-std=c++23 -O3 -DNDEBUG -fno-lto -mssse3`, AMD EPYC 9V74 80-Core Processor.
Three sequential pinned sessions use CPUs 3 4 1. Each stream and session gets a randomized
eight-treatment Williams square. Each of eight blocks runs all eight combinations in fresh
processes. Positions and ordered adjacent pairs within each stream's square are balanced. Seeds and
raw outputs are in [consumer.zip](consumer.zip). The first session of the [main study](PROTOCOL.md)
showed high within-process variation, so we doubled the calibration target for this follow-up.
Double passes to ≥12 ms, warm up once and take the median of five batches divided by passes
and frames. Keep the same warning thresholds. Evaluate each observer separately. Results from
the two collections are never pooled.
For each session exponentiate the median of eight paired log ratios. Report the median of
three session ratios and count faster pairs across all 24 blocks. Quality flags affected
326 of 768 processes. All remain in the results. This sensitivity test measures replay
throughput including the observer on one host. It cannot predict arbitrary strategy callbacks.

Run from `research/itch-dense`. For fresh timings, use the build directory and archive
from the same dense run. Choose three distinct available CPUs and a new output directory.

```sh
python3 consumer.py verify
python3 consumer.py collect --work results/build --main measurements.zip --out results/new-consumer --cpus 3 4 1
python3 consumer.py verify results/new-consumer/consumer.zip
```
