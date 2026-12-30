# SIMD and software prefetching in an ITCH decoder

[Ten-path comparison](PEERS.md) · [Protocol](PROTOCOL.md) · [Replication](REPLICATION.md) · [Download a workflow report](https://github.com/uburuntu/FeedForge/actions/workflows/itch-evidence.yml) · [Verify or rerun](#verify-or-rerun) · [FeedForge](../../README.md)

**The most useful optimization depended on what the decoder knew about the next record.** In mixed replay, a single shuffle can extract two fields once the decoder knows the current message type. In a batch of executions, two records can share a vector. With an index, a decoder knows future addresses early enough to issue useful prefetches.

![Two collections compare SSSE3, software prefetching and AVX2 to workload-specific controls with both compilers.](figures/replication.svg)

Read **0.80×** as 20% less time for the candidate. Each point is the exponential of the median log time ratio over matched blocks. Absolute times below use the median of trial medians. Dividing rounded absolute times gives a different estimator. Every time refers to one input unit in a throughput test. No exchange-to-application latency is measured.

## Four projects on the same bytes

[![Ten packed replay paths with GCC and Clang on shuffled December frequencies, for broad orders and sparse matches.](figures/peers.svg)](PEERS.md)

[Second run](figures/peers-repeat.svg) · [Every mix and order](PEERS.md) · [What differs between projects](#what-the-comparison-holds-constant)

For the lead input, both runs used the same shuffled synthetic December stream. The closest external baseline, groovg/itch-book, also selects typed handlers at compile time.

| Candidate relative to itch-book | GCC A / B | Clang A / B |
|---|---:|---:|
| Shipped FeedForge · orders | 0.920 / 0.899 | 1.093 / 1.032 |
| Size table + SSSE3 · orders | 0.895 / 0.903 | 0.827 / 0.831 |
| Shipped FeedForge · matches | 2.941 / 3.356 | 2.330 / 2.633 |
| Size table + SSSE3 · matches | 1.133 / 1.109 | 1.034 / 1.057 |

**The public decoder has a clear weakness on sparse traffic.** The shipped switch took longer than itch-book in every matched block on this sparse input under both compilers. Replacing fallback dispatch with a size table closed much of the gap. For Clang matches, itchcpp's lazy views led the public paths in A at 3.07 ns/frame. JumpCodeFrog led in B at 3.00 ns/frame. The eager API also constructs full variants and pays for a different callback boundary.

The [sparse replay follow-up](../itch-sparse/README.md) traces the skipped frames through the linked machine code and tests three ways to avoid the indirect jump. It compares the same switch, size table and itch-book parser in three new sessions.

## Within one framed record

The [generated experiment](packed/generate.py) preserves the original length checks. For orders, a 16-byte load at payload offset three covers the six-byte timestamp and the eight-byte order reference. A single `PSHUFB` reverses both fields and fills the top two timestamp bytes with zeros. Delete is the tightest case. The load ends on its last byte. For matches, the second field is the stock locate. [Masks and boundary tests](packed/METHODS.md)

![Paired ratios and win counts for a shuffle and a 512-byte lookahead in all 16 compiler, ordering, projection and type-mix combinations.](figures/effects.svg)

[Second run](figures/effects-repeat.svg) · [Previous isolated timestamp experiments](../itch-performance/README.md#1-how-to-read-six-bytes)

All four comparisons hold the size table fixed. The scalar 2+4 alternative reads the timestamp with two fixed-size copies and byte swaps. It is a stronger test of the shuffle than comparing against the original byte reader alone.

- **Orders under Clang.** SSSE3 took less time than 2+4 in 36/40 blocks in A and 39/40 in B. All eight paired estimates favored SSSE3, ranging from 0.721× to 0.884×. On shuffled December the reductions were 12.8% and 16.0%.
- **Orders under GCC.** SSSE3 won 20/40 and 24/40. On shuffled August its paired cost rose by 5.8% and 13.6%. The shuffled December comparison changed direction.
- **Sparse matches.** The shuffle is only reached on about one in 38 frames. Under Clang it won 16/40 blocks in each run against 2+4. On GCC the counts were 25/40 and 18/40. Saving work on selected fields leaves most of this loop untouched.
- **Prefetching packed bytes.** A guarded T0 hint at +512 bytes won 38/80 and 36/80 orders pairs with the original table reader. Adding it to SSSE3 won 40/80 and 35/80. At the cursor, future bytes are adjacent and future frame boundaries are still unknown. The extra guard and hint have no consistent payoff here.

GCC emitted eight static shuffle sites for orders and three for matches. Clang emitted eight and one. Both emitted the intended T0 instruction in the hinted builds. These are static sites in the linked binaries. How often they execute depends on the workload.

## Two executions per vector

![Throughput curves for generated, specialized scalar, SSSE3 and AVX2 decoding from one to 1,048,576 execution records.](figures/batch.svg)

[Second run](figures/batch-repeat.svg) · [AVX2 kernel](batch/probe.cpp) · [Checks and timing](batch/METHODS.md)

This probe takes **ready-made, contiguous E payloads**. Each path validates the tag and length and stores the same four 64-bit fields. The two 16-byte windows overlap at byte 15, keeping all accesses inside a 31-byte payload. AVX2 shuffles two records in independent 128-bit halves and permutes the results back into event order. It handles odd tails with the scalar decoder.

| AVX2 time relative to specialized scalar | GCC A / B | Clang A / B |
|---|---:|---:|
| 32 executions | 0.475 / 0.461 | 0.343 / 0.340 |
| 256 executions | 0.409 / 0.399 | 0.313 / 0.332 |
| 1,048,576 executions | 0.965 / 0.964 | 1.009 / 1.007 |

The middle sizes rewarded vectorization. At 32 and 256 records AVX2 beat direct scalar in all 64 matched trials. For two executions, SSSE3 had a lower absolute median than AVX2 on GCC in both runs. Assembling and rearranging a pair costs work. At one record the AVX2 function only exercises its tail.

At the largest size the timed loop consumes 31 MiB and materializes 32 MiB per pass. The gap to direct scalar largely disappears. Memory traffic is a plausible explanation that would need hardware counters to test. Forming batches from a live, variable-length stream would also cost time, buffering and possibly extra copies. The speedup applies to an offline consumer that already has these batches.

## When a future address is available

![Time ratios for prefetch distances from one to 64 slots, compared with no hint under both compilers.](figures/prefetch.svg)

[Second run](figures/prefetch-repeat.svg) · [Scan kernels](prefetch/variants.cpp) · [Layouts and measurement](prefetch/METHODS.md)

An index lets us prefetch the actual slot the decoder will need in 16 iterations. We use the [previous layout experiment](../itch-performance/footprint/METHODS.md) with 64-byte slots and a separate 32-bit index per message. Permuting the slots changes physical access order while keeping the logical tag sequence and observer fixed. The repeated 256-record tiles can train branch prediction.

**At 128 MiB of permuted slots plus an 8 MiB index**, a T0 read hint 16 records ahead beat both controls in every matched block, with both decoders and compilers. Each cell below gives a paired time ratio in A / B.

| T0 +16 relative to control | GCC | Clang |
|---|---:|---:|
| Table · permuted · no hint | 0.472 / 0.472 | 0.561 / 0.531 |
| Table · permuted · address only | 0.467 / 0.441 | 0.444 / 0.486 |
| Switch · permuted · no hint | 0.288 / 0.370 | 0.440 / 0.508 |
| Switch · permuted · address only | 0.385 / 0.393 | 0.482 / 0.494 |
| Table · linear · no hint | 0.930 / 1.031 | 1.084 / 1.003 |

One slot of lead was too short to capture most of the measured benefit. On the permuted table scan T0 +1 used 0.817–0.988× the control time. With 32 slots it used 0.404–0.521×. NTA +16, a hint for low temporal locality, used 0.431–0.528×. The minimum moved between 32 and 64 across runs for this scan. The data support testing a range of distances on the target machine.

**Why include the address-only control?** On GCC with a 1 MiB linear switch scan, merely reading the future index and computing its address used 0.391× and 0.343× the baseline time. No prefetch instruction was present. The linked assembly shows a different loop counter, a new bounds check and changes in branch layout around the fallback jump table. Even an unused address can change the rest of the loop. The 128 MiB permuted result survives this stronger comparison. Hardware event counters were unavailable, so cache hit rates, memory-level parallelism and predictor effects remain hypotheses.

## How much confidence to put in the results

We used GCC 14.2 and Clang 19.1.7 in one Linux x86-64 KVM guest reporting an AMD EPYC 9V74, a 32 KiB L1 data cache, 1 MiB L2 and 32 MiB L3. The [initial protocol](https://github.com/uburuntu/FeedForge/tree/e0b0d8e2ed7ce84a0c84e19e20bf352a95110a63/research/itch-acceleration) preceded timing. After seeing variability, we committed a [full repeat](https://github.com/uburuntu/FeedForge/blob/57f45bd131a753dcdacb4bb991fe70d74ac0ab34/research/itch-acceleration/REPLICATION.md) on a second guest CPU. Both used identical binaries, inputs and schedules.

| Collection | Packed processes flagged | Median relative MAD across 160 replay estimates | Batch path observations flagged |
|---|---:|---:|---:|
| [A · CPU 3](measurements.zip) | 865 / 1,600 | 7.27% | 374 / 512 |
| [B · CPU 4](followups/cpu-4.zip) | 571 / 1,600 | 5.99% | 149 / 512 |

Every flagged observation stays in the data. Packed flags check short batches, within-process dispersion and spread. The batch probe checks duration and spread. The indexed probe keeps eight blocks and uses one full measured scan per block at 128 MiB, exposing those estimates to interruptions. Across each collection 1,856 processes yielded 4,160 path observations and 480 estimates. Repeating the same schedule on one VM can repeat biases. Treat small differences and exact rankings as provisional.

**Engineering decision.** Keep the shipped decoder portable. The next candidate for a dedicated-machine test is the checked Clang orders shuffle. Test the batch kernel when a consumer already stores homogeneous records, and tune read hints only where an index exposes future addresses. A future ARM measurement needs its own vector implementation and a new common target policy.

## What the comparison holds constant

Each packed trial starts from a preloaded, marker-free BinaryFILE fragment. The ten paths see identical two-byte length prefixes and payloads. Every path must produce the same selected fields in the same order.

| Consumer | Selected tags | December events | August events |
|---|---|---:|---:|
| Orders | A F E C X D U P | 1,031,860 | 1,035,130 |
| Matches | E C P | 27,474 | 27,616 |

Every fragment has 1,048,576 frames. [Published type counts](../itch-comparison/mixes.json) supply only the frequencies. The synthetic input generator varies order references, timestamps, flags, prices, quantities and text. Grouping reorders the same records by tag within blocks of 128. Neither mix models market causality. Both have appeared in earlier experiments.

**Correctness before timing.** An independent wire reader pins seven corpora and two projections. Every optimized and sanitized trace must reproduce the ordered output bytes by SHA-256. Timed executables check counts and four rolling words. A separate probe checks C++ allocation calls during replay. The four modified headers per projection also match the original streaming model under both compilers, including truncation, failure, chunking and callback stops. ASan and UBSan runs cover exact-size allocations and the 511/512/513-byte hint boundary.

**What differs between projects.** All packed paths use `-std=c++23 -O3 -DNDEBUG -fno-lto -mssse3`. Compiler instruction selection is free. Framing, callback dispatch, validation and how much can be inlined differ by API. These are measurements of usable paths on common valid data.

| Project and revision | Adapter and limits |
|---|---|
| FeedForge | [Shipped switch](../itch-comparison/feedforge.cpp) plus five research paths. Each uses the same projection, observer and exact-length checks. |
| [groovg/itch-book](https://github.com/groovg/itch-book/tree/b502b002abf650760b79c010b3ae3a8f82896ae8) | [Primary comparator](../itch-comparison/book.cpp). Selective typed callbacks and exact lengths. Book updates are disabled. |
| [JumpCodeFrog/itch50-decoder](https://github.com/JumpCodeFrog/itch50-decoder/tree/29fd32243fa63835f4ccdb9446450c4098a397ca) | [Bulk decode](../itch-comparison/jump.cpp). Its 22-tag coverage excludes `O`. The dedicated 23-tag probe must report that rejection. The timed mixes contain no `O`. |
| [bbalouki/itchcpp](https://github.com/bbalouki/itchcpp/tree/8684019b7dd33cabaf0e1ba02b52bd8bc8e18f0e) | [Lazy typed views](../itch-comparison/overlay.cpp) and [eager parsing](../itch-comparison/eager.cpp). The eager API builds full variants and uses out-of-line callbacks. Both accept some longer payloads. |

See [the adapter review](../itch-comparison/README.md#which-comparisons-answer-which-questions) for field conversions and error semantics. The earlier six-path study also included an all-fields FeedForge control. This ten-path study reuses the four external APIs and remeasures every path with SSSE3 enabled.

## Verify or rerun

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

From this directory, use Python 3.11+ with the standard library. Verification rebuilds the estimates from raw observations. It checks schedules, observer values, hashes, assembly evidence, source identities and the match between the two builds. Archive members are data. Verification uses the analysis code in your checkout.

```sh
python3 suite.py verify
python3 suite.py verify followups/cpu-4.zip
python3 publish.py
python3 publish.py --out results/report
```

Open `results/report/FeedForge-Acceleration.html` offline. Select a run, compiler, workload and control. The block view shows the underlying times and instruction evidence. The `A` and `B` folders contain `estimates.csv` and `blocks.csv`. CSV controls are itch-book, specialized scalar and no hint respectively. MAD is a fraction. The [GitHub workflow](../../.github/workflows/itch-evidence.yml) checks the published charts and exports the report without timing a hosted runner.

For a fresh run, use a clean Linux x86-64 checkout with SSSE3, AVX2, GNU objdump, Git, GCC and Clang with C++23 and sanitizer runtimes. The build fetches [pinned source revisions](../itch-comparison/sources.json) and [toml++](../itch-comparison/codegen.py), builds 160 packed replay executables plus the other probes and runs the correctness checks. Allow several minutes and choose fresh output directories. The example picks the last available logical CPU. Use an isolated core where possible.

```sh
python3 suite.py build --work results/build --gcc g++ --clang clang++-19
cpu=$(python3 -c 'import os; print(max(os.sched_getaffinity(0)))')
python3 suite.py collect --work results/build --out results/new --cpu "$cpu"
python3 publish.py --archive results/new/measurements.zip --out results/new-report
```

To refresh the public comparison, repeat the entire collection with one build, document the selected CPUs and protocol, preserve the original runs and review any changed direction before updating the headline. A new peer revision needs a fresh parity check and a full comparison. The original [benchmark contract](../../docs/benchmarking.md) remains separate.
