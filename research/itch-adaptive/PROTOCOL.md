# Adaptive dispatch experiment

## Decision before collection

Can one generated replay path retain the [sparse result](../itch-sparse/README.md) and avoid a dense penalty? The primary candidate is **run + SSSE3** (`run_simd`). We chose it after short exploratory code screens on this VM, including some with concurrent compilation. We discarded all exploratory timings. These are familiar mixes, not blind data. The four changing streams are new. Do not pick a different winner per workload.

Use the following screens separately for GCC and Clang, then count how many comparisons pass. Cost means candidate time per input frame divided by control time per input frame. Smaller is better.

| Question | Inputs | Reference | Screen |
|---|---|---|---|
| Keep sparse performance? | Shuffled December and August matches | Checked pointer loop | At most 1.05× in every session |
| Retain the lead against itch-book? | Same four compiler × mix comparisons | groovg/itch-book | At most 0.95× in every session and faster in at least 18 of 24 paired trials |
| Avoid a dense regression? | December and August orders, grouped and shuffled | Shipped switch | At most 1.05× in every session |
| What if every frame is selected? | 100% matches | Shipped switch | Same 1.05× screen, reported separately |

The 5% margin is a practical tolerance. It carries no statistical confidence level. Also show the median across sessions and any reversal. A claim spanning a row requires **every** comparison in it to pass. Distinguish typical behavior from this stricter repeatability test. Report the static alternatives even if they do better. Test the scalar run loop against the size table and the composite against table + SSSE3 to isolate dispatch from field extraction. The broad orders and 100% matches consumers do different work.

## Eight paths

- [Shipped switch](../../src/feedforgec/emit_cpp.cpp), [itch-book](https://github.com/groovg/itch-book/tree/b502b002abf650760b79c010b3ae3a8f82896ae8), [size table](../itch-comparison/probe/lookup.patch), [checked cursor](../itch-sparse/skip.inc) and [size table + SSSE3](../itch-acceleration/packed/generate.py) are historical controls. Recompile all and measure again.
- [Run](adaptive.inc) uses the size table decoder. After an ordinary known skip it checks the next run with the previous cursor. It stops at the first prefix it cannot prove safe. It has no history beyond the current skip.
- [Window](adaptive.inc) starts in ordinary mode. Give the block all frames starting before its 8,192-byte target. Start the next block at the next prefix. Use the cursor ahead of ordinary decoding in the next block if the last one emitted at most one event per eight input frames. Use the actual span end for validation. Permit the last owned frame to cross the block boundary.
- Run + SSSE3 combines the same run policy with the historical SSSE3 transform for the two tested projections. It is an x86 experiment. The shuffle loads a full 16-byte window inside a size-checked payload, including some bytes outside the requested fields. It delivers only the requested values. This is a reason to keep it outside the public generator's projected-load contract.

All policies reset on each replay. No advance sampling, side index, lookahead through callbacks, input-specific threshold, external profile, network, I/O or allocation in the measured replay. Frame readers and the chunked state machine share the underlying table decoder. Only one-shot replay adapts.

## Control and collection

1. Build on Linux x86-64 with SSSE3 and pinned [sources](../itch-comparison/sources.json). Compile both projects with the same GCC or Clang C++23 flags, `-O3 -DNDEBUG -fno-lto -mssse3`. The [original timed adapters](../itch-comparison/timing.hpp) use one four-word observer. Compare valid marker-free synthetic BinaryFILE records only. FeedForge and itch-book have different error and stop semantics. The study measures their integrated replay APIs.
2. Validate counts, ordered traces against independent references (optimized and ASan/UBSan), C++ allocation probes, timed observers and all header identities. Check each adaptive C++20 header with [772,392 sparse cases](../itch-sparse/GUARDS.md), [914 transition cases](TRANSITION.md) and streaming transcripts under both compilers. Reuse [extended schema tests](../itch-sparse/policy.py) for both scalar generators. Separately instrument generated headers to verify scan decisions against a [tag model](behavior.py). No instrumentation enters the timed binaries.
3. Use [prior inputs](../itch-sparse/cases.py) including the two historical frequency mixes at 1,048,576 frames in two orders, a flat sparse mix, and five 131,072-frame constant-byte sweeps. Add four [phase permutations](REGIMES.md). Run 18 projection and input combinations under each compiler. Preserve all profiles and cases.
4. Pin three sequential sessions to guest CPUs 3, 4 and 1 on one VM. Each session uses [a fresh deterministic schedule](design.py). Interleave the 36 comparisons in each of eight blocks. Permute labels and rows of an eight-treatment Williams design independently for each comparison. Every implementation occupies each position once and follows every other implementation once within blocks per session.
5. Launch 6,912 fresh processes. Each verifies a full aligned pass before doubling repetitions to a 6 ms target, warms once and records five batches. The timer includes callbacks and observer checks per pass. Input loading, memory checks between batches, process startup and calibration are outside the samples. No concurrent build, profiler or other benchmark during collection.
6. Use median batch cost per input frame per process. Match within the same block, take `exp(median(log(candidate / reference)))` per session, then the median of the three session ratios. Report absolute costs as the median of session medians. Ratios of those absolute costs estimate something different. Retain every process and batch. Flag a process if any batch is at most 3 ms, MAD exceeds 5% of the median or p95 minus p05 exceeds 20% of the median, using inclusive interpolation.

The VM exposes guest CPUs and a shared host. Scheduling and layout can influence rankings. All changes of density are synthetic. Frame cost is a throughput measure and cannot establish exchange-to-application latency.
