# Before timing · changing symbol locality

## Decision rules

The earlier [callback study](../itch-latency/README.md) found that a fixed prefetch queue could lower dense p99 with wide keys but nearly doubled hot p99. The primary candidate here is **Guard** under Clang. GCC is a replication. Choose the candidate and rules after development checks on the two stationary inputs, before the balanced run. Lower ratios mean less time.

| Test | p99 criterion across three sessions |
|---|---|
| Fixed wide | Guard ≤0.95× direct in every session and lower in ≥16/24 pairs. Also ≤1.05× Hint 16 in every session |
| Fixed hot and rotating hot sets | Guard ≤1.05× direct in every session on each stream |
| Slow and fast switching | Within each stream and session, Guard ≤1.05× direct on hot calls and on the whole stream, and ≤1.05× Hint 16 on wide calls. Include the first call after every switch |

Require every row to claim retention across the tested regimes. Report failures independently. Apply the switching checks as diagnostics to skew, mixed and sparse. Also show whether the fixed Hint 16 advantage itself replicated, and compare whole-pass throughput. Thresholds express engineering tolerances. They have no statistical confidence interpretation. Inspect all session ratios and counts of lower, equal and higher times.

## Paths and state

- Use the prior generated Fused decoder for six paths. Direct writes [activity](../itch-latency/ACTIVITY.md) immediately. Hint 16 reuses the [bounded FIFO](../itch-latency/pending.hpp) with a write-intent prefetch. Stage requests each row early, buffers up to 64 selected updates in a linear array and applies them in order. All paths finish all their writes before the closing timestamp.
- Sample chooses direct or Hint 16. Batch chooses direct or Stage using the same predictor. Guard chooses direct or Stage with two switching thresholds. For a given compiler these six paths call the same three non-inlined replay kernels in one binary. Two further binaries use the earlier Run + SSSE3 decoder and [itch-book](https://github.com/groovg/itch-book) with direct updates. All controls are fresh builds on the same probe, C++23, `-O3 -DNDEBUG -fno-lto -mssse3`. Compare only within this collection.
- The [classifier](prefix.hpp) sees only the current span and its own history. A 512-byte direct-mapped table holds the last observed key per low-nine-bit index. A seven-bit high tag plus one distinguishes exact hits and reserves zero for empty. Inspected keys replace the slot, including keys before an early exit. Missing prefix bytes, invalid bounds or any unselected prefix record cause an immediate direct decision. Checked replay still starts at byte zero.
- Sample and Batch defer on three consecutive misses, exiting on the first hit. Guard starts direct and requires 16 consecutive misses to begin staging. While staging it examines three consecutive eligible records and requires two hits to return to direct. This aims to suppress both false activations on a new hot set and isolated hits on a wide stream.
- Use the [eight paired streams](STREAMS.md), pre-indexed in order into spans of exactly 64 complete frames. The status checks know the expected callback counts. The predictor never gets those counts. Offline target labels are loaded only after measurement. Persist the predictor, activity table and counters across one warmup and 32 measured passes, separately for timed and plain scans. Reset per-pass callback counts. The cold start is excluded. Tape wrap is a transition when the last and first regimes differ.
- For each replay verify status, consumed bytes, frames and selected count. Verify two full-state digests against the [independent wire reader](../itch-latency/oracle.py). Compare every timed decision with a [Python simulation](routing.py), preserving packed reference bits and a digest of the actual sequence. Also run the short sanitizer build on all stream/path combinations. Test prefix bounds and cross-policy state equivalence independently.

## Schedule, clocks and analysis

Use one Linux x86-64 guest, CPUs 3, 4 and 1 in sequence. Each session has eight blocks. For every compiler and stream independently permute path identities and row order in an eight-treatment Williams square. Each path occupies each position once, and each ordered neighbor pair occurs once. Randomize cell order per block. Use 3,072 fresh processes total, one at a time. Avoid other builds, timings and profilers during collection. Retain every valid trial. Abort on affinity, clock, source, binary or correctness failure.

Use the [earlier clock protocol](../itch-latency/PROTOCOL.md) with RDTSCP then LFENCE and memory barriers on both sides. Rotate timed, plain and empty passes. Charge prefix reads, routing, framing, callbacks and drains inside the timed call. Write samples and decision bits after the closing clock. Plain passes use the same dispatch without per-call clocks. Report empty timing and instrumented to plain overhead separately. Elapsed guest ticks include interruptions. The clock does not wait for all stores to become globally visible.

Keep exact tick histograms for all 65,536 calls per process, the empty bracket, and disjoint first and remaining calls in each regime. Rotate has a new hot set every 128 calls. Reconstruct the full hot and wide populations by adding bins within each process. Compare first calls at p50 and p90 because slow has only 256 first calls per direction per process. Report p99.9 and maxima as diagnostics. No outlier removal or clock subtraction.

For each process use nearest ranks. Convert absolute quantiles with the median of six calibration ratios, then take a median over eight trials and a median over sessions. Maxima keep the single largest observation. For comparisons divide matched tick quantiles within each block, take the exponential of the median log ratio for each session and the middle of those three ratios. Display ties separately. Dividing the displayed absolute times does not reproduce this estimator. No inference about live order latency, batch fill time, individual cache misses or production traffic follows from these synthetic service times.
