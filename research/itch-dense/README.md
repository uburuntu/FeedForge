# Dense matches under Clang

[Full results](RESULTS.md) · [Study plan](PROTOCOL.md) · [Measured revision](https://github.com/uburuntu/FeedForge/tree/ae33c94df20418cf2d56804cbd084ffa2427f9c0/research/itch-dense) · [Raw trials](measurements.zip) · [Emitter](dense.inc) · [Interactive report](#verify-or-reproduce)

**Can a checked decoder beat itch-book when every message produces a match, while keeping the earlier sparse performance?** On the original Clang test, **Fused won all 24 pairs against itch-book** and used **49.5% less time**. It also stayed within the 5% limit on both sparse shuffles in all three sessions. The earlier [Run + SSSE3](../itch-adaptive/README.md) lost all 24 dense pairs in that study. We rebuilt and timed it again here.

[![Eight Clang paths on the all-selected shuffle and the sparse December mix. Fused took 3.797 and 2.460 nanoseconds per input frame respectively.](figures/overview.svg)](RESULTS.md)

The compiler finds four fields shared by three ITCH events. It loads them before choosing the typed callback. That small change in the generated C++ lets Clang remove jumps between event types for this consumer. The decoder still validates every frame. **This is a research generator for one-shot matches replay.** The public compiler, API, checked-in headers and streaming implementation are unchanged.

| Clang 19.1 · ns per input frame | Shipped switch | Run + SSSE3 | itch-book | Fused | Fused / itch-book | Faster pairs |
|---|---:|---:|---:|---:|---:|---:|
| 100% · original shuffle | 13.814 | 10.400 | 7.694 | **3.797** | 0.505× | 24 / 24 |
| 2.62% · December shuffle | 8.548 | 2.746 | 3.519 | **2.460** | 0.689× | 24 / 24 |
| 2.63% · August shuffle | 8.629 | 2.731 | 3.623 | **2.652** | 0.703× | 22 / 24 |

Times are medians of session medians. Ratios first pair trials in the same block. Dividing the displayed times can therefore give a different number. The timer includes framing, validation, callbacks and a common field consumer. All inputs are synthetic. Only the type frequencies in the dated mixes are historical. This is single-threaded throughput from memory on one shared Linux x86-64 VM. It cannot establish per-message latency.

## Which change mattered?

[The generated prefix](LOWERING.md) checks the exact payload length using the tag. It also finds the shares and match offsets in the same table. After an unselected frame, a 256-byte skip table handles consecutive skips. After a selected frame, the decoder delivers a distinct `execution`, `priced_execution` or `trade` object. The ordinary checked replay loop takes over at the first unsupported frame or short tail.

Two controls separate load placement from the way the fields are read. On the original dense Clang shuffle, Fused took **36.0% less time than Split** and **36.2% less than Shared**, winning 24 of 24 pairs against each.

| Path | Where are the fields read? | How are big-endian values formed? | Clang ns/frame |
|---|---|---|---:|
| Split | Inside each typed arm | Fixed-width copies and swaps | 5.942 |
| Shared | Before the switch | Portable byte reader | 5.927 |
| Fused | Before the switch | Fixed-width copies and swaps | 3.797 |

![Clang instructions, explicit stack references, simulated branches and symbol sizes on the original dense shuffle.](figures/machine.svg)

The two controls take almost the same time for different reasons. Split executes about 66 instructions per frame, with a simulated 389 conditional misses per 1,000 frames. Shared nearly eliminates those modeled misses but executes 97 instructions. Fused gets down to 63 instructions with a similar miss estimate to Shared.

Both Fused and itch-book use five field loads, including two for the six-byte timestamp. In the [linked Clang code](LOWERING.md#reading-the-measured-machine-code), Fused uses two conditional moves to select the tag contribution. itch-book branches by tag and saves two values to the stack. The [Callgrind counts](PROFILES.md) help explain the timing. They cannot measure hardware misses or isolate cycle costs.

The trade is code and data size. Clang's Fused replay symbol occupies **1,753 bytes** versus 1,365 for Run + SSSE3 and 483 for itch-book. The prefix also uses a 1 KiB route table and the skip table. Named symbol sizes exclude tables and can omit helpers. The study did not measure instruction-cache pressure in a larger application.

## Does order explain the win?

![Five all-selected populations on both compilers. Only the new shuffle and its grouped copy reuse the exact same records.](figures/populations.svg)

The [fresh shuffle and its grouped copy](POPULATIONS.md) contain identical messages, including field values. Sorting each block of 128 by type reduces tag changes from 65,470 to 3,071. itch-book drops from 7.379 to 5.103 ns/frame under Clang. Fused moves from 3.518 to 3.688. The paired advantage shrinks from **49.7% to 25.0%**. The sequence of offsets and observed values changes too.

The equal mix makes the advantage largest at 65.2% less time. With only trades it narrows to 20.0%. Fused passes the Clang lead screen on **all five** all-selected populations, winning 115 of 120 pairs against itch-book.

## Did sparse decoding regress?

![Three session ratios against itch-book and the two sparse FeedForge controls on Clang and GCC.](figures/sessions.svg)

We fixed the [rules](PROTOCOL.md) after exploratory runs and before balanced collection. A lead requires ≤0.95× time in each session and at least 18 wins in 24 pairs. Preserving performance allows ≤1.05× in each session. The thresholds are practical tolerances with no statistical confidence level.

- **Clang** used 11.8% less paired time than Run + SSSE3 in December and 7.6% less in August. The worst shuffled session cost 1.017×. The previous sparse cursor and itch-book cross-checks also passed. Grouped inputs, the flat mix and the 2.62% sweep stayed within 5% of Run + SSSE3 in every session.
- **Zero selections** were the exception. Clang took 1.037× Run + SSSE3 time overall. One session reached **1.05024×**, narrowly missing the limit. The cursor comparison also missed, at 1.073× in the worst session. This stress case only exercises skips.
- **GCC** also passed the original dense and sparse checks. It retained jumps between selected tags. Split beat Fused in 18 of 24 original dense trials. On grouped dense records and trades alone Fused took **28.4% and 37.0% longer** than Run + SSSE3. With 50% randomly selected, GCC's Fused took 10.7% longer than itch-book.

![Paired Fused time ratios against four controls for all 18 mixes and both compilers.](figures/effects.svg)

The [changing streams](../itch-adaptive/REGIMES.md) also select 50%. They alternate dense and sparse phases. In Clang, Fused costs 2.942–3.062 ns/frame on those four streams versus 6.653 on the random 50% sweep. These populations differ. The constant selection rate alone cannot predict the cost.

## What if the application treats events differently?

![Two Clang observers compared separately against itch-book, Run + SSSE3 and Split on four inputs.](figures/callbacks.svg)

A [separate 768-process follow-up](CONSUMER.md) doubled the calibration target to 12 ms. Four decoders each ran with the original consumer and with one that changes two arithmetic updates by message type. Every time ratio compares implementations using the **same** consumer. An independent Python observer checks all four output words.

On the dense shuffle, the repeat with uniform callbacks gave a 0.493× ratio against itch-book. With varied work, Clang [brought the jumps back](LOWERING.md#a-different-consumer-brings-the-branches-back). Fused still won **24 of 24** against itch-book, but the advantage narrowed to **16.1%**. It took only 3.2% less time than Split. Both consumers passed the sparse limits against Run + SSSE3 on both shuffled inputs. This makes the application callback part of the optimization decision.

## How much confidence should I place in it?

The dataset contains 6,912 primary processes and 34,560 measured batches. All ten rebuilt control binaries matched the earlier study byte for byte. Each new header passed the [boundary checks](../itch-sparse/GUARDS.md), [transitions](../itch-adaptive/TRANSITION.md), [255,744 independent field checks](FIELDS.md) and [sink tests](sink.cpp) with GCC and Clang under ASan and UBSan. The [implementation notes](LOWERING.md) trace the pointer bounds, callback stops, error handoff and current limitations.

The VM was noisy. **4,301 of 6,912** primary processes triggered a warning for a short or variable batch. Every observation stays in the analysis. The three Clang dense session ratios against itch-book were **0.505×, 0.488× and 0.516×**. The [tables](RESULTS.md) also show how the result moves when omitting one matched pair per session. Repeating an effect across guest CPUs gives useful evidence on this host. It does not establish a speed guarantee on a dedicated trading machine.

I would keep this as a candidate for uniform projections with an inlinable consumer. The larger code footprint, a separate path for short tails, the sensitivity to callback logic and GCC's different choices warrant another architecture and representative application callbacks before making it a default.

## Verify or reproduce

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

Run these commands from `research/itch-dense` with Python 3.11 or newer. Offline verification requires only the standard library.

```sh
python3 -m unittest -q test_dense
python3 publish.py
python3 diagnose.py verify
python3 publish.py --out results/report
```

Open `results/report/FeedForge-Dense.html` locally. Pick a compiler and workload, compare any two paths and expand the 24 trial pairs. Choose E, C or P in the field explorer to see where the payload offsets move. The folder also includes six SVGs, full timing tables and two CSVs with all primary process medians and paired comparisons. [GitHub Actions](../../.github/workflows/itch-evidence.yml) rebuilds this report from recorded evidence without timing a shared CI runner.

For fresh timings, start in a clean checkout on Linux x86-64 with SSSE3, Git, GNU binutils and GCC and Clang with C++23 libraries and sanitizer runtimes. The common target keeps the earlier SSSE3 baseline comparable. The [builder](emit.py) fetches pinned [itch-book and fixed-decimal](../itch-comparison/sources.json) and [toml++](../itch-comparison/codegen.py) sources. Choose three distinct allowed CPUs and new output directories. Run timing sessions sequentially without other builds or profiles.

```sh
python3 dense.py build --work results/build --gcc g++ --clang clang++-19 --jobs 4
python3 dense.py collect --work results/build --out results/new --cpus 3 4 1
python3 publish.py --archive results/new/measurements.zip --out results/new-report
```

For the published run we reused pinned dependencies, inputs and headers from `--cache ../itch-adaptive/results/build`. All replay executables were compiled afresh. [Tests](test_dense.py) compare the ten timed control binaries to their previously published SHA-256 digests. A different toolchain may generate different code. The verifier checks consistency and hashes, and cannot authenticate the host.

Look for `feedforgec-fused` and `headers/fused/itch50_matches.hpp` in the build directory. Use only one alternative in each executable. The study compilers retain the ordinary header guards, namespaces and metadata. To run the [independent bit and alignment test](FIELDS.md) directly from this directory, use the generated header with the runtime includes.

```sh
g++ -std=c++20 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all \
    -no-pie -I results/build/headers/fused -I ../../include fields.cpp -o results/check-fields
results/check-fields
```

### Optional follow-ups

A fresh archive produces the four main charts. Run the callback and instruction experiments separately against those same binaries to generate their own Markdown reports. The second command requires Valgrind with Callgrind. Both follow-ups are included in the published dashboard.

```sh
python3 consumer.py collect --work results/build --main results/new/measurements.zip \
    --out results/new-consumer --cpus 3 4 1
python3 diagnose.py --timing results/new/measurements.zip collect \
    --work results/build --out results/new-profiles --jobs 3
```
