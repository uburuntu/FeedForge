# ITCH 5.0 benchmark protocol

**Protocol 0.2 · Native Apple silicon and Linux x86-64**

The [research and correctness checks](README.md) establish who can perform the job. This document defines the six-way experiment in [run.py](run.py). It is separate from [FeedForge benchmark contract 2.0.0](https://github.com/uburuntu/FeedForge/blob/1bc3877fb9a5c2c166a29360361f994fe0c1f9eb/docs/benchmarking.md), which covers internal comparisons. Preserve its existing cases, thresholds and historical claims.

## 1 · Commit to one main question

On one native arm64 thread, how much time does FeedForge's generated order-event replay take relative to groovg's handwritten selective parser over the **same valid preloaded frames**, with the **same observable fields**?

| Decision | Predeclared choice |
|---|---|
| Primary comparison | `ff` vs `book`, six-way run order, broad eight-event consumer |
| Main input | `2019-12-30-shuffled`, 1,048,576 frames, 32,194,986 bytes, 1,031,860 selected |
| Replication | `2019-08-30-shuffled` with frozen code and flags |
| Primary metric | Paired ratio of process medians in elapsed nanoseconds per **input frame** |
| Practical threshold | 5% lower time per frame, with uncertainty and replication requirements below |
| Secondary comparisons | `jump`, `overlay`, `eager`, `all`, grouped order and sparse projection |
| Explicit limits | Single-threaded steady-state replay of synthetic in-memory data. No claim about exchange traffic latency, order books, network I/O, P99 messages, energy or peak CPU performance. |

Freeze the measurement code, source pins, adapter review, emitted corpus hashes, timed checksum and schedule in a revision **before** opening comparative timing results. Both historical mixes have been inspected for correctness. The August mix is a replication workload, not a blind holdout. A later optimization study needs a separately reserved input. Keep all results, including losses.

## 2 · Define the work

### Shared framing

Give each public bulk API the exact same contiguous span. Frames consist of a big-endian two-byte length followed by the type and body. The span ends at the last complete frame boundary. It is deliberately a **fragment without an end marker**. The frame count excludes any terminator and the byte count includes every length prefix.

This resolves a real API difference. FeedForge reports `incomplete` at a clean fragment boundary. JumpCodeFrog treats a zero-length record as a stop before consuming it. groovg consumes it and stops. itchcpp treats it as padding. Accept FeedForge's incomplete status **only for a preverified fragment**, with exact counts and consumed offset. Keep incomplete distinct from complete session success everywhere else.

| Path | Acceptance conditions in addition to the reference trace |
|---|---|
| FeedForge | `incomplete`, all bytes consumed, exact frame, skip and callback counts, no unknowns |
| groovg | `consumed == size`, all frames counted, no end marker, no malformed or unknown records |
| JumpCodeFrog | Clean EOF, exact frames, messages and bytes, no limit, unknowns or size mismatches |
| itchcpp eager | All frames delivered before projection, zero malformed/unknown counts and no exception |
| itchcpp overlay | Delivered count equals input frames. No consumed offset is exposed. Require independent input preflight. |

Compare valid inputs as a common application task. Public APIs still perform different checks, copies and callback dispatch. Do not infer the cost of one instruction or of validation from a library-to-library delta. Use a controlled change in one implementation for a causal claim.

### Broad consumer

Preserve tag, stock locate and timestamp for every selected event. The table lists additional data in wire order. All fields stay unsigned, integer prices use the original scale, and fixed-width text keeps every byte, including trailing spaces.

| Tag | Remaining fields |
|---|---|
| A | Order ID, side, shares, eight stock bytes, price |
| F | The A fields plus all four attribution bytes |
| E | Order ID, executed shares, match ID |
| C | The E fields plus printable flag and execution price |
| X | Order ID, cancelled shares |
| D | Order ID |
| U | Old ID, new ID, shares, price |
| P | Order ID, side, shares, eight stock bytes, price, match ID |

The independent reference concatenates `payload[:3] + payload[5:]` on each selected frame, dropping only the tracking number. Each C++ adapter reconstructs this trace from decoded values. Compare every byte, every count and the original input after replay. Check the rolling digest independently against the Python reference. Trace construction and reference checks are untimed.

### Sparse consumer and controls

For E/C/P consume only the tag, stock locate, nanosecond timestamp, quantity and match number. Preserve this order and normalize executed shares and trade shares to the same width. Other types must incur native framing and validation work. The typed C++ [compiler experiment](codegen.py) already checks this observer in FeedForge. Each adapter must reproduce the exact 21-byte trace per selected event before timing this secondary workload.

Keep two questions separate.

1. **Which complete API is cheaper?** Use the actual consumer through each native implementation, including its callback overhead. `all` consumes an identical subset and lets the compiler remove dead loads. `ff` and `all` differ in dispatch and framing as well as projection.
2. **Does choosing fields at build time affect machine code?** Keep E/C/P, profile, framing, handler and observer fixed, vary only the field lists. Check `narrow` vs `wide` with identical common field order. Keep `reordered` as a distinct layout experiment. If assembly is identical, report that result. Investigate differences in machine code before interpreting small timing differences.

A strict full-session or malformed-stream comparison is a different experiment. Test missing terminators, zero followed by bytes, short prefix/body, unknown type, overlong and underlength known records, malformed skipped records, `O`, and both `Y` and `N` flags outside timing. Record status, delivered events, offset if exposed and continuation policy. Do not quietly repair another parser or count a rejected stream as a faster result.

## 3 · Inputs and correctness gates

Run `python3 prepare.py --out results/build` from this directory. Validate its case records against [the reference](evidence/preflight-linux.json). SHA-256 values identify exact input and expected output. The generated data is structurally valid for the selected operation. It does not simulate valid order lifetimes.

- **Fixtures.** The 8, 22 and 23 type probes exercise selection, shared coverage and the known `O` difference. They are too small for the main timing claim.
- **Two frequency profiles.** [corpus.py](corpus.py) apportions [published counts](mixes.json) by largest remainder, ASCII tie break, then uses a seeded Fisher–Yates permutation. Seeded values exercise wide fields. Rounding drops very rare tags, leaving 14 in each million-frame mix. Keep the small coverage probes.
- **Two orders per profile.** For the grouped version, stable-sort each consecutive 128-record block by type. Every record in that block is identical to one in the shuffled version. This changes adjacency and alignment, not the histogram. It is a stress test for order sensitivity. A difference alone cannot prove branch misprediction.
- **Later external validation.** Use a privately authorized historical file with preserved original order. Decompress and verify once outside timing. Record session, source, byte and type counts, digest and end-marker policy where permitted. Slice only on complete frame boundaries. Declare any removed final marker and hash the resulting span. If a required type is unsupported, mark that path ineligible for that whole-file case. Never filter different files per decoder or redistribute restricted data.

Before measuring, check all adapter outputs on each eligible input, both optimized and sanitizer builds. Confirm no per-event allocations for the selected call paths in a separate instrumented run. Review pinned source for changes. Cross-check an independently calculated observer value against every timed batch. Fail closed on mismatches, input mutation, silent frame drops or incomplete consumption. Keep negative tests and intentional exclusions in the results.

## 4 · Build and timed boundary

Use one executable per path and the same compiler, standard library, deployment target, exception policy and optimization flags. groovg uses C++23 library features. Use **C++23 for the entire peer comparison**. A standalone C++20 result belongs in its own table.

```text
-std=c++23 -O3 -DNDEBUG -fno-lto
```

Use native arm64 with no extra tuning flags, PGO, sanitizers, tracing or unity builds. Keep upstream headers unchanged. Compile itchcpp's eager parser as its normal separate translation unit. Do not disable the standard library's optimizer or require every library to materialize a full event. Measure LTO, CPU-specific tuning and PGO in separate runs applied symmetrically. Train PGO on different inputs.

**Outside the timer** · Fetching, loading, decompression, hashing, input alignment, page touches, trace comparison, parser and callback setup, file output and hardware-counter profiling. Match starting alignment at 64 bytes, touch every page, reuse one immutable input buffer at a time. The main corpus is about 32 MB. Make no assumption that it fits or misses a specific cache.

**Inside the timer** · A fixed number of complete buffer passes. Include native API entry, framing, size checks, field access, projection, receiver work, per-pass state reset, returned status/count handling and final observer consumption. No logging, file I/O, dynamic output container, order book, per-message clock or cross-language boundary.

### Preventing dead-code elimination

The trace writer is deliberately too expensive to time. All adapters use a common, inlinable numeric observer during measurement. The build manifest freezes source hashes and independently computed outputs before collection.

1. Map each selected event to a fixed sequence of unsigned words in the table's order. Zero-extend scalars. Pack fixed-width stock and MPID bytes as big-endian words using alignment-safe reads. Hash all characters, never pointer values, padding, trimmed text or unused struct bytes.
2. Start four unsigned 64-bit lanes at zero per pass. For word index `j` within an event use lane `j % 4` and update `lane = rotl(lane, 13) + word + 1` modulo 2⁶⁴. Reset `j` for each event. Fold the final lanes, output count and status into a per-pass observable result. The digest is an optimization guard. Exact untimed traces remain the correctness criterion.
3. Make input opaque at each pass boundary and consume each pass result with one shared out-of-line compiler escape. Inspect optimized assembly for hoisted repeats or missing field loads. Do not use a per-event memory barrier.
4. The current experiment includes observer cost. An observer-only or count-only diagnostic belongs in a separate experiment. Never subtract an estimated sink cost or compare a null handler to a field-consuming handler as peers.

Use `std::chrono::steady_clock` once at each batch boundary. After an untimed correctness and page-touch pass, calibrate whole-pass repetitions by doubling from one until a batch takes at least 100 ms. Freeze the count per process. Collect five warm-up and 15 measured batches. Require every measured batch to exceed 50 ms. Save every observation, including warm-ups and calibration.

### Collection profiles

| Mode | Six-process blocks | Calibration target | Warm-ups + samples | Sample floor | Idle periods |
|---|---:|---:|---:|---:|---|
| `smoke` | 6 | 2 ms | 1 + 3 | 1 ms | None |
| `pilot` | 3 × 6 | 15 ms | 2 + 5 | 7.5 ms | None |
| `study` | 3 × 6 | 100 ms | 5 + 15 | 50 ms | As below |

The timing rules immediately above refer to `study`. The other modes retain the full input size and paired run order with shorter sampling. They are exploratory even if noise is low. Pilot sessions are contiguous schedule groups. Only study sessions include cooling. All six processes run sequentially inside a block. Report all observed sub-floor batches and noise flags. A flagged session stays in the archive. Qualification requires a separate review of all gates.

For the initial **Linux VM pilot**, use `--mode pilot --suite matrix --projection both` with the worker tree pinned to one available virtual CPU. Run the two shuffled inputs first, then grouped, and repeat for the sparse consumer. Keep every attempt. A virtual CPU cannot guarantee exclusive physical core or cache access. Do not combine VM and M5 results.

The preparation step compares complete byte traces with optimized and ASan/UBSan executables. A separate probe checks replaceable C++ allocation calls during replay. It cannot see direct malloc calls or custom arenas. Each timed executable also verifies one-pass observer words against an independently computed reference before collection. Every measured pass must match its untimed result. All adapters are built from pinned revisions and use the same projection-specific observer.

## 5 · M5 Air collection

Use native AppleClang and check `uname -m`, `sysctl -n sysctl.proc_translated` where supported, `xcrun clang++ --version`, `xcrun --show-sdk-version` and `sw_vers`. Record chip model, memory size, deployment target, power mode, QoS, and OS build without personal identifiers. Keep AC connected, Low Power Mode off, the lid open, the laptop on a hard surface and foreground activity stable. Avoid an external display change, charging transition, indexing, builds or downloads during collection.

1. Finish all compilation and verification before collection. Allow at least five minutes idle at session start. Use three separately cooled sessions per input and projection. Do not run all of one implementation first.
2. Each session runs six blocks. Each block launches six fresh processes sequentially according to [schedule.csv](schedule.csv). Allow at least 60 seconds idle between blocks. Capture `pmset -g batt`, `pmset -g custom` and `pmset -g therm` before and after each block where supported. Keep logging outside timers. Mark unavailable thermal information explicitly.
3. [schedule.py](schedule.py) verifies that each path occupies each position exactly once per session, and every ordered pair occurs once as neighbors inside a block. This balances position and first-order carryover. It cannot force fixed frequency, core assignment or constant temperature.
4. Use the same foreground process settings across paths. macOS can move work between core types. Do not report pinned performance cores. Inspect order effects and plot time against block position. A power-state change, thermal warning, correctness failure, missing process or sub-floor sample invalidates a qualifying session. Preserve the failed attempt, diagnose and rerun the entire affected session. No selective trimming.
5. Inspect per-process dispersion. Flag MAD/median above 5% or a p95–p05 span above 20% of the median. If any flag occurs, keep the full dataset as exploratory and collect a fresh complete study after stabilizing the host. Retain all attempts and avoid retries until a desired ranking appears.

Run the primary workload first, then its replication. Secondary workloads get their own schedules and labels. Reuse the seed and schedule without changing eligibility. If a platform cannot compile a path, report it. A smaller comparison requires an updated balanced schedule and new experiment ID.

**Attribution runs** · Profile separately with [Apple Instruments CPU Counters and Processor Trace](https://developer.apple.com/videos/play/wwdc2025/308/) where supported. Look for instruction count, front-end pressure, branch behavior and load stalls. Check [Apple's tuning guidance](https://developer.apple.com/documentation/apple-silicon/tuning-your-code-s-performance-for-apple-silicon). Never derive cycles from nominal GHz. Later replicate on bare-metal Linux x86-64, pin a physical core, control the SMT sibling, log frequency policy, and collect `perf stat` for the timed region with multiplexing information. Keep architecture results separate.

## 6 · Statistics and publication

- Keep integer elapsed nanoseconds, passes, frames, bytes, emitted counts, all digest words, status, case hash and run identifiers. Compute `ns/frame = elapsed_ns / (passes × input_frames)`. Compute messages/s and input GB/s from the same totals. Include emit fraction. Per-output cost is secondary and meaningless when output count is zero.
- Use the median batch ns/frame per process. For each of 18 blocks pair `ff` with `book` within the same block. Take the median of the 18 log ratios `log(ff/book)` and exponentiate. Report `100 × (1 − ratio)` as the percent reduction in elapsed time. Publish absolute ns/frame alongside it.
- For a 95% interval resample six whole paired blocks with replacement within each session, keeping the three sessions distinct. Recompute the estimator 20,000 times using SplitMix64 seed 20261229 and zero-based index `next % 6`. After sorting ratios take entries 499 and 19499, zero-based. Also show all three session estimates. This is uncertainty conditional on the sampled sessions and hardware. Never treat 15 batches or individual messages as independent replicates.
- Claim a practical FeedForge advantage only if the primary interval lies below 0.95, every session favors FeedForge and the replication interval lies below 1.00. Apply the same rule with the ratio inverted for the peer. Otherwise publish the estimate as inconclusive for a material advantage. Intervals crossing 1 do not establish equivalence. Secondary comparisons are descriptive.
- Batch percentiles describe variation in throughput. **They do not measure individual message tail latency.** A latency experiment would require a separate arrival model, timestamps, overhead calibration and queueing policy.

Archive the exact study commit, clean source pins, adapter code, full build commands, executable and generated-header hashes, corpus recipe and hashes, raw rows, run order, correctness logs, thermal and power snapshots, exclusion reasons and analysis code. Regenerate any table from raw data. Report ties and regressions. Publish a host-qualified statement only after independent replay of the evidence.
