# What happens to p99 when the callback writes to memory?

[Protocol](PROTOCOL.md) · [All timings](RESULTS.md) · [Inputs](TAPES.md) · [C++ probe](probe.cpp) · [Primary histograms](measurements.zip) · [Prefetch histograms](lookahead.zip)

[Fused](../itch-dense/README.md) cut Clang's time per frame almost in half against [itch-book](https://github.com/groovg/itch-book) on a long, fully selected stream with a simple arithmetic callback. **That lead did not reliably carry over to 64-frame calls that update per-symbol state.** In the new test the earlier Run + SSSE3 decoder beat Fused in 11 of 12 dense p99 pairs. The strongest effect came from which addresses the callback touched.

Each call takes a contiguous span of synthetic ITCH 5.0 BinaryFILE records. The clock includes framing, checked replay, callbacks and completion checks. It excludes network delivery, waiting for a batch to fill and indexing the spans. All results are for one shared Linux x86-64 VM. The experimental paths stay outside the public C++20 decoder.

![Clang burst service time across three selection rates. On dense traffic, Fused p99 rose from 491 ns with 64 hot keys to 2,804 ns with wide keys.](figures/overview.svg)

## Did Fused keep its lead?

We set [two criteria](PROTOCOL.md) before collecting the main results. Both use Clang 19.1, 64 frames, wide keys and the activity callback. Each entry compares Fused p99 against the control in four matched process pairs on a pinned guest CPU. Lower is better.

| Selected | Control | Session A | B | C | Fused lower | Decision |
|---|---|---:|---:|---:|---:|---|
| 100% | itch-book | 0.892× | 1.016× | 0.931× | 8/12 | **Miss** · needed ≤0.95× throughout and ≥9 wins |
| 2.62% | Run + SSSE3 | 0.950× | 0.975× | 1.048× | 6/12 | **Pass** · needed ≤1.05× throughout |

