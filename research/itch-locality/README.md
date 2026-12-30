# Can an ITCH callback tell when to prefetch?

[Primary results](RESULTS.md) · [Recurring keys](RETENTION.md) · [Protocol](PROTOCOL.md) · [Traffic generator](STREAMS.md) · [Main archive](measurements.zip) · [Follow-up archive](retention.zip)

**Adaptive prefetch kept the wide-key win. Hot-key results depended on how quickly the symbols changed.** On a shared AMD EPYC VM, Guard cut the p99 time for a 64-frame call by **47% under Clang** and **48% under GCC** on fixed wide keys. It beat direct updates in all 24 matched pairs on each compiler. When locality flipped every four calls, Clang's overall p99 still fell by 38%, but **hot-phase p99 rose by 17.5%**.

A [second design](#can-we-remember-hot-symbols-across-wide-phases) kept hot p99 within our 5% limit for slow switches under both compilers. It still missed that limit on rapid switches.

The decoder validates synthetic ITCH 5.0 frames and reports matches to a [per-symbol activity monitor](../itch-latency/ACTIVITY.md). Each update writes a 64-byte row selected by a 16-bit stock locate. Changing only those two bytes per record can turn a 4 KiB working set into 3.46 MiB of scattered state. We time a complete in-memory call, including every decision and pending update.

![Ratios to direct updates across eight inputs for two fixed prefetch policies and the adaptive Guard policy.](figures/overview.svg)

## What we changed

The [previous study](../itch-latency/README.md) found that always prefetching 16 updates ahead nearly doubled p99 on hot keys. We kept that queue, added a sequential staging buffer and tested routing once per call. Six paths use the same [Fused decoder](../itch-dense/README.md) and share three compiled replay kernels.

| Path | Decision | Where each write happens |
|---|---|---|
| Direct | Always immediate | In the event callback |
| Hint 16 | Always prefetch | In the previous 16-entry FIFO, drained by return |
| Stage | Always prefetch | Append up to 64 updates, apply them sequentially at the end |
| Sample | Three prefix misses | Direct or Hint 16 |
| Batch | Same as Sample | Direct or Stage |
| Guard | Different thresholds to start and stop staging | Direct or Stage |

The [prefix reader](prefix.hpp) samples at most 16 consecutive records at the start of the current call. A 512-byte table uses the low nine bits of each key as the index. The upper seven bits plus one form an exact tag, with zero reserved for empty. A collision can evict history but cannot manufacture a hit. An unselected or incomplete prefix sends the call straight to Direct. The checked decoder always starts from byte zero.

**Guard starts direct.** One repeat among the first 16 eligible records keeps it there. After 16 consecutive misses it switches to Stage for the current call. While staging, it needs two hits in three probes to return to Direct. No future span, generator label, callback count or clock value enters the decision.

[Both buffered paths](updates.hpp) request the destination row on receipt and apply updates in arrival order. This preserves the state visible on return. A consumer that makes decisions using earlier writes inside the same replay needs immediate updates.

## Why a single p99 misleads

The [slow and fast streams](STREAMS.md) both spend half their time on scattered sets of 64 hot keys and half on uniform wide keys. Only the phase length changes, from 128 calls to four. The full-stream p99 tends to be determined by expensive wide calls. Compute the same quantile separately for all hot calls, including the first call of each phase.

![Hot phases compare Guard with direct writes. Wide phases compare it with Hint 16. Both include the first call after a switch.](figures/phases.svg)

| Clang · paired p99 | All calls vs Direct | Hot vs Direct | Wide vs Hint 16 |
|---|---:|---:|---:|
| 128 calls per phase | 0.458× | 1.079× | 0.808× |
| 4 calls per phase | 0.623× | 1.175× | 0.952× |

The first hot call of a fast phase took **1.543× Direct at p90**. Even after removing those entry calls, the remaining hot p99 was **1.127× Direct**. With slow switches, the corresponding ratios were 1.035× and 1.026×. We use p90 for phase entries because there are only 256 entries per direction per slow-stream process.

![Fraction of calls that defer writes by position within hot and wide phases. The two-threshold method can continue staging after hot keys return.](figures/learning.svg)

The [independent routing simulation](routing.py) matched every timed decision. Guard sent 100% of fixed wide and 0% of fixed or rotating hot calls to Stage. But after a wide phase, other keys can have replaced hot tags. Guard staged **1.17%** of slow hot calls and **8.11%** of fast hot calls. A short phase gives the predictor less time to recover.

## Did the policy pass?

No. We set a 5% tolerance **in each session**, before the [main collection](PROTOCOL.md). Under Clang, Guard beat Direct by at least 5% throughout the fixed wide test, and beat Hint 16 in 19/24 pairs. Its worst fixed-hot session took 1.052× Direct. With 64 new scattered hot keys every 128 calls, the worst session took 1.138×. GCC passed both fixed tests and missed on rotating sets and both switching streams.

![Each session ratio against the predeclared control. Guard clears the wide threshold but misses on several hot inputs.](figures/guardrails.svg)

Correct routing can still have a cost. Even when Guard never buffers, sampling, code layout and runtime noise can change measured time. The experiment cannot separate these effects precisely. The simpler Batch policy reached 0.990× Direct on stationary hot keys under Clang, but 1.120× on rotating sets. Picking a different winner for each tape would give the caller information unavailable at runtime.

## Can we remember hot symbols across wide phases?

We ran a [separate follow-up](FOLLOWUP.md) with fresh controls. **Five** requires two hits in up to five probes to return from Stage. It also tightens the rule for staying direct after a first miss. **Retain** uses the same thresholds and adds a second 512-byte tag table. Only a repeat in the first table can promote a key. A stream of one-off keys can now displace recent entries without erasing every sign of prior reuse.

![On four-call phases, the fraction of hot calls staged falls from 8.11% to 1.17% to zero. Hot p99 moves closer to Direct.](figures/retention.svg)

Retain routed **zero hot calls** to Stage on both alternating streams and still staged 99.61% of fast wide calls. On fast hot calls, Retain beat Five by 10.0% under Clang (15/18 pairs) and 12.9% under GCC (14/18). That benefit mostly disappeared in the whole stream. Retain took 0.993× Five at p99 under Clang and 1.034× under GCC.

| Retain · paired p99 | All calls vs Direct | Hot vs Direct | Wide vs Hint 16 | All sessions within limits |
|---|---:|---:|---:|---|
| Clang · slow | 0.512× | 0.947× | 0.842× | Yes |
| GCC · slow | 0.513× | 1.002× | 0.829× | Yes |
| Clang · fast | 0.542× | 1.010× | 0.806× | No |
| GCC · fast | 0.550× | 0.981× | 0.830× | No |

**Slow switches passed on both compilers.** The fast hot ratios looked close to parity in the median across sessions, but the worst sessions reached **1.058×** on Clang and **1.104×** on GCC. All 18 fast whole-stream pairs favored Retain over Direct under each compiler. [All follow-up comparisons](RETENTION.md) include the misses on rotating sets and skew.

Retain also reduced fast whole-pass time per frame by 43.5% under Clang and 36.6% under GCC versus Direct. For an application with infrequent switches and deferred state visibility, it is a promising candidate. For known wide traffic, start with the simpler Stage control. For known hot traffic or callbacks that need immediate visibility, use Direct. I would keep adaptive prefetch experimental until it survives new key distributions, unaligned changes and a dedicated host.

## What the other baselines tell us

- **Most of the fixed wide win comes from the update strategy.** Under Clang, always staging took 0.520× Direct at p99. Guard took 0.527×. Head to head, Guard took 0.984× Stage. The point of adapting is to avoid paying for Stage on small working sets.
- **Decoder choice still matters.** With direct writes on fixed hot keys, Run + SSSE3 measured 451 ns at p99, Fused 491 ns and itch-book 506 ns. On fixed wide, Guard took 0.643× Run + SSSE3 and 0.532× itch-book in paired trials. These last comparisons include a different callback policy. Both comparison paths use immediate writes.
- **Skew is harder than clean phases.** Mixing some scattered keys into the hot phase and 20% hot draws into the wide phase left Guard staging only 48.54% of wide-phase calls. Its full-stream Clang p99 was 1.601× fixed Stage.
- **Selection and locality interact.** At 50% and 2.62% selection Guard never saw the 16 consecutive eligible prefix misses needed to start staging. It still paid for inspection. In the 50% case it lost a meaningful opportunity, with fixed Stage at 0.655× Direct on Clang.

![Guard versus Direct for whole passes, p50 and p99. Whole passes include checks and classification without per-call clocks.](figures/cost.svg)

## How to read these numbers

The main study used 3,072 fresh processes across eight streams, two compilers, eight paths and three guest CPUs. The follow-up used a separate 1,296. Within each process we replayed 131,072 frames once for warmup and 32 times for measurement. Timing includes framing, validation, classification, callbacks, ordered drains and status checks. Span indexing, network delay, queueing and waiting for a burst to fill are excluded.

We take nearest-rank quantiles within each process. The tables show medians of session medians. Ratios pair processes within randomized blocks before summarizing in log space. For example, fixed-wide Clang p99 was 2,509 ns for Direct and 1,297 ns for Guard. The paired ratio of 0.527× differs from simply dividing these two displayed values.

On this VM, empty brackets measured about 20 ns at p50. Instrumenting each call added about 10% to whole-pass time. 956 primary processes saw an involuntary context switch. We kept all valid observations. No performance counter establishes why an individual call stalled. This is a repeated synthetic trace with synchronized, call-aligned changes, one warmed predictor and one guest machine. A different compiler, distribution or host can change the ranking.

## Reproduce the study

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

Use Python 3.11+ from `research/itch-locality`. The standard library suffices for offline verification. The first two commands also regenerate inputs, observer digests and expected decisions from the wire.

```sh
python3 experiment.py verify
python3 recheck.py verify
python3 -m unittest -q test_streams test_routing test_retained test_experiment
python3 publish.py
python3 publish.py --out results/report
```

Open `results/report/FeedForge-Locality.html` locally. Select the fast stream and change **All calls** to **All hot**. Inspect the matched pairs, then try the same comparison in the follow-up. The output includes six SVGs, timing tables and CSVs for process values, paired ratios and routing by phase position. [CI](../../.github/workflows/itch-evidence.yml) verifies the evidence and tests C++ state transitions without timing a CI runner.

For fresh trials use a clean Git checkout on Linux x86-64 with SSSE3, RDTSCP, GCC and Clang with C++23 libraries and ASan/UBSan. Choose three distinct permitted CPUs. The [builder](native.py) checks pinned dependencies and generated headers. For this run we supplied `--cache ../itch-latency/results/build` to reuse sources and headers and rebuilt the probes. Without a cache it fetches pinned dependencies.

```sh
python3 experiment.py build --work results/build --jobs 4
python3 experiment.py collect --work results/build --out results/new --cpus 3 4 1
python3 recheck.py --main results/new/measurements.zip collect \
    --work results/build --out results/repeat --cpus 3 4 1
python3 publish.py --archive results/new/measurements.zip \
    --follow results/repeat/retention.zip --out results/new-report
```

For just the primary study omit the `recheck.py` command and `--follow`. All experimental paths live under `research/`. The public decoder remains unchanged.
