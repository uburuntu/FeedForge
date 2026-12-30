# From the experimental compiler to `replay_checked`

[All results](RESULTS.md) · [Longer batches](SUSTAINED.md) · [Generated code](LOWERING.md) · [Instruction counts](PROFILES.md) · [Protocol](PROTOCOL.md) · [Raw records](measurements.zip) · [Measured revision](https://github.com/uburuntu/FeedForge/tree/374971f064c5083022d093d1e2d4905ae4c3451d)

**The integrated profile led both the default decoder and itch-book on
all three primary Clang matches workloads.** Changing the callback reversed
the dense comparison with itch-book. This run was unusually noisy, with
timing warnings in 1,495 of 1,536 processes. Treat the sizes of the gains as
exploratory.

![Paired wall and thread CPU time ratios for two compilers and eight workload and callback combinations](figures/overview.svg)

Each cell compares the new profile with one control on the same synthetic
input. A ratio of 0.70× means 30% less time per input frame. The letters
summarize **all three sessions**. A favorable median can hide a missed
session. [See each ratio and all 24 paired wins or losses.](RESULTS.md#all-wall-time-comparisons)

## What changed

We generated both headers with the same compiler, changing only
`profile` from `"portable_checked"` to `"replay_checked"`.
The default outputs matched the v1.0 switch byte for byte after normalizing
the generator version. The [matches input](../itch-comparison/narrow.toml)
can share loads across executions, priced executions and trades. The
[orders input](../../pipelines/order_events.toml) has eight different event
layouts, so it takes the more general path.

| Clang 19.1 · matches | Replay / default | Replay / itch-book | Faster pairs vs itch-book |
|---|---:|---:|---:|
| 2.62% selected · December | 0.302× | 0.648× | 19 / 24 |
| 2.63% selected · August | 0.307× | 0.815× | 20 / 24 |
| 100% selected · uniform | 0.335× | 0.518× | 21 / 24 |
| 100% selected · varied | 0.861× | 1.029× | 10 / 24 |
| 100% selected · uniform + activity | 0.922× | 1.158× | 8 / 24 |

The last three rows replayed exactly the same bytes. The varied callback
changes the arithmetic by event type. The activity callback keeps the
original arithmetic and updates a 4 MiB table. With those updates, Clang
also lost to the default in one session by 27.2%. GCC favored Replay in
20 of 24 activity pairs against the default and 23 of 24 against itch-book.

**Six of ten preservation checks against the default passed.** Both Clang
callback variations missed the 5% limit in one session. Both GCC orders
comparisons missed it too. Shuffled orders took 9.5% longer in the median
paired comparison under GCC, but 18.8% less time under Clang.

We also rebuilt the adapter against the [experimental Fused header](../itch-dense/README.md).
Replay took 2.8%, 2.9% and 5.6% longer in the three primary comparisons
against that path. All three missed the session limit. This run supports
trying `replay_checked` for selective matches. Measure the actual consumer
before changing an existing pipeline.

The [callback follow-up](../itch-callbacks/README.md) isolates the
generated visitor call and retests both observers against these exact binaries.

## Do longer trials change the conclusion?

The [follow-up](SUSTAINED.md) raised the batch target from 6 to 50 ms
and balanced the three remaining paths across all six execution orders.
On the same three Clang matches inputs, Replay won 54 of 54 pairs against
the default and 45 of 54 against itch-book. The December comparison with
itch-book narrowed to 0.975× in one session. We would no longer clear the
5% margin there.

The stateful Clang callback and shuffled GCC orders each split the pairs
9–9 against the default. In the latter case the session ratios ranged
from 0.791× to 1.123×. Longer batches still left 250 of 270 processes
flagged. The direction on the primary workloads held up better than the
size of the effect. We kept the original screens and all observations.

## What changed in the loop

On the December shuffle, [Callgrind](PROFILES.md) counted 14.80 instructions
per frame for Clang Replay, down from 36.79 for Default. The tag lookup
removed an indirect branch. On the fully selected input, Clang Replay
executed 69 instructions per frame versus 63 for Fused. With event-specific
arithmetic, Clang [moved the Replay visitor out of line](LOWERING.md).
The gap widened to 87.67 versus 59 despite nearly identical simulated
conditional miss rates.

GCC shows the trade-off from the other side. On the fully selected input,
Replay executed **more** instructions than Default (72.50 versus 63.83)
while modeled conditional misses fell from 567 to 389 per thousand frames.
The simulator describes one predictor model. Actual hardware counters
would be needed to attribute the timing differences to branch prediction.

## What it costs

In the matches binaries, Replay added 1,643 bytes of read-only data under
GCC and 1,633 under Clang. Executable code grew by 464 bytes under GCC
and shrank by 64 under Clang. For orders, code shrank by 224 bytes and
1,360 bytes respectively. These are whole executable sections.
[Compilation CPU time](RESULTS.md#build-costs) moved in opposite directions
between compilers. Three builds on this busy guest cannot establish a
repeatable compile-time difference.

## How much weight to put on this run

The VM reported 50.9–54.3% stolen CPU ticks during these sessions. A
process was flagged if a batch ran for at most 3 ms, its within-process
MAD exceeded 5% of the median, or the p95–p05 spread exceeded 20%. Of
1,536 processes, 1,474 exceeded the spread threshold. All were kept.

The thread CPU clock surrounds the wall interval, so even the timer calls
can produce a small excess. CPU time exceeded wall time in 7,357 of 7,680
measured batches, including 138 by more than 1%. Guest CPU accounting
cannot reliably remove the effects of host scheduling. The wall clock
determines the screens.

This experiment measures single-thread throughput from memory. Even the
activity workload times complete replays. For 64-frame call p99, see the
[earlier burst study](../itch-latency/README.md). Error handling differs
across the [peer APIs](../itch-comparison/README.md).

## Reproduce

Verify the archive and rendered chart from the repository root with Python
3.11+. The verifier reconstructs both tables and checks process order,
calibration, reference hashes, observer outputs and the final activity digest.

```sh
cd research/itch-integration
python3 study.py verify
python3 figure.py
python3 sustain.py
python3 diagnose.py verify
```

For fresh timings use a clean checkout of the measured revision on Linux
x86-64 with SSSE3, GCC 14, Clang 19, libstdc++ with C++23 support, Git,
GNU binutils, CMake 3.25+, Ninja and Python 3.11+. The build fetches pinned
dependencies and regenerates historical headers with the original source.
For the recorded run we reused the hash-checked inputs and headers from
the [dense study](../itch-dense/README.md) via `--cache`. The commands below
start from scratch. Choose permitted CPUs and new output directories.

```sh
# From the repository root
cmake --preset release
cmake --build --preset release --target feedforgec --parallel 3
cd research/itch-integration
python3 study.py build --work results/build \
  --compiler ../../build/release/src/feedforgec/feedforgec
python3 study.py collect --work results/build --out results/run --cpus 0 1 2 3 4
python3 study.py verify results/run/measurements.zip --write results/rebuilt.md
```

For the [longer batches](SUSTAINED.md), keep the same build directory.
Copy `sustain.py` and `diagnose.py` from the published revision into the measured checkout
and place a copy of your verified `results/run/measurements.zip` beside
them as `measurements.zip`. Each script checks that its binaries match
the archive before running them. From `research/itch-integration`, run

```sh
python3 sustain.py --work results/build --out results/sustained --cpus 0 1 2 3 4
# Separately, with Valgrind installed
python3 diagnose.py collect --work results/build --out results/profiles
```

### Release binary check

After the trial revision was frozen, [an MSVC fix](https://github.com/uburuntu/FeedForge/commit/cd01157c11918e5ca99242b4ab8a380f60e5f708)
placed an unreachable return under `else` in the six-byte loader. Rebuilding
with the fix produced byte-identical generated headers and matched all eight
Replay executable hashes across Clang and GCC. That check applies to these
exact Linux builds. The original timing archive remains unchanged.

With the `v1.1.0` tag checked out and the recorded toolchains, rebuild the compiler
and run the check from the repository root.

```sh
python3 research/itch-integration/recheck.py \
  --compiler build/release/src/feedforgec/feedforgec
```
