# Before timing · replay service time under load

## Questions and decision rules

The [dense experiment](../itch-dense/README.md) established throughput on long spans. Here the unit is **one call on exactly 64 complete, length-prefixed frames**, including framing, validation, callbacks and completion checks. We ask how long a caller waits for that work. The two primary tests use Clang, Fused, the per-locate [activity callback](ACTIVITY.md) and wide keys.

| Test | Stream | Control | Criterion |
|---|---|---|---|
| Does the dense lead survive at p99? | 100% selected | itch-book | Fused p99 ≤0.95× in all three sessions and lower in at least 9 of 12 pairs |
| Is the earlier sparse result preserved at p99? | 2.62% selected | Run + SSSE3 | Fused p99 ≤1.05× in all three sessions |

Evaluate the two questions separately. No alternate winner, schedule or metric can replace a failed primary test. Repeat these diagnostics under GCC and with hot keys. Also report absolute times, ties, the shipped switch, mixed traffic and the legacy field consumer. We chose the rules after development smoke tests and before the balanced collection. The 5% margins are engineering tolerances without statistical confidence levels.

## Treatments and controls

- Rebuild [the same four decoder sources](../itch-dense/headers.json) for both consumers, with GCC and Clang, C++23, `-O3 -DNDEBUG -fno-lto -mssse3`. Check pinned generated headers and external revisions. All decoders use their own whole-span replay API and the same observation logic. Also run ASan/UBSan builds over every tape on a shorter schedule. The [builder](build_probe.py) checks the output of every executable.
- Use three [tape pairs](TAPES.md) at 100%, 50% and 2.62% selection. The new locates differ from the older benchmark. For each density, only the locate bytes of selected events change between hot and wide. The fold control applies the [old arithmetic](../itch-comparison/verify.hpp) to the same fields. The activity monitor maintains eight words in each aligned 64-byte row over repeated passes. Both locality variants allocate the entire 4 MiB array. Distinct rows touched give an address footprint, independent of cache residency.
- Compare 16, 64 and 256 frames on dense activity, both localities. All other treatments use 64. Pre-index non-overlapping windows that end at frame boundaries and cover the entire 131,072-frame tape in order. No end markers, carryover, extra readable padding or partial final batches are supplied to a decoder. The tape is contiguous and begins at a 64-byte boundary. The [Fused prefix](../itch-dense/LOWERING.md) requires 257 bytes remaining, evaluated against the end of **each call**. Compute its coverage from exact lengths.
- The [probe](probe.cpp) compares the API's consumed bytes, status, frame counts and observed callback delta with the index for every burst. After each scan series verify the final observer words or the whole activity digest against [an independent wire reader](oracle.py). The fold resets at each tape pass. Activity accumulates across one warmup and 32 measured passes, with separate initialized tables for timed, plain and interference scans. No reset, allocation, printing or histogram update occurs inside a burst.

## Measurement

The harness launches 1,536 fresh processes. Use sequential sessions pinned to CPUs 3, 4 and 1 on one Linux x86-64 guest. Each has 32 cells and four randomized blocks. Independently permute the labels and rows of a four-treatment Williams square per cell. Each path occupies each position once and follows every other path once within a block across the four rows. Shuffle cell order per block. Seeds and reconstruction are in [latency.py](latency.py). No builds, profilers or other benchmarks during native collection.

Each process runs these scans once to warm up and 32 times for measurement, rotating their order by session, block and pass. The timed and plain scans share the same non-inlined entry point. The state and result are observable before the closing timestamp.

1. **Timed.** Read the descriptor outside the bracket, execute the complete call, record elapsed TSC ticks after the closing boundary. The tick histogram includes stalls and interruptions. For sparse windows preserve two additional exact histograms split by whether any callback fired.
2. **Empty.** Keep descriptor preparation, clock reads, compiler barriers and sample stores without calling the decoder. Report this distribution separately. Subtracting percentiles would not recover an uninstrumented distribution.
3. **Plain.** Time the entire pass with `CLOCK_MONOTONIC_RAW` and the same windowing and status checks. The per-frame result estimates throughput without per-call clocks. Also time whole instrumented passes to expose measurement perturbation.

Each timestamp uses `RDTSCP` followed by `LFENCE` with a compiler memory barrier, assuming guest fence ordering. This measures elapsed ticks through the call, without requiring its stores to be globally visible. Reject a changing AUX, migration, backwards timestamp or affinity drift detectable by the probe. Calibrate each process with six timestamp-to-raw-clock comparisons, three before and three after, using the median ticks/ns. The kernel clock may use the same counter. These are elapsed ticks, distinct from core cycles. Retain clock histograms, calibration spread, context switches and minor faults. Keep every valid observation.

## Competing data access

After the regular scans, dense 64-frame activity processes repeat with a separate activity table. Visit one word per line of a separate 2 MiB buffer immediately before every 32nd burst, outside its bracket. Rotate the offset by one position each pass. Each of 2,048 distinct windows follows the sweep exactly once. Preserve histograms for the first call after a sweep, the next call in that pass (2,047 samples) and the remainder (61,441, including the pass-boundary exception). Compare the first and next groups within this scan. These groups are nearly matched by window, and differ in time since competing work. This intervention does not force a particular eviction, flush a cache or measure hardware misses. The pressure scan runs last, so comparisons against the earlier ordinary scan also involve order and address effects.

## Reduction and limits

Find nearest-rank p50, p90, p99, p99.9 and the maximum in each process histogram. Absolute times use the median of four process quantiles per session, then the median across three sessions. Maxima retain the single worst observation. Form a time ratio using raw tick quantiles in each matched block, exponentiate the median log ratio within each session and take the median across sessions. Smaller ratios mean less time. Compare full-pass times in nanoseconds. Pairing across different cells uses the same block but different process slots. Never pool populations or time series across processes.

At width 64 each process contributes 65,536 measured windows, with only 65 observations strictly above the p99.9 rank. The post-sweep p99 rests on about 20 observations beyond its rank and p99.9 on just two. Preserve maxima and outliers. Treat extreme tails on this shared VM as diagnostics. The benchmark excludes arrival spacing, network, queueing, waiting to fill a batch and any externally imposed interruption before the opening clock read. It cannot estimate individual message latency or an exchange-to-strategy service level.
