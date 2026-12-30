# Inside the decoder

[Protocol](PROTOCOL.md) · [Verify or rerun](#verify-or-rerun) · [Dispatch study](../itch-comparison/dispatch/README.md) · [FeedForge](../../README.md)

**Every two-load timestamp reader beat the original in the isolated loop. Inside full orders replay, the compiler changed the answer.** Clang favored the alternatives across all 18 comparisons. With GCC, eight of 18 went the other way.

![Full replay results cluster around parity under GCC. Under Clang the alternative readers use 66 to 90 percent of stock replay time.](figures/replication.svg)

Each dot is a paired time ratio. A ratio of 0.80 means 20% less time per input frame. The field-loop dots take the median ratio across nine offsets. The two replay rows include framing, validation, event decoding and the field consumer.

This study uses synthetic ITCH 5.0 messages in memory, GCC 14.2 and Clang 19.1.7 on one AMD EPYC 9V74 KVM guest. The experiments leave the public generator and runtime unchanged. They measure three different units of work.

| Engineering decision | Evidence | Recommendation |
|---|---|---|
| [How to read a 48-bit timestamp](#1-how-to-read-six-bytes) | A faster field loop can lose in full replay. | Keep the shipped reader as the baseline. Replicate the two-load profiles on another architecture. |
| [When to use a size table](#2-where-the-input-lives) | The table took less time in 829 of 864 matched blocks on a sparse, repeating stream. Its advantage narrowed at large footprints. | Keep physical layout and the selection rate in the benchmark. Avoid a global cutoff. |
| [What p99 measures](#3-what-the-timer-can-resolve) | Skipped-record p99 fell in 96 of 96 pairs. Emitted-record p99 tied in 95 and rose once. | Report the populations separately. The clock and instrumentation limit the inference. |

## How stable were the results?

The [collection commit](https://github.com/uburuntu/FeedForge/tree/20ab8d7e638afb33cf15c96cb83cf4f061b2351c/research/itch-performance) fixed the inputs, schedules and analysis before timing. After seeing substantial dispersion in A, we repeated the **entire suite** twice, on one CPU from each remaining guest-reported L1 data cache group. B and C are follow-ups. All three used identical binaries. The host may reschedule virtual CPUs. These runs share hardware, inputs and schedules.

| Raw evidence | Logical CPU | Timestamp processes flagged | Table lower in footprint blocks | Overall p99 lower / tied / higher |
|---|---:|---:|---:|---:|
| [A · initial](measurements.zip) | 3 | 616 / 704 | 275 / 288 | 15 / 17 / 0 |
| [B · follow-up](followups/cpu-1.zip) | 1 | 454 / 704 | 279 / 288 | 14 / 18 / 0 |
| [C · follow-up](followups/cpu-4.zip) | 4 | 461 / 704 | 275 / 288 | 10 / 22 / 0 |

A timestamp process is flagged if a measured batch is very short or the series is dispersed. [Exact criteria](timestamp/METHODS.md#pair-the-observations). All observations remain. Each comparison count is descriptive. Shared baselines and repeated workloads make a binomial significance test inappropriate. The three detailed figures below use A. The [offline explorer](#verify-or-rerun) exposes every collection, including the individual pairs.

## 1. How to read six bytes

A Nasdaq timestamp occupies six big-endian bytes. Starting a 64-bit load at the field would require two extra readable bytes. Instead, each alternative copies two words into aligned local integers, converts byte order, widens, shifts and combines them. Even the overlapping pair of 32-bit loads stays within bounds. The middle two bytes occupy the same bit positions on both sides of the OR.

![Relative time for 4 plus 2, 2 plus 4 and two overlapping 4-byte loads at nine byte offsets and in two replay orders](figures/timestamp.svg)

A field starting at offset 60 spans two 64-byte lines. A four-byte load at 60 and a two-byte load at 64 each stay inside one line. A split at offset 62 favors the opposite arrangement geometrically. The times show no consistent penalty that alone predicts the best implementation.

**The field loop overstated the effect.** Across the three collections all 162 compiler, reader and offset estimates favored the alternatives. In full replay the paired ratios ranged from **0.664 to 0.902 under Clang** and **0.910 to 1.188 under GCC**. The latter range includes regressions. At the same shuffled input in A, the 2+4 reader took 0.751× stock time under Clang and 1.188× under GCC.

| Full replay in A | Stock ns/frame | 4+2 ratio | 2+4 ratio | Overlapping 4+4 ratio |
|---|---:|---:|---:|---:|
| GCC · shuffled | 12.64 | 1.010 | 1.188 | 1.042 |
| GCC · grouped | 6.58 | 1.065 | 1.042 | 0.910 |
| Clang · shuffled | 14.52 | 0.767 | 0.751 | 0.836 |
| Clang · grouped | 10.43 | 0.764 | 0.798 | 0.726 |

Both compilers issue six byte loads in the isolated stock loop. In orders replay, GCC combines the first four bytes into one load. Clang retains the byte sequence. Its replay symbol shrank from 3,645 to 2,219 bytes with 4+2, while GCC's grew from 2,507 to 2,531 bytes. Code size, scheduling, register use and unrolling change together. The listings support a compiler-dependent explanation without isolating a single cause.

[Reader code](timestamp/readers.hpp) · [Exact-bound sanitizer tests](timestamp/bounds.cpp) · [Method and symbol sizes](timestamp/METHODS.md)

## 2. Where the input lives

The decoder receives an identical logical stream through two layouts. A 32-bit index either advances through slots in address order or follows a deterministic permutation. Each 64-byte slot contains the full record. Both layouts repeat the same 256-record tile, with seven emitted events. A new tile is used per block. The short period can make prediction easier than in a continuous feed.

![Median indexed traversal cost across twelve slot-array sizes, with the original switch, size table and a tag-only control under both compilers](figures/footprint.svg)

**At 128 MiB the table costs nearly the same under both compilers, while the stock path diverges.** In A's permuted layout the two table medians were 32.14 and 32.44 ns/record. The switch took 49.38 and 36.04. The resulting paired ratios differ substantially. The table itself is only part of the comparison.

| 128 MiB of slots + 8 MiB of indices | Touch A | Switch A | Table A | Ratio A | Ratio B | Ratio C |
|---|---:|---:|---:|---:|---:|---:|
| GCC · linear | 4.79 | 6.47 | 5.06 | 0.787 | 0.647 | 0.632 |
| GCC · permuted | 15.81 | 49.38 | 32.14 | 0.650 | 0.694 | 0.670 |
| Clang · linear | 5.15 | 10.33 | 5.16 | 0.500 | 0.471 | 0.498 |
| Clang · permuted | 15.65 | 36.04 | 32.44 | 0.944 | 0.898 | 0.956 |

The first three columns give median ns/record. The ratios use matched blocks. The touch control reads length and tag only. Its memory-level parallelism can differ from the full decoder, so its time cannot simply be subtracted.

The one loss among 144 configurations was Clang on permuted 64 MiB in A. The table took 1.045× stock time and won two of six blocks. At 128 MiB it won five. Dispersion also matters. At 8 MiB permuted, the table's relative median absolute deviation reached 62.5% for GCC and 46.2% for Clang in A. The guest denied hardware counter access. Cache, TLB, prefetch and scheduler effects remain intertwined.

[Slot layout](footprint/scan.hpp) · [Checked consumer](footprint/scan.cpp) · [Layout, controls and scheduling](footprint/METHODS.md)

## 3. What the timer can resolve

The probe brackets one checked `decode_one` call and its consumer with `RDTSCP` and `LFENCE`. A matched empty loop keeps the timestamp reads and sample stores. A third loop times the whole pass with no per-record timestamps. Each collection retains 33,554,432 decode intervals and just as many empty intervals as per-process histograms. This is a serial, preframed workload. It omits arrivals, framing, backlog and downstream work.

![The timer clusters most intervals at 52, 78 or 104 ticks. In A the table improved skipped-record p99 in every pair and tied on emitted-record p99 in every pair.](figures/tails.svg)

**A large distribution shift can leave p99 unchanged.** On Clang's shuffled input in A, the fraction of calls above 78 ticks fell from 22.80–27.36% across the eight switch processes to 1.42–1.89% with the table. Even the lowest table fraction exceeded 1%. Every process still put p99 at 104 ticks. The explorer shows the paired ticks and the fraction exceeding that threshold.

| Population across A, B and C | p99 lower / tied / higher | p99.9 lower / tied / higher |
|---|---:|---:|
| All messages | 39 / 57 / 0 | 45 / 35 / 16 |
| Skipped | 96 / 0 / 0 | 39 / 45 / 12 |
| Emitted | 0 / 95 / 1 | 44 / 19 / 33 |

Counts compare the table to the switch in raw ticks within matched processes. Each process has 524,288 decode intervals, including 13,736 emitted events. Roughly 14 observations determine the upper 0.1% of the emitted population. Repeated records, interruptions and timestamp granularity all matter here.

Three checks limit what we can conclude.

- **Clock granularity.** In A, all but nine of 67,108,864 intervals were multiples of 26 ticks, about 10 ns. The empty p99 was 78 ticks, about 30 ns. The guest's timestamp counter ticks do not measure core cycles.
- **Observer cost.** In A, whole passes with per-message timestamps and sample writes took 6.4× to 26.6× as long per record as unbracketed passes. Subtracting the empty p99 cannot reconstruct the uninstrumented p99.
- **Outliers.** In all three collections the longest empty interval exceeded the longest decode interval. A reached 10.08 ms empty and 8.92 ms decoding. GCC table processes accounted for 111 of A's 125 involuntary context switches. The largest within-process calibration spread reached 9.1% in B. Histograms preserve extremes and lose their chronological order, so precise attribution would need a separate trace.

[Timestamp boundaries](tails/probe.cpp) · [Histograms and calibration](tails/experiment.py) · [Measurement limits](tails/METHODS.md)

## Verify or rerun

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

From the repository root with Python 3.11+ on Linux, the standard library is sufficient for the archived study. No compiler, network access or external plotting library is needed to check the figures.

```sh
cd research/itch-performance
python3 report.py
python3 report.py --out results/review
```

Open `results/review/FeedForge-Performance.html` in a browser. It embeds all three runs, the SVGs, case selectors, paired estimates, percentile ticks and assembly listings. The same directory contains CSV tables and plots for A, with B and C in `cpu-1` and `cpu-4`. Use a fresh output directory. The verifier checks ZIP manifests and source identities, regenerates the schedules and references, validates the raw results and rebuilds the four published charts. Hashes provide consistency checks. They cannot authenticate who ran a measurement.

To collect a new suite use a clean checkout of the [collection revision](https://github.com/uburuntu/FeedForge/commit/20ab8d7e638afb33cf15c96cb83cf4f061b2351c) or this publication revision. The target is Linux x86-64 with an invariant, nonstop TSC and RDTSCP. Install Git, GNU binutils, Python 3.11+, GCC 14 and Clang 19 with libstdc++ and the ASan/UBSan runtimes. Building fetches a pinned toml++ revision. The timing processes inherit one logical CPU from the collector.

```sh
# From research/itch-performance
for study in timestamp footprint tails; do
  python3 -m unittest discover -s "$study" -q
done
python3 lab.py build --work results/build --gcc g++ --clang clang++-19
taskset -cp $$
# Replace 3 with a permitted, otherwise quiet logical CPU.
python3 lab.py collect --work results/build --out results/run --cpu 3
python3 lab.py verify results/run/measurements.zip
```

Use a fresh work directory and a fresh run directory. Each archive contains the plan, raw records, reference hashes, compiler and machine metadata, timestamp assembly and recomputed estimates. The three modules use their own fixed observers. Avoid dividing a measurement from one experiment by a measurement from another. The [six-decoder comparison](../itch-comparison/README.md) and [release benchmark](../../docs/benchmarking.md) have separate contracts.
