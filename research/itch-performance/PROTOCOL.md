# Three ITCH experiments on Linux x86-64

**Decision.** Find out which low-level changes deserve a second measurement on dedicated hardware. Preserve the public compiler, checked decoder and outputs throughout. Use deterministic, synthetic records. Report both compilers, every workload, slowdowns, ties and all accepted observations. Code inspection and smoke runs inform this design. This is an exploratory pilot.

## Boundaries

| Experiment | Work inside the timer | Control | Repeats |
|---|---|---|---|
| [Timestamp](timestamp/experiment.py) | 256 independent big-endian six-byte reads, then separately the full framed orders replay | Shipped byte reader | 8 balanced blocks per case |
| [Working set](footprint/experiment.py) | Indexed traversal of 64-byte slots and checked decoding of preframed messages | Read only length and tag, plus the stock dispatch switch | 6 blocks covering every order of the three paths |
| [Tails](tails/experiment.py) | One checked payload decode and its field consumer between timestamp reads | Empty bracket on the same descriptors and separate whole-pass timing | 8 paired blocks per case |

Each experiment has a different observer and unit of work. Compare paths within a row of the same workload on the same compiler. Do not combine elapsed times across experiments.

1. **Timestamp.** Does replacing six byte loads with two exact-width loads improve broad orders replay? Compare 4+2, 2+4 and two overlapping 4-byte loads. All reads stay inside six bytes. Probe offsets 0, 1, 56 and 58 through 63 from a 64-byte boundary. The last five cross a line. Use both shuffled and locally grouped synthetic December orders. If the hot loop and replay disagree, inspect the compiler output before proposing a change.
2. **Working set.** Does the size table still help when logical order stays fixed and physical locality changes? Sweep twelve arenas from 16 KiB to 128 MiB, plus one 32-bit index per slot. Use the same index access on linear and permuted layouts. Repeat a 256-record tile within each layout to hold tag order constant as the arena grows. Repeat with six tiles. The tile can train a branch predictor. Cache sizes reported by a VM are reference points. Prefetch, translations, page placement, shared resources and virtual scheduling can affect the result.
3. **Tails.** Can this timer resolve an individual decode at p99 and p99.9? Use the frozen 2.62% selection corpus in both arrangements and report emitted and skipped records separately. Keep histograms of 4 × 131,072 samples per process and equally many empty intervals. Calibrate ticks against `CLOCK_MONOTONIC_RAW` before and after. Reject TSC_AUX changes and reversed intervals. Keep true zero intervals, interruptions and extreme bins. Never subtract quantiles. Compare whole-loop instrumented and unbracketed rates to expose observer cost.

## Run discipline

Use GCC and Clang with `-std=c++23 -O3 -DNDEBUG -fno-lto` for timed code. Generate dispatch headers with the pinned compiler inputs, verify their SHA-256s against the earlier dispatch pilot and compare outputs with independent readers. Capture compiler versions, binary hashes, source hashes, topology, affinity, time and process metadata. Use a clean Git checkout. Finish all builds first. Run sequentially on one allowed logical CPU with no external profiling during timing.

For repeated throughput tests use the median per batch series, then the median of those trial estimates. Compute relative cost as `exp(median(log(candidate / stock)))` across matched blocks. A value of 0.80 means 20% lower time. Show dispersion and paired counts. For distributions, take the nearest-rank quantile in each process before computing the median across eight processes. Distinguish the largest recorded interval from a typical high percentile. A million samples within a loop do not supply a million independent replications.

A failed validation invalidates the affected run. Preserve any failed attempt and start the full suite in a fresh directory after fixing the cause. Never rerun a cell to improve a ranking. These CPU-only loops omit network arrivals, queueing, pacing and order handling. No service-level, causal cache-miss or production-latency claims follow.
