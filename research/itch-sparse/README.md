# Can FeedForge beat itch-book on sparse matches?

[All measurements](RESULTS.md) · [Study plan](PROTOCOL.md) · [Measured sources](https://github.com/uburuntu/FeedForge/tree/99a9f109b6ecbd393fb95b16ba59916f972f568b/research/itch-sparse) · [Raw evidence](measurements.zip) · [Verify or reproduce](#verify-or-reproduce)

**A generated skip loop closed the gap.** When the consumer needs only executions and non-cross trades, about 97 of every 100 frames need validation but no callback. The shipped decoder spends most of its time dispatching those frames. The experiment validates runs of them with a moving pointer and a 256-byte table.

On two shuffled synthetic ITCH mixes, the loop took **16.0–24.3% less time per input frame than [groovg/itch-book](https://github.com/groovg/itch-book)** across four compiler and mix combinations. It beat the shipped FeedForge switch in 72 of 72 paired blocks and itch-book in 64 of 72. Three comparisons with itch-book cleared the [consistency rule](PROTOCOL.md). The fourth had one near tie.

![Six paths compared with itch-book. The shipped switch takes 2.42 to 3.26 times as long. The pointer loop takes 0.76 to 0.84 times as long.](figures/comparison.svg)

Each input has 1,048,576 frames. The dates refer to historical type frequencies. The bytes and order are synthetic. All paths see identical valid, marker-free data and feed the same four fields per [E, C or P event](../itch-comparison/narrow.toml) to a common consumer. This measures single-threaded throughput from memory. It includes framing, validation, dispatch and the consumer. It cannot establish per-message latency.

The [adaptive dispatch follow-up](../itch-adaptive/README.md) tests whether the decoder can keep this advantage when orders dominate or the selection rate changes mid-stream.

## How well did it repeat?

The numbers below compare the pointer loop's time with each baseline. **Lower is better.** A ratio of 0.840× means 16.0% less time. Each session compares six matched blocks using the exponential of the median log ratio. We report the median of the three session ratios. The [absolute times](RESULTS.md) use a separate median for each path.

| Shuffled input | vs shipped | vs previous size table | vs itch-book | Faster than itch-book | Meets rule vs itch-book |
|---|---:|---:|---:|---:|:---:|
| December · GCC 14.2 | 0.263× | 0.752× | 0.840× | 16 / 18 | Yes |
| December · Clang 19.1 | 0.324× | 0.753× | 0.773× | 17 / 18 | Yes |
| August · GCC 14.2 | 0.271× | 0.804× | 0.809× | 14 / 18 | No |
| August · Clang 19.1 | 0.297× | 0.728× | 0.757× | 17 / 18 | Yes |

Before balanced timing we chose a practical threshold of at least 5% less time in **each** session and a win in at least 14 of 18 paired blocks. GCC on August returned 0.758×, **0.998×** and 0.809×. The middle session keeps us from claiming a consistent lead across all four comparisons.

![Each dot is a paired time ratio. The August GCC result in session B falls just below parity and above the 0.95 cutoff.](figures/sessions.svg)

All three sessions ran on one Linux x86-64 virtual machine reporting an AMD EPYC 9V74. We pinned sessions A, B and C to guest CPUs 3, 4 and 1 respectively. These share a host. Across all workloads, **1,923 of 3,024** fresh processes triggered a timing warning for short or variable batches. We retained all five batches per process and every process. This is a noisy replication on one machine. The rule has no statistical confidence level.

We chose the pointer variant after exploratory runs. We discarded those timings, including an early draft that failed to update the loop bound. The measured version rechecks the moving pointer on every iteration. See the [boundary tests](GUARDS.md) and [original comparison](../itch-acceleration/PEERS.md).

## When does the extra check pay for itself?

![Paired time ratios across orderings, tag distributions, selection rates and broad order projections. The pointer loop loses to the shipped switch on all eight broad orders comparisons.](figures/workloads.svg)

- **Change the order.** Grouping by tag inside blocks of 128 helps the switch. The pointer loop still clears the rule against itch-book on both grouped mixes with both compilers.
- **Change the skipped types.** With the 20 skipped types equally frequent to within one record, Clang wins all 18 pairs against itch-book. GCC wins 12 and takes 12% longer in session C. The distribution still matters.
- **Change the selection rate.** With 131,072 frames and 4,718,592 bytes per pass, both compilers clear the rule against itch-book at 0% and 2.62% selected. Neither clears it at 10%. At 50% the loop takes 39–46% longer. This smaller input changes the working set and type mix, so it gives no universal crossover point.
- **Select almost everything.** The broad orders consumer needs over 98% of the frames. The extra test usually leads directly to the general decoder. Across all eight comparisons the loop takes **9.7–26.3% longer than the shipped switch**. It also adds 101 bytes to GCC's matches replay symbol and 80 bytes to Clang's.

**The loop stays in the research compiler.** The public generator and its C++20 headers stay unchanged. A deployment would need to know how often a consumer actually skips messages. Counting selected tags in a schema cannot tell us that.

## Why the gap exists

Both implementations use C++ switches. Their generated machine code differs. FeedForge's fallback asks which tag-specific size check to execute. In the GCC build, each of the 1,021,102 skipped December frames dispatches through the same indirect jump. Clang merges the two switches, so every frame uses an indirect jump. The pinned [itch-book parser](https://github.com/groovg/itch-book/blob/b502b002abf650760b79c010b3ae3a8f82896ae8/include/itch/parser.hpp#L114-L138) instead asks for a value, the expected length. Both compilers turn its length switch into a data lookup and remove unused callbacks.

![Linked replay code size, simulated instructions per frame and indirect branch prediction misses on the same December bytes in two orders.](figures/dispatch.svg)

Group the same records by type inside blocks of 128 and the simulated indirect misses per thousand frames on the shipped path drop from 585 to 41 under GCC and from 621 to 52 under Clang. The previous 512-byte fallback table removes that dispatch. It still runs the general framing and selection logic on every record. The new loop moves the common skip case ahead of that work.

The [instruction-level profiles](MECHANISM.md) come from the exact timed executables in separate Callgrind invocations. Hardware event access was denied on this VM. Treat the simulated counts as evidence about control flow. They do not determine the number of cycles lost to prediction on a physical core.

## A proof for one skipped frame

A 256-entry table maps each byte tag to **the exact size of a short unselected message**. Zero means the normal decoder must decide. That covers unknown tags, selected events and known payloads wider than 255 bytes. The [compiler extension](skip.inc) derives the table from the schema and selected events. No ticker, date, input frequency or ITCH tag is built into the algorithm.

| Path | What happens before the general decoder |
|---|---|
| Gate | After ordinary framing checks, compare the full length with the skip table. |
| Offset loop | Recognize consecutive exact skips while at least 257 bytes remain. Accumulate counts locally. |
| Pointer loop | Keep the same checks and compare a moving pointer to a precomputed last safe start. |

The essential part of the pointer loop is shown below. The generated code enters only when at least 257 bytes remain and the span size fits in `ptrdiff_t`. This makes the final pointer subtraction representable.

```cpp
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
```

1. **Bound the read.** The complete two-byte prefix and any payload from 1 through 255 bytes fit. Recheck the moving pointer every iteration.
2. **Exclude the marker and long messages before reading the tag.** Only a zero high byte and a nonzero low byte can pass. A 292-byte payload cannot masquerade as a 36-byte payload.
3. **Require exact equality.** A matching nonzero table entry proves both the tag and length are safe to skip. A and C both occupy 36 bytes, but the matches pipeline must deliver C. Their entries are 36 and zero respectively.
4. **Resume at the first unproven prefix.** Commit both counters, then use the existing replay body without advancing past the current record. The decoder still owns selected callbacks, unknown-message policy, malformed sizes, end markers and short tails. A callback can stop or change future data before the next iteration.

The moving pointer depends on one byte of the current prefix. The full high-byte and tag checks still guard each advance. The [linked code](measurements.zip) shows GCC advancing with one `lea` and Clang with two additions. The deployed `decode_one` and chunked state machine are unchanged.

## Correctness gates

- For every compiler and path, compare optimized and ASan/UBSan traces against independent reference bytes, check the timed four-word observer, and probe replay for C++ allocations. Compare the two projects only on common valid frames. FeedForge stops on errors. itch-book can count an error and continue.
- For every new variant, compiler and projection, run [772,392 replay checks](GUARDS.md). Exercise every 16-bit length prefix, all byte tags, the exact entry boundary, all 64 starting alignments, malformed lengths and high-byte aliases. Compare all summary fields and ordered event data. Poison unread bytes after terminal frames and let callbacks modify future input.
- Match the original [streaming transcripts](../itch-comparison/dispatch/baseline/conformance.json). Test [unknown-message skipping and extended schemas](policy.py) with payloads of 1, 255, 256, 292 and 65,535 bytes. The all-selected header must remain byte-identical. These checks cover the tested policies, schemas and sinks. They do not prove every possible generated program correct.

## Verify or reproduce

> [Prepare the v1.0 sources](../README.md#verify-the-v10-studies) before running these commands. Use a clean historical worktree for new timings.

From this directory with Python 3.11+ and the standard library, verify the bundled archive and regenerate the offline explorer.

```sh
python3 -m unittest -q test_bench
python3 bench.py verify
python3 publish.py
python3 publish.py --out results/report
```

Open `results/report/FeedForge-Sparse.html` to change the baseline, examine all 18 matched trials, switch between workloads and inspect the replay assembly. `blocks.csv` contains process medians and flags. `comparisons.csv` has the three session ratios for every control. `profiles.csv` holds instruction counts and modeled branches. The [GitHub workflow](../../.github/workflows/itch-evidence.yml) rebuilds the report from the raw data without timing hosted runners.

To generate the experimental headers and run a new comparison, use a clean Linux x86-64 checkout with SSSE3, Git, GCC, Clang, C++23 libraries, sanitizer runtimes, GNU binutils and Valgrind with Callgrind. The build downloads pinned sources for [itch-book and fixed-decimal](../itch-comparison/sources.json) and [toml++](../itch-comparison/codegen.py). The [emitter patch](emitter.patch) applies inside a temporary copy. Choose three permitted logical CPUs and fresh output folders.

```sh
python3 bench.py build --work results/build --gcc g++ --clang clang++-19 --jobs 4
python3 bench.py collect --work results/build --out results/new --cpus 3 4 1
python3 publish.py --archive results/new/measurements.zip --out results/new-report
```

Inspect `results/build/headers/cursor/itch50_matches.hpp` or use `results/build/feedforgec-cursor` to generate another projection. Keep the experimental output separate from the release headers. The study compiler uses the original version and schema identifiers.
