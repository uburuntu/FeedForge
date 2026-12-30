# Adaptive dispatch for ITCH replay

[Follow-up on dense matches](../itch-dense/README.md) · [All timings](RESULTS.md) · [Study plan](PROTOCOL.md) · [Measured sources](https://github.com/uburuntu/FeedForge/tree/80e4d27ad520743c8557e61001a133de8e211689/research/itch-adaptive) · [Raw trials](measurements.zip) · [Instruction profiles](PROFILES.md) · [Interactive report](#verify-or-reproduce)

**One checked decoder kept the sparse advantage. Dense results depended on the compiler.** Our previous [sparse cursor](../itch-sparse/README.md) checked for a skip before every decode. On orders, almost every frame needed a callback, and this check cost 10–26% over the shipped switch. This experiment asks what happens if the decoder waits for the **first known skip** before scanning for more.

The primary candidate combines that run policy with the earlier [SSSE3 field reader](../itch-acceleration/README.md). On shuffled matches, it used **13.1–27.1% less time than itch-book** and beat the shipped switch in all 96 paired trials. On broad orders, median costs ranged from **35.9% lower to 2.5% higher** than the shipped switch. Three GCC comparisons missed the stricter session limit.

![Eight replay paths on shuffled December frequencies. The two match columns use itch-book as the baseline. The two order columns use the shipped switch.](figures/overview.svg)

The charts compare time per input frame. **Lower is better.** A ratio of 0.80× means 20% less time. The historical inputs have 1,048,576 synthetic messages each. Only their type frequencies come from the named dates. The timer includes framing, checks, selected callbacks and the common field consumer. This measures single-threaded throughput from memory. It cannot establish per-message latency.

## Did it pass?

Before collecting balanced timings we chose one candidate and two practical limits. To preserve performance, it could use up to 5% more time in **each** of three sessions. To claim a lead over itch-book, it had to take at least 5% less time in each session and win at least 18 of 24 pairs. These are screening rules on a shared VM. They have no statistical confidence level.

| Run + SSSE3 compared with | Inputs | Passed | Faster pairs | Median time ratios |
|---|---|---:|---:|---:|
| Sparse cursor | Shuffled matches | 4 / 4 | 63 / 96 | 0.900–1.031× |
| [groovg/itch-book](https://github.com/groovg/itch-book/tree/b502b002abf650760b79c010b3ae3a8f82896ae8) | Shuffled matches | 4 / 4 | 90 / 96 | 0.729–0.869× |
| Shipped switch | Broad orders | 5 / 8 | 146 / 192 | 0.641–1.025× |
| Shipped switch | 100% selected matches | 1 / 2 | 32 / 48 | 0.754–1.034× |

![All three session ratios per primary comparison. Sparse preservation and leadership pass under both compilers. Only one of four GCC orders comparisons passes across sessions.](figures/sessions.svg)

- **Clang orders** took 16.3–35.9% less time than the shipped switch and passed in all four comparisons.
- **GCC orders** missed on shuffled December, grouped December and shuffled August. The worst session ratios were 1.051×, 1.085× and 1.055×. Grouped December still had a favorable median. Shuffled August lost in 16 of 24 pairs. Its median remained above parity across all 512 ways of omitting one pair per session.
- **All selected matches** never entered the run scanner. GCC still narrowly missed the limit in session B with 1.05021×. Clang beat the switch, yet took 41.4% longer than itch-book and lost all 24 pairs against it. In the [Callgrind follow-up](PROFILES.md#100-selected), the Clang candidate executed 108 instructions per frame versus 74.83 for itch-book. Their simulated conditional miss counts were close. Skip policy has no opportunity to fix that gap.
- **Broad orders against itch-book** favored Run + SSSE3 in 181 of 192 pairs, with 10.4–46.6% less time. The two projections have different tag distributions, typed events and consumer work. Avoid extrapolating a ranking between them.

## When traffic changes

The [four permutations](REGIMES.md) use exactly the same 131,072 frames and 65,536 events. The sparse source selects about 2.62% and the dense source about 97.38%. Neither decoder receives a boundary hint.

![When phases last only 64 frames, the window stays dense for the full pass. The run policy accelerates 93.45% of skips.](figures/phases.svg)

**Run beat Window in 166 of 192 paired trials** with the same scalar field reader. It took 8.8–20.3% less time across the eight comparisons. With one change of traffic the window disagreed with the intended phase for about 0.29% of frames. With 2,047 changes, the window stayed dense. The run policy still accelerated 61,243 of 65,536 skips.

A smaller window can react sooner but can also follow the wrong phase. In the 64-frame case, the [interactive model](#verify-or-reproduce) gives 19,986 mismatched frames at 256 bytes, 81,644 at 2 KiB and 65,536 at 8 KiB. The smallest setting also makes 17,189 block decisions versus 575 at 8 KiB. Only the 8 KiB configuration was timed. A mode mismatch changes the amount of work, never the decoded output.

## Which change earned the gain?

![Pairwise comparisons that change only the run policy or the field reader. The advantage reverses for random 50% selection.](figures/effects.svg)

1. **Sparse matches reward skipping.** With the same scalar reader, Run took 21.0–27.6% less time than the size table on the four shuffled comparisons. With SSSE3 in both paths it saved 21.6–27.4%. Adding SSSE3 to Run alone had mixed effects.
2. **Clang orders reward faster field extraction.** Adding SSSE3 to Run cut time by 14.7–32.2%. Adding Run to the existing SSSE3 reader cost 1.4–8.0% on Clang orders. Across both compilers Run + SSSE3 beat that static SIMD baseline in only 79 of 192 order pairs. The dense improvement against the shipped switch cannot all be credited to adaptation.
3. **Short random runs are expensive.** At a shuffled 50% selection rate the run path made 32,841 scan attempts to skip 32,691 additional messages. With 64-frame phases it needed only 4,293 scans to skip 61,243. Against static SSSE3 it lost 12.6–15.7% on the shuffled sweep and saved 7.1–9.0% on the alternating input. These two populations have equal byte and frame counts but different records. Only the four phase permutations hold the exact records constant.
4. **The instruction paths differ.** On the shuffled 50% sweep, GCC went from 45.92 instructions per frame with static SSSE3 to 47.45 with the run policy. Modeled conditional misses rose from 588 to 762 per thousand frames. On the 64-frame phases the run policy brought the count down to 36.55 instructions per frame. These are [simulated profiles](PROFILES.md) from separate executions. Hardware cycles were unavailable on this guest.

**Both policies stay experimental. The run policy is the more promising general candidate for bursty input. A consumer with consistently dense traffic can still benefit from the static SSSE3 path. The current evidence does not support a default switch, a general speed guarantee or a single selection threshold.

## What the comparison holds constant

The [collection](PROTOCOL.md) used GCC 14.2 and Clang 19.1 on one Linux x86-64 guest reporting an AMD EPYC 9V74. The three sessions used guest CPUs 3, 4 and 1 in sequence. Each session used eight position-balanced blocks for each compiler and input. Each pair compares fresh processes in the same block. The session ratio is the exponential of the median log ratio. The headline takes the median of those three ratios. Absolute times use a separate median for each path.

**3,750 of 6,912** processes triggered at least one timing warning for short or variable batches. All 34,560 measured batches were retained. The [tables](RESULTS.md) show the session ratios and an exploratory sensitivity range. That range drops one pair per session in every possible combination. The primary decisions use the complete data. The sessions share hardware. Replication on another physical CPU is still needed.

## How the policies work

Only one-shot BinaryFILE replay adapts. Both strategies use the [size-table decoder](../itch-comparison/probe/lookup.patch) for ordinary frames. The [experimental compiler](compilers.py) applies a [small patch](adaptive.patch) to a temporary copy of the emitter. The scanner uses a second, 256-byte table of exact payload lengths for short, known, unselected messages. A zero entry reserves the tag for normal decoding. The generated header contains no per-ticker hint, traffic statistics or dates.

### Run

A known skip is a hint about the **next** message. On ordinary selected frames there is no new policy test. The run ends at the first prefix the scanner cannot validate. This requires neither a sample pass nor persistent state. It does give up the first skip in every streak.

```cpp
// Inside the ordinary decoder's known-skip branch, after consuming one frame.
++summary.known_messages_skipped;
if (input.size() - position >= 257U &&
    input.size() <= static_cast<std::size_t>(PTRDIFF_MAX)) {
  const auto* p = input.data() + position;
  const auto* last = input.data() + (input.size() - 257U);
  std::size_t skipped{};
  while (p <= last) {
    const auto low = std::to_integer<unsigned char>(p[1]);
    const auto high = std::to_integer<unsigned char>(p[0]);
    if (low == 0U || high != 0U) [[unlikely]]
      break;
    if (skip_lengths[std::to_integer<unsigned char>(p[2])] != low) [[unlikely]]
      break;
    p += 2U + static_cast<std::size_t>(low);
    ++skipped;
  }
  summary.frames_seen += skipped;
  summary.known_messages_skipped += skipped;
  position = static_cast<std::size_t>(p - input.data());
}
continue;
```

On shuffled December matches the loop handled 994,311 of 1,021,102 skips. On shuffled December orders it started 16,425 scans for 290 additional skips. Grouping the same orders by type within 128-frame blocks yielded 9,528 skips from 7,188 scans. The length of a skip streak matters as much as the average selection rate.

### Window

The [window emitter](adaptive.inc) generates two specializations of one replay body. Start dense. Finish every frame whose prefix starts inside the next 8,192 bytes. Use the observed changes in the summary counters to choose which specialization to call next.

```cpp
sparse = summary.events_emitted - emitted <= (summary.frames_seen - first) / 8U;
```

A sparse window runs the checked scanner before each ordinary decode. A dense window leaves it out. The next window begins at the next frame boundary. The limit controls **which frame starts belong to the block**. All size checks still use the full input span. Even if a 65,535-byte payload crosses several nominal windows, there is no artificial truncation.

This specialization costs code space. On GCC orders the two identifiable block functions together occupy 4,650 bytes, compared with 2,467 for Run and 2,387 for Run + SSSE3. The [symbol inventory](RESULTS.md#code-size) counts aliases once and omits any inlined wrapper. It cannot establish an instruction-cache penalty.

### Validation and compatibility

The two-byte big-endian prefix and any short payload fit when 257 bytes remain. The loop checks this bound at **every** iteration. It rejects a nonzero high byte and a zero low byte before loading the tag. Exact tag and size equality proves that an eligible skip needs no callback. A and C have equal lengths but only C is selected for matches. Unknown tags, size errors, terminal markers, larger frames and short tails reach the normal decoder at the original offset. A callback can stop or change later bytes before decoding resumes.

- **All eight paths** passed optimized and ASan/UBSan ordered traces against independent projection references for valid inputs, the common four-word observer, counts and C++ allocation probes. Unlike FeedForge, itch-book can count an invalid message and continue. The cross-project timing comparison uses valid, marker-free input.
- **All three adaptive paths** passed [772,392 prefix and tag checks](../itch-sparse/GUARDS.md), [914 transition checks](TRANSITION.md) and the original streaming transcript per compiler and projection. The new checks include poisoned unread bytes, exact boundaries, late stops and mutations of future input.
- **Both scalar generators** passed the [additional policy checks](../itch-sparse/policy.py) for unknown skips and messages up to 65,535 bytes. An all-selected pipeline still emits the release header byte for byte. [Run + SSSE3](../itch-acceleration/packed/generate.py) is a separate transformation limited to the two tested projections. It shuffles a 16-byte region inside a validated payload. Some of those bytes belong to unrequested fields, which precludes claiming the public [projected-load guarantee](../../docs/testing.md#projection-and-compile-fail).
- **Separate instrumentation** recorded [scan and mode counters](observe.py) on every timed input using GCC. The counts agreed with a [Python model](behavior.py) rebuilt from the tag order. Neither instrumentation nor the model was present in the timed executables. No hardware counter or branch penalty is inferred from the timings.

These checks support the tested configurations. They cannot prove all possible schemas and sinks correct. The public compiler, runtime and generated headers are unchanged.

## Verify or reproduce

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

From this folder with Python 3.11 or newer and its standard library, verify the archive, run the regression tests and generate the standalone dashboard.

```sh
python3 -m unittest -q test_adaptive
python3 publish.py
python3 diagnose.py verify
python3 publish.py --out results/report
```

Open `results/report/FeedForge-Adaptive.html` locally. Select a workload, compiler and input. Compare any two paths, inspect individual pairs or experiment with modeled window decisions. The HTML contains all its data. The same directory contains the four SVGs, full Markdown tables and CSVs of process medians, paired ratios, policy counters and window sensitivity. The [GitHub workflow](../../.github/workflows/itch-evidence.yml) regenerates this artifact without running new timings on a shared CI runner.

To collect again, use a clean Linux x86-64 checkout with SSSE3, Git, GNU binutils, GCC and Clang with C++23 libraries and sanitizer runtimes. The build uses pinned [itch-book and fixed-decimal](../itch-comparison/sources.json) and [toml++](../itch-comparison/codegen.py) checkouts. Select three distinct guest CPUs allowed by your environment and choose fresh output directories.

```sh
python3 adaptive.py build --work results/new-build --gcc g++ --clang clang++-19 --jobs 4
python3 adaptive.py collect --work results/new-build --out results/new --cpus 3 4 1
python3 publish.py --archive results/new/measurements.zip --out results/new-report
```

For this collection we used `--cache ../itch-sparse/results/build` during preparation to reuse the pinned source checkouts, inputs and control headers. The builder checks revisions and hashes and compiles all replay executables afresh. The [offline tests](test_adaptive.py) also match all 20 published control binary hashes to the earlier [sparse](../itch-sparse/measurements.zip) and [SIMD](../itch-acceleration/measurements.zip) studies. New machines can produce different executables. The archive verifies internal consistency and source identities. It does not authenticate the measurement host.

The two experimental compilers are `feedforgec-run` and `feedforgec-window` under the work directory. Look in `headers/{run,window,run_simd}` for the measured header layouts. Use one implementation per executable. Alternative headers share include guards and namespace identifiers with the ordinary generator.

### Optional instruction profiles

After native collection finishes, use Valgrind with Callgrind to profile the matching executables separately. The [diagnostic](diagnose.py) checks the binary hashes against the timing archive, matches the entry points to the linked code and reconciles three calls per input. No simulator timing enters the comparisons. The [profile tables](PROFILES.md) are a follow-up analysis.

```sh
python3 diagnose.py --timing results/new/measurements.zip collect \
    --work results/new-build --out results/new-profiles --jobs 3
```
