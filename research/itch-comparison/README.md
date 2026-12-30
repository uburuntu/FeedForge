# FeedForge · Comparing Nasdaq ITCH decoders

**Can generated C++ beat a handwritten selective parser when both produce exactly the same order events?**

Start with [groovg/itch-book](https://github.com/groovg/itch-book/blob/b502b002abf650760b79c010b3ae3a8f82896ae8/include/itch/parser.hpp#L22-L138). Its compile-time handler selection already lets the optimizer eliminate work. That makes it a demanding baseline. Compare [JumpCodeFrog](https://github.com/JumpCodeFrog/itch50-decoder/blob/29fd32243fa63835f4ccdb9446450c4098a397ca/include/itch/decoder.hpp#L114-L193) to study a different dispatch design and include both ways to use itchcpp.

**What has been tested** · The six C++ paths below produced exactly the expected order events across 4,194,304 synthetic input frames per path. A separate experiment found that GCC eliminated unused fields even without an explicit four-field projection. The [timing harness](#run-the-comparison) measures both the broad order workload and a sparse execution workload.

[Benchmark protocol](PROTOCOL.md) · [Pinned revisions](sources.json) · [Correctness evidence](evidence/preflight-linux.json) · [Compiler evidence](evidence/codegen-linux.json) · [Run order](schedule.csv)

**Current head-to-head results** · [Ten paths across four projects](../itch-acceleration/PEERS.md) compares the shipped decoder, five experimental headers and the four external APIs on both compilers. [Inspect the two collections](../itch-acceleration/README.md), including slower results and differences in validation.

**Follow-up study** · [How much does it cost to skip a message?](dispatch/README.md) compares four generated dispatch strategies and a compiler control under GCC and Clang, across nine selection rates.

## Which comparisons answer which questions?

| ID | Pinned implementation and entry point | Reason to include it | Difference to disclose |
|---|---|---|---|
| `ff` | [FeedForge 1bc3877, order projection](https://github.com/uburuntu/FeedForge/blob/1bc3877fb9a5c2c166a29360361f994fe0c1f9eb/pipelines/order_events.toml) · `replay_binary_file` | Candidate. Selects eight tags and their requested fields at build time. | Checks exact sizes even on skipped records. Stops on unknown types. |
| `all` | [FeedForge, all types](https://github.com/uburuntu/FeedForge/blob/1bc3877fb9a5c2c166a29360361f994fe0c1f9eb/pipelines/all_messages.toml) · same consumer | Internal control for how much work an inlined consumer can eliminate. | The generated dispatch and framing paths change too. Use the separate field experiment to isolate field selection. |
| `book` | [groovg/itch-book b502b00](https://github.com/groovg/itch-book/blob/b502b002abf650760b79c010b3ae3a8f82896ae8/include/itch/messages.hpp#L18-L197) · `itch::parse` | **Primary external baseline.** Checks 23 wire lengths. Only needed handlers are defined. Its 17 typed decodes include the eight selected tags. | Distinguish A/F with `attributed`. C's printable flag becomes a bool. Restrict common valid C records to Y/N. Disable book updates. |
| `jump` | [JumpCodeFrog/itch50-decoder 29fd322](https://github.com/JumpCodeFrog/itch50-decoder/blob/29fd32243fa63835f4ccdb9446450c4098a397ca/include/itch/tables.hpp#L25-L68) · `Decoder::decode_bulk` | Header-only, dense lookup table, typed callbacks and borrowed strings. Verifies exact lengths. | 22 tags. `O` is unknown. Zero prefix stops without consuming it. Use the core headers independently of the Linux performance tools. |
| `overlay` | [bbalouki/itchcpp 8684019, lazy](https://github.com/bbalouki/itchcpp/blob/8684019b7dd33cabaf0e1ba02b52bd8bc8e18f0e/include/itch/overlay.hpp#L149-L386) · `for_each_message` | Reads the chosen fields on demand. Useful alternative to generation. | A and F use the same typed view. For F, the adapter uses the public `read<uint32_t>(36)` for MPID. The callback uses `std::function`. |
| `eager` | [bbalouki/itchcpp, eager](https://github.com/bbalouki/itchcpp/blob/8684019b7dd33cabaf0e1ba02b52bd8bc8e18f0e/src/parser.cpp#L235-L375) · `Parser::parse` | Measures a public variant/visitor API. Same decoder project as `overlay`. | Decodes full records before selection. Uses the callback overload with no output vector. Both itchcpp paths allow oversized messages. |

These are four projects and six paths. Each path builds separately to avoid header and namespace collisions. FeedForge is Apache-2.0. The three external C++ projects and [fixed-decimal](https://github.com/groovg/fixed-decimal/blob/a25e15801e32977df9abbea6a1819eecc9befaa9/cpp/include/fixed_decimal.hpp#L1-L21) are MIT-licensed at the selected pins. The scripts fetch upstream sources directly. No competitor code or exchange recording is bundled.

## A workload that could reverse the conclusion

FeedForge's original [mixed fixture case](https://github.com/uburuntu/FeedForge/blob/1bc3877fb9a5c2c166a29360361f994fe0c1f9eb/docs/benchmarking.md#frozen-corpus-and-workloads) emits 8 of 23 frames, or **34.78%**. Its design makes it useful for branch coverage. The same projection would emit **more than 98%** in two historical sessions, even though it selects just eight types.

| Published session census | Total frames | A + D | Eight order events | E + C + P |
|---|---:|---:|---:|---:|
| [2019-12-30](https://github.com/KareemJandali/itchbook/blob/3c646f9da182136125059243b475f7b8baa53773/validation/census-2019-12-30.json#L3-L9) | 268,744,780 | 86.14% | 264,460,539 · 98.41% | 7,041,343 · 2.62% |
| [2019-08-30](https://github.com/KareemJandali/itchbook/blob/3c646f9da182136125059243b475f7b8baa53773/validation/census-2019-08-30.json#L3-L9) | 310,317,357 | 86.91% | 306,338,136 · 98.72% | 8,172,743 · 2.63% |

The secondary E/C/P consumer reads executions, executions with price, and non-cross trades. It is a useful sparse workload. It cannot calculate consolidated trading volume or account for broken trades on its own.

[Stored counts](mixes.json) are from a third party. We checked the tag totals and reconstructed the reported byte totals using the FeedForge fixture lengths plus two prefix bytes per message. The public test borrows **only frequencies**. It makes no claim about current traffic, real order lifecycles, bursts or original sequencing.

## What ran on Linux x86-64

GCC 14.2, C++23, `-O3 -DNDEBUG -fno-lto`. Each implementation received the same marker-free bytes. An independent byte comparison checked the full ordered projection, including 48-bit timestamps, raw prices, the fourth MPID byte, both replacement IDs and all symbol padding. Each row represents one input per implementation.

| Input | Frames | Expected order events | Outcome |
|---|---:|---:|---|
| Selected types | 8 | 8 | Six passes |
| Shared types | 22 | 8 | Six passes |
| All FeedForge types | 23 | 8 | Five passes. `jump` reported the expected unknown `O`. Its selected events still matched. |
| December mix, shuffled and grouped separately | 1,048,576 each | 1,031,860 each | Six passes on both |
| August mix, shuffled and grouped separately | 1,048,576 each | 1,035,130 each | Six passes on both |

The checks cover the eight selected event types. They do not certify decoding of every field of all 23 types. Grouping reorders the same synthetic records within blocks of 128. Four large inputs contain 4,194,304 frames in total, including rearrangements of two sets of records.

### A compiler result worth following up

Using the same E/C/P selection, [observer](field_probe.cpp) and field order, the [four-field configuration](narrow.toml) generated a 74,107-byte header. The all-fields wildcard generated an 80,082-byte header. **GCC 14.2 emitted byte-identical optimized assembly for both**. The program consuming only those fields let the optimizer discard the other loads. Both observers and a third configuration agreed with an independent calculation on 65,536 frames and 1,717 selected events.

An initial layout put the match number before quantity. Keeping that layout as a diagnostic changed instruction scheduling in all three paths. The [assembly diff](evidence/field-order.diff) shows reordered loads and byte swaps. This is why the primary control preserves wire order. Assembly identity is specific to this observer and toolchain. It says nothing about the speed of message filtering, other compilers or external callbacks.

The next experiment is to inspect the same generated functions under AppleClang on the M5. If those paths also compile identically, focus profiling on framing, dispatch and the six-byte timestamp. GCC's emitted code here used one four-byte load plus two byte loads for the timestamp. [JumpCodeFrog's loader](https://github.com/JumpCodeFrog/itch50-decoder/blob/29fd32243fa63835f4ccdb9446450c4098a397ca/include/itch/load_be.hpp#L41-L73) uses a two-byte and a four-byte load. A controlled change to the load primitive inside one decoder would separate that question from handler overhead.

## Run the comparison

> [Prepare a historical worktree](../README.md#repeat-a-historical-collection) before collecting new timings.

Work from a **clean Git clone**. Use a recent C++23 compiler and standard library with `std::expected`, Python 3.11+, and Git with GitHub access. The scripts use Python's standard library. Preparation fetches the exact upstream revisions in [sources.json](sources.json) and [codegen.py](codegen.py), including the FeedForge baseline. This keeps the comparison reproducible when other commits land on `main`. Prepare your own build locally. Collection runs those binaries. Use `validate` to inspect someone else’s archive offline.

### MacBook Air with Apple silicon

For the combined M5 pilot, follow the [single-command collection guide](dispatch/WORKFLOW.md#collect-on-an-m5). It runs the dispatch experiment and the six paths below, then verifies one evidence archive. The separate six-path workflow remains available here.

Open a native arm64 terminal with current Xcode command-line tools. Connect AC power, turn off Low Power Mode, and close heavy applications. Run these commands from the repository root.

```sh
cd research/itch-comparison
export CXX="$(xcrun --find clang++)"
export SDKROOT="$(xcrun --sdk macosx --show-sdk-path)"
export MACOSX_DEPLOYMENT_TARGET="$(sw_vers -productVersion)"
mkdir -p results
{ "$CXX" --version; xcrun --show-sdk-version; sw_vers; } > results/toolchain.txt
python3 -m unittest -q
python3 prepare.py --out results/build --jobs 2
python3 run.py collect --build results/build --out results/pilot \
  --mode pilot --suite matrix --projection both
python3 run.py validate results/pilot
```

Use the same terminal and Xcode version for preparation and collection. Keep `results/toolchain.txt` for build-time provenance. On Linux x86-64, skip the Apple environment setup and use `export CXX=g++` with GCC 14 or newer. To restrict the collector and its children to one available logical CPU, add `--cpu N` to `collect`. The M5 uses OS scheduling. The harness has been exercised on Linux. Native M5 verification is pending.

### What runs

1. **Prepare once.** Compile the FeedForge schema compiler and generate the sparse [match projection](narrow.toml). Build each of the six paths separately for both projections, with four executables per path and projection. Generate and verify the input bytes. Run optimized and sanitized trace checks, probe replaceable C++ allocations, then check the exact timed executable's observer against [an independent Python reader](reference.py). Only a successful preparation writes `build.json`.
2. **Collect.** Reuse that build directory with a fresh output directory for each attempt. The full pilot runs eight comparisons, each with 108 fresh processes. Shorter pilot batches accelerate iteration. No compilation, Python work, terminal output or input-file reads occur inside a timed batch. To try a single comparison first, use `--mode smoke --suite primary --projection orders`.
3. **Inspect.** Open `results/pilot/report.md`. Time per input frame is the primary metric. `summary.json` lists per-session estimates, paired intervals and every quality flag. A lower time on a grouped input can motivate a branch-counter experiment. Grouping changes alignment too, so elapsed time alone cannot establish the cause.
4. **Verify.** The validator checks artifact hashes, code and executable identities, observer words, calibration, schedule and environment records. It reconstructs the summary and report from `raw.jsonl`. For an archived run use the revision recorded in `plan.json`. Keep all six files together, including `SHA256SUMS`. The checks detect drift and do not authenticate the origin of a dataset.

| Option | Choices and scope |
|---|---|
| `--suite` | `primary` uses December shuffled. `replicate` adds August shuffled. `matrix` adds both grouped inputs. |
| `--projection` | `orders` emits eight event types. `matches` emits three types and four fields. `both` runs orders first. |
| `--mode` | `smoke` tests the pipeline. `pilot` runs the balanced sequence without idle periods. `study` uses longer batches and includes at least 30 minutes of idle time per comparison. |

For a cooled primary run after the pilot, use `python3 run.py collect --build results/build --out results/study --mode study --suite primary --projection orders`. Review the before/after power and thermal snapshots in `environment.jsonl`. The collector records available signals and assumes the foreground process uses the default QoS. The operator must check power transitions, thermal warnings and missing readings. See the [measurement rules](PROTOCOL.md) before reporting any performance claim.

### Why do skipped messages cost time?

The December match consumer ignores **97.38% of frames**. The decoder must still reject unknown tags and wrong sizes. In the Linux pilot, sparse replay exposed a much larger gap to groovg than broad replay. Inspecting the hot loop suggested a test. GCC 14.2 used an indirect jump for FeedForge's second switch, which validates the unselected messages. What if we looked up their sizes directly?

The [experiment](skip_probe.py) applies a [small patch](probe/lookup.patch) to a temporary copy of the pinned generator. It creates a 256-entry table from the schema. Each entry is a 16-bit wire size, with zero reserved for unknown tags. The first switch still handles selected events. The shipped decoder, source pins and main comparison stay unchanged.

| GCC 14.2 x86-64 in the sparse replay loop | Observed instructions, Intel syntax |
|---|---|
| Baseline switch | `movsxd rcx,DWORD PTR [rbp+rcx*4]` → `add rcx,rbp` → `jmp rcx` |
| Table lookup | `movzx ebp,WORD PTR [rbp+rcx*2]` → `test bp,bp` → conditional jump for an unknown tag |

After preparation, run this in the same shell. On Linux, add the same `--cpu N` used for the pilot.

```sh
python3 skip_probe.py --build results/build --out results/skip
```

Before timing, the [outcome check](probe/outcomes.cpp) compares status, tag, expected size, actual size and callback count for all 256 tags, lengths 0 through 64 and both sink decisions. That covers 33,280 combinations per projection. Sanitized traces must match the original on all seven inputs. The timed candidate must also match the independent observer.

The probe runs six pairs per workload, alternating which decoder goes first. `summary.json` gives the median of the six paired table/switch time ratios and both process medians. Values below one favor the table. Use `raw.jsonl` to inspect variation. The Linux runs suggested the largest benefit on shuffled sparse input. The probe was designed after seeing the pilot, so keep it separate from the six-path comparison. Check the direction again under AppleClang and look for regressions on the broad workload. Attributing the change to branch misses requires hardware counters.

### Smaller independent checks

From this directory, the following commands isolate the broad trace check, compiler experiment and schedule. Use separate new output folders.

```sh
python3 preflight.py --full --out results/verify --keep-inputs
python3 codegen.py --out results/assembly
python3 schedule.py | diff -u schedule.csv -
```

Omitting `--full` uses 65,536 frames per mix. Omitting `--keep-inputs` avoids retaining about 123 MiB. Compare the `cases` array of `results/verify/preflight.json` with [the Linux reference](evidence/preflight-linux.json). Input hashes, expected output hashes, counts and eligibility must match. The assembly experiment assembles and runs the actual `.s` files. Inspect `results/assembly/codegen.json` and the generated assembly for your toolchain.

## Candidates held out of the first comparison

| Candidate | Decision based on pinned source inspection |
|---|---|
| [chronoxor/CppTrader d9625c8](https://github.com/chronoxor/CppTrader/blob/d9625c83e4d592eff65281b00e3e79348d413eeb/include/trader/providers/nasdaq/itch_handler.inl#L346-L372) | Its timestamp reader advances six bytes but uses the first three. The [F handler](https://github.com/chronoxor/CppTrader/blob/d9625c83e4d592eff65281b00e3e79348d413eeb/source/trader/providers/nasdaq/itch_handler.cpp#L359-L377) consumes one attribution byte. Re-evaluate a revision that passes the full projection. |
| [libtrading 9cf4dfa](https://github.com/libtrading/libtrading/blob/9cf4dfa58fd7201935f7bf7e9046d78653e041d3/lib/proto/nasdaq_itch50_message.c) | C decoder advances through a buffer and returns a pointer into wire data. Comparing that call alone would omit field conversion and the typed consumer. |
| [KareemJandali/itchbook 3c646f9](https://github.com/KareemJandali/itchbook/blob/3c646f9da182136125059243b475f7b8baa53773/include/itchbook/itch/parser.hpp) | Different project from groovg. Its reader and parser feed raw payloads to a handler. Its published type counts are useful inputs. |
| [bookwright-dev/itch5 4f0f7a1](https://github.com/bookwright-dev/itch5/blob/4f0f7a1bbfeb7d40262af4080bd8f9b4396309fa/src/lib.rs#L532-L709) | Best later Rust control. Use a native binary and numeric E/C/P projection to avoid comparing trimmed text with fixed-width bytes. Read every requested lazy field. |

The [measurement protocol](PROTOCOL.md) separates eligibility, workload construction, collection and interpretation. Keep platform-specific timing artifacts in the ignored results directory.
