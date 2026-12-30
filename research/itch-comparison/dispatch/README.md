# How much does it cost to skip a message?

[Protocol](PROTOCOL.md) · [Audit the charts](WORKFLOW.md) · [Reproduce on Linux](#reproduce-the-linux-pilot) · [Apple silicon](WORKFLOW.md#collect-on-an-m5) · [C++ generation](generator/dispatch.inc) · [Back to FeedForge](../../../README.md)

When only about one in 38 messages produces an event, most of the decoder's work is deciding what it can safely ignore. **A 512-byte size table was the most promising change to carry forward.** It preserves length checks and beat the original switch in all 40 paired comparisons on two shuffled, sparse historical-frequency workloads across two compilers. On the broad order workload, the direction changed between inputs.

This is an exploratory Linux x86-64 experiment on one AMD EPYC 9V74 virtual CPU. All traffic is synthetic. The public generator and runtime remain unchanged.

## A controlled sweep

We selected the same four fields from executions, priced executions and non-cross trades (E/C/P) at nine different frequencies. Each pass covered 131,072 frames and exactly 4,718,592 bytes. We used two arrangements of each stream, a deterministic shuffle and the same records sorted by tag within 128-frame blocks. The [schedule](study.py) interleaves the two arrangements across rounds.

![Relative replay cost of the 512-byte size table at nine selection rates. On both compilers, the biggest improvements occur on shuffled inputs with few matches.](../../../assets/selectivity.svg)

At 2.62% selection, GCC's paired table/switch time ratio moved from **0.29 shuffled to 0.62 grouped**. Clang moved from **0.40 to 0.81**. At 50%, Clang gave 0.78 shuffled and 1.01 grouped. Knowing only the number of selected message types, or even the fraction of selected records, would miss this difference.

## All five builds

Every row uses the same field observer and input within a compiler. The baseline is the shipped pair of switches. **Table** changes only the fallback size check. **Unified** combines size validation and event routing in one table. **A/D first** tests Add and Delete before the other tags. **No JT** compiles the original decoder with `-fno-jump-tables`.

![All 176 paired comparisons against the original switch. Both table designs are strongest on sparse shuffled streams. The unified design has visible costs on some dense inputs.](strategies.svg)

### Absolute time on two separate controls

These additional inputs use [published message frequencies](../mixes.json) from December 30 and August 30, 2019. They contain 1,048,576 synthetic frames each. **Matches** emits about 2.6% and **orders** about 98.5%. They use different projections and tag distributions from the controlled sweep.

Median **nanoseconds per input frame** include framing, decoding and the observer. A lower number means less time. The chart above pairs trials before taking a median, so dividing two table cells can give a different ratio or even reverse a close result.

| Compiler · profile · consumer | Switch | Table | Unified | A/D first | No JT |
|---|---:|---:|---:|---:|---:|
| GCC · Dec · matches | 10.39 | 3.48 | 3.68 | 8.66 | 9.56 |
| GCC · Aug · matches | 9.52 | 3.55 | 3.59 | 8.34 | 10.18 |
| Clang · Dec · matches | 8.82 | 3.89 | 3.75 | 8.82 | 7.91 |
| Clang · Aug · matches | 9.24 | 4.35 | 4.23 | 10.14 | 8.14 |
| GCC · Dec · orders | 12.76 | 12.24 | 13.16 | 11.29 | 10.99 |
| GCC · Aug · orders | 12.95 | 12.60 | 13.46 | 11.73 | 11.46 |
| Clang · Dec · orders | 14.38 | 13.25 | 15.54 | 14.11 | 12.39 |
| Clang · Aug · orders | 14.02 | 13.52 | 15.82 | 14.59 | 12.89 |

### How much confidence should we place in a difference?

The [collection revision](https://github.com/uburuntu/FeedForge/tree/2b69524249f77acf287f4013cec5abd94ff7662f/research/itch-comparison/dispatch) used GCC 14.2 and Clang 19.1.7 on Linux, pinned to logical CPU 3. It measured 44 compiler/workload combinations × 10 balanced blocks × 5 processes. **1,649 of 2,200 processes** triggered at least one batch dispersion or duration flag. All observations are included.

We got a useful negative control for free. Clang's order binaries for `switch` and `hot` had identical SHA-256 hashes. They still showed paired ratios of **0.961** in December and **1.019** in August. Small differences on this host are hard to interpret. No JT had lower paired times on the four broad controls, worth testing on physical hardware before changing a global compiler flag.

The next test is to compare the original and table implementations under AppleClang, then measure cycles and branch events on a physical Linux core. Keep both projections and both arrangements. A fixed threshold for switching strategies would be premature. The measurements here describe sustained in-memory replay. They cannot establish packet-to-order latency or message-level p99.

## What the compilers did

The E/C/P consumer needs only three tags. Every other known message still needs an exact length check. GCC 14.2 lowered that second switch to an indirect branch. The alternative indexes the tag as an unsigned byte into a `constexpr` array. A zero length means unknown. Comparing against the wire size still happens before accepting a skip.

```asm
; GCC 14.2, x86-64, original fallback after range checking
movsxd rcx, DWORD PTR [rbp+rcx*4]
add    rcx, rbp
jmp    rcx

; Same build, lookup fallback after selecting the table base
movzx  ebp, WORD PTR [rbp+rcx*2]
test   bp, bp
je     unknown
cmp    rax, rbp
je     valid_skip
```

Labels above describe the destinations. [The emitter patch](../probe/lookup.patch) changes how the expected size is found. The [other two experimental emitters](generator/dispatch.inc) change which dispatch happens first.

### Fewer instructions can still cost more time

Each cell below describes the **same December-frequency E/C/P input**. ELF sizes and branch sites come from the optimized timing executable. Instruction counts are dynamic counts under Callgrind. The two miss columns are **simulated predictions per 1,000 input frames**. A hardware event request for user-mode cycles was denied on this VM.

| Compiler · strategy | Replay bytes | Whole .rodata (B) | Indirect jump sites | Instructions/frame | Conditional misses / 1k | Indirect misses / 1k |
|---|---:|---:|---:|---:|---:|---:|
| GCC · switch | 1,077 | 908 | 1 | 41.6 | 27 | 585 |
| GCC · table | 845 | 1,280 | 0 | 34.8 | 27 | 0 |
| GCC · unified | 830 | 1,792 | 0 | 37.9 | 27 | 0 |
| GCC · A/D first | 1,118 | 904 | 1 | 29.1 | 680 | 51 |
| GCC · no jump tables | 1,314 | 748 | 0 | 44.2 | 593 | 0 |
| Clang · switch | 1,354 | 864 | 1 | 36.8 | <1 | 621 |
| Clang · table | 1,322 | 1,216 | 0 | 39.4 | 27 | 0 |
| Clang · unified | 1,058 | 2,056 | 1 | 47.0 | 27 | 51 |
| Clang · A/D first | 1,387 | 864 | 1 | 39.8 | <1 | 621 |
| Clang · no jump tables | 1,633 | 704 | 0 | 40.3 | 614 | 0 |

- **Size lookup.** Clang executes about 7% more instructions with this change, while GCC executes about 16% fewer. Both lose the indirect jump. The 512-byte array also occupies read-only storage. The whole-section delta includes removed jump targets, constants and padding.
- **Unified routing.** One 32-bit entry carries both length and handler ID. This produces the smallest replay function for both compilers. Clang still emits an indirect jump and its read-only section more than doubles versus the original.
- **A/D first.** GCC executes the fewest instructions here, but the model trades indirect misses for conditional ones. A high combined frequency for Add and Delete does not make their relative order predictable. Clang folds the **broad** A/D-first and original versions into identical executables.
- **No jump tables.** Removing jump tables globally leaves more comparisons. GCC goes from 17 to 39 conditional jump sites and Clang from 13 to 42. This diagnostic cannot isolate the cost of one branch.

### Order is an independent variable

At 2.62% on the **controlled sweep**, GCC's switch executes 41.6 instructions per frame in both arrangements. Grouping by tag reduces its modeled indirect misses from about 702 to 47 per 1,000 frames. Clang goes from 735 to 61. The table has zero modeled indirect misses in both orders for both compilers. Grouping also changes the alignment of following records. These observations support a branch-prediction hypothesis without isolating its cost in cycles.

Every simulated three-pass profile recorded at most 55 first-level instruction-cache misses in the specified 32 KiB model. It shows little sustained instruction-cache pressure with this isolated loop. A larger application sharing the front end could behave differently. Hardware cycles, cache misses, branch mispredictions and stalls remain open measurements.

## Correctness before timing

The [streaming conformance test](conformance/replay.cpp) added after this pilot compares the four generated decoders against an independent wire reader. It overwrites the caller's buffer after each push, splits the two-byte length prefix, tries short scratch buffers and checks which error or consumer stop takes precedence. [Run the tests on one compiler](WORKFLOW.md#check-the-decoder).

Each of the 20 builds was checked against an independent expectation for **33,280 combinations** of message tag, payload length and sink decision. It checks status, observed tag, expected size, actual size and callback count, including invalid lengths on skipped records. Across 220 applicable compiler, strategy, projection and input combinations, sanitizer traces and timed observer words matched the references. The separate allocation probe saw zero calls to replaceable global C++ allocation functions during replay. This probe does not intercept direct `malloc` or private allocators.

A preliminary collection stopped on its 26th process because the six-path validator required a positive event count. A [regression test](test_study.py) covers the explicit opt-in for the two zero-selection inputs. The full schedule restarted from the first process. No measurements from the interrupted attempt entered the plots.

## Reproduce the Linux pilot

> [Prepare a historical worktree](../../README.md#repeat-a-historical-collection) before collecting new timings.

Start at the repository root with Git, Python 3.11+, GNU binutils, GCC 14 and Clang 19 with ASan/UBSan runtimes and libstdc++ 14. The scripts use the Python standard library. The generator runs from a temporary copy of the compiler sources. The normal CMake build does not compile any experimental code.

### Build and check

```sh
set -eu
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT/research/itch-comparison"
WORK="$PWD/results/dispatch"
mkdir -p "$WORK"
git init -q "$WORK/toml"
git -C "$WORK/toml" fetch --depth=1 https://github.com/marzer/tomlplusplus.git \
  30172438cee64926dc41fdd9c11fb3ba5b2ba9de
git -C "$WORK/toml" checkout -q --detach FETCH_HEAD
python3 dispatch/variants.py --ff "$ROOT" --toml "$WORK/toml" --cxx g++ --out "$WORK/headers"
python3 dispatch/inputs.py --ff "$ROOT" --out "$WORK/inputs"
python3 -m unittest -q
python3 -m unittest discover -s dispatch -q
python3 dispatch/test_inputs.py --inputs "$WORK/inputs" -q
python3 dispatch/build.py --build "$WORK" --gcc g++ --clang clang++-19 --jobs 4
```

Use an empty work directory. A prior six-path build already has the pinned `toml` directory and can supply the `--toml` argument. The build produces 20 timing executables and 60 separate verification executables. Each generated header is shared between compilers.

### Collect and inspect

Keep the shell variables above. Check CPU eligibility with `taskset -cp $$` and choose one available logical CPU. Use a fresh output directory on every attempt. The collector requires a clean study checkout and saves data under the ignored `results/` directory.

```sh
CPU=3
python3 dispatch/study.py collect --build "$WORK" --out "$WORK/run" --cpu "$CPU"
python3 dispatch/study.py verify "$WORK/run"
python3 dispatch/inspect_code.py "$WORK/bin/gcc-matches-table"
objdump -d -C -Mintel "$WORK/bin/gcc-matches-switch" > "$WORK/switch.asm"
objdump -d -C -Mintel "$WORK/bin/gcc-matches-table" > "$WORK/table.asm"
```

Search for `replay_binary_file<Receiver>` in the disassembly. The optional simulation below uses Valgrind 3.24 and runs **after** native timing. It requires distinct replay symbols. A compiler that inlines the whole function will fail that check. Omit the simulation command and the `--simulation` argument to generate only the native report.

```sh
python3 dispatch/simulate.py --build "$WORK" --out "$WORK/model" --jobs 3
python3 dispatch/report.py --run "$WORK/run" --simulation "$WORK/model" \
  --titles "GCC 14.2" "Clang 19.1" --out "$WORK/figures"
```

Set the two chart titles to your actual compiler versions. `report.py` checks the native archive and, if supplied, reconciles every profile with the input, executable and raw Callgrind counts. The output contains SVG charts and CSV tables. The run directory holds raw process records, per-pair ratios, all warnings, environment details, build commands, source fingerprints and checksums. Keep full archives outside Git.

For AppleClang, use the [native arm64 workflow](WORKFLOW.md#collect-on-an-m5). It pairs the dispatch pilot with the [original cross-project comparison](../README.md#run-the-comparison) and records Mach-O evidence. The commands above target x86-64 Linux.