There is little headroom in the sparse result. Fused beat itch-book in all 12 sparse pairs, but only split the pairs with Run + SSSE3. GCC 14.2 missed both thresholds with wide keys and passed both with hot keys. See [replications](RESULTS.md#primary-comparisons-and-replications).

**Why the chart and the ratios can disagree.** The absolute dense p99 estimates are 2.804 µs for Fused and 2.789 µs for itch-book. Those are independent medians of session medians. The comparison keeps each trial with its control, takes the median log time ratio in each session and reports the middle session ratio, 0.931×. The paired estimate favors Fused even though the absolute medians are nearly tied. Both summaries matter on this host.

## Change two bytes per selected record

The [activity monitor](ACTIVITY.md) counts E, C and P messages and shares separately, then records the last timestamp and match number in arrival order. Each stock locate indexes one aligned, 64-byte row. The same 4 MiB table backs every run. This models a feed monitor with persistent state. It cannot infer consolidated volume or rebuild an order book.

We changed only the two locate bytes on selected records. Hot keys touch **4 KiB**. Wide keys span the full 16-bit range and touch **3.46 MiB** on the dense tape. The [paired tapes](TAPES.md) preserve message order, lengths and all other fields. The arithmetic control consumes the same fields without indexing the table.

![Wide divided by hot time. The arithmetic control stays near parity. Updating state increases dense Fused p99 by 5.49× on Clang and 5.92× on GCC.](figures/locality.svg)

With Clang and Fused, dense p99 increased **5.49×** in paired measurements with the monitor and **1.00×** with arithmetic alone. This points to the update pattern. Key reuse, dependencies between writes and cache behavior can all change together.

Even the sparse selection rate hides two populations. In 352 of 2,048 calls per pass, no callback ran. Clang Fused p99 was **205 ns** for these calls and **551 ns** for calls with at least one update to wide state. [Breakdown by callback presence](RESULTS.md#callback-presence).

## Can the callback request rows early?

In a [separate experiment](lookahead.py) we kept Fused fixed, reused the exact direct-update binaries and changed only how the monitor applies updates. A [bounded FIFO](pending.hpp) holds up to 8 or 16 selected events. The hinted versions prefetch the destination row on arrival. Both compilers emitted `prefetcht0`. Updates stay in order and **the final drain is inside the timed call**. This works when the consumer reads completed state after replay returns. A callback that needs every prior write immediately cannot use this policy.

![Deferred updates versus direct updates. Prefetching 16 events ahead lowers dense wide-key p99 to 0.831× on Clang and 0.777× on GCC, but costs 1.872× and 2.046× on hot keys.](figures/queue.svg)

- **Isolate the hint.** At depth eight, adding prefetch beat the same queue without prefetch in 12/12 dense wide-key Clang pairs. The paired ratio was 0.557×. Queueing alone cost 1.752× direct p99.
- **Compare with direct updates.** At depth 16, dense wide-key p99 fell by 16.9% under Clang and 22.3% under GCC. Wins were uneven at 7/12 and 10/12. On mixed wide traffic both won 10/12. With dense hot keys both lost 12/12.
- **Check the center and throughput.** On Clang dense wide, the depth-16 policy moved p50 from 701 to 706 ns and whole-pass cost from 12.36 to 12.52 ns/frame. The p99 improvement came without a corresponding throughput gain.

Keep direct updates as the starting point. The hinted queue is worth testing for consumers that can defer writes and regularly touch many distinct rows. A useful next test would replay a time-varying distribution with bursts of activity concentrated in a few symbols. A choice based only on selection density would treat the two dense rows above identically.

## What happens after competing memory traffic?

In a separate scan, read one word per cache line of a 2 MiB buffer before every 32nd call, outside the clock. Rotating the position exposes every window once. Clang Fused on hot keys took 1,037 ns at p99 on the first call after the sweep, 831 ns on the second and 596 ns on the remaining calls. The sweep changes recent memory traffic. We have no hardware miss counts or guarantee of eviction.

![First, second and remaining calls after a memory sweep, for both compilers and key sets.](figures/pressure.svg)

## How much of a short buffer can use the fast path?

The [Fused prefix](../itch-dense/LOWERING.md) needs 257 readable bytes at the current frame. The checked fallback handles the end of each span. At 16 frames only 58.58% of dense records qualify. At 256 frames 97.41% qualify. Larger batches amortize this boundary but increase the amount of work per call. The caller would also have to budget any wait to fill that batch.

![Share of dense records eligible for the fast prefix and the measured times for 16, 64 and 256 frames.](figures/sizes.svg)

## How much trust should the tail get?

The main collection used **1,536 processes** in three balanced sessions on an AMD EPYC 9V74 guest. The follow-up used **384** with fresh randomization. Each 64-frame process measured 65,536 calls over 32 ordered passes after warmup. These are repeated synthetic inputs on one machine. The sessions are the replication units.

- The empty timer bracket measured about 20 ns at p50. Instrumenting every call added roughly 12% to whole-pass time. We retained the full observed distribution and measured plain passes separately.
- 507 primary processes recorded an involuntary context switch. Only 65 observations per process lie above the p99.9 rank at width 64. Clang Fused on dense wide activity reached 58.9 µs at p99.9 and 4.13 ms at worst. The histograms cannot attribute individual stalls.
- Even the **identical direct binary** moved from 2.804 µs p99 to 1.633 µs between collections on Clang dense wide. Compare treatments within a collection. Treat extreme tails as diagnostics and repeat on dedicated hardware before setting a latency budget.

The [probe](probe.cpp) checks status, counts and consumed bytes for every call. An [independent reader](oracle.py) predicts the final state from the wire bytes. Release and ASan/UBSan preflights check both compilers. [FIFO tests](test_pending.cpp) compare the digest to direct updates after each of 88 windows per configuration, including repeated keys, wraparound, empty calls and double drains.

## Verify and explore

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

From `research/itch-latency`, Python 3.11+ with the standard library can check the archives, reconstruct the tables and figures, and build the offline dashboard.

```sh
python3 -m unittest -q test_latency test_tapes test_oracle
python3 publish.py
python3 publish.py --out results/report
```

Open `results/report/FeedForge-Latency.html` locally. Choose a workload, compare two paths and inspect all twelve pairs. The same folder contains four CSVs, five SVGs and the full tables. [CI](../../.github/workflows/itch-evidence.yml) verifies recorded results and tests deferred writes without timing the runner.

For fresh measurements use a clean Git checkout on Linux x86-64 with SSSE3, RDTSCP, GCC and Clang with C++23 libraries and sanitizer runtimes, and three allowed guest CPUs. Substitute your CPU IDs and use new directories. The [builder](build_probe.py) fetches pinned dependencies and checks [generated header hashes](../itch-dense/headers.json). For this run we reused those sources and headers from `--cache ../itch-dense/results/build` and rebuilt the probes.

```sh
python3 latency.py build --work results/build --jobs 4
python3 latency.py collect --work results/build --out results/new --cpus 3 4 1
python3 lookahead.py --main results/new/measurements.zip collect \
    --work results/build --out results/new-fifo --cpus 3 4 1
python3 publish.py --archive results/new/measurements.zip \
    --fifo results/new-fifo/lookahead.zip --out results/new-report
```

For the primary study alone, omit the `lookahead.py` step and the `--fifo` argument. Porting these measurements to Apple Silicon needs a different clock, affinity handling and a comparable SIMD path.
