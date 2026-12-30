# Can a build choose when to inline the visitor?

[Protocol](PROTOCOL.md) · [26 comparisons](RESULTS.md) · [Raw records and symbols](measurements.zip) · [Additional consumers](HOLDOUT.md) · [CMake recipe](../../docs/adoption.md#choosing-a-replay-visitor)

**For these six compiled consumers, yes.** The [previous experiment](../itch-callbacks/README.md)
removed an extra call on two Clang workloads. Forcing inlining also changed
the uniform code, which missed its timing target on four inputs. We wanted
to keep exactly the old machine code wherever the compiler already did the job.

![Adaptive time relative to v1.1 and itch-book for every compiler, callback and input](visitor.svg)

## Results

The [prespecified screens](PROTOCOL.md) separate two questions. We
reproduced every intended binary. The timing evidence was mixed.

| Fully selected Clang callback | Adaptive / v1.1 | Wins | Adaptive / itch-book | Wins |
|---|---:|---:|---:|---:|
| Uniform | 1.011× | 13/24 | 0.531× | 24/24 |
| Varied arithmetic | 0.800× | 21/24 | 0.863× | 17/24 |
| Stateful activity | 0.676× | 19/24 | 0.785× | 19/24 |

Lower is better. For a lead we required at least 18 faster pairs and
a ratio ≤0.95× in **every** session. Varied passed against v1.1 and
fell one win short against itch-book. Activity passed against itch-book.
Against v1.1 it measured 0.640×, **1.065×**, 0.676×. Neither callback
passed both tests. The thread CPU and lower-quantile comparisons point
in the same direction as the medians.

**Uniform code was identical to v1.1.** Six of eight uniform comparisons
nevertheless exceeded 1.05× v1.1 in at least one session. All eight passed
the lead screen against itch-book. Across all 26 cells, 44 of the 78
session comparisons of byte-identical programs differed by more than 5%
in either direction. The median absolute deviation from parity was 6.2%.
The shared EPYC 9V74 VM recorded 36–38% stolen ticks and flagged 2,479
of 2,496 processes. We kept them all. This host cannot resolve a 5%
uniform timing guarantee.

**Workload matters.** Across the 26 cases adaptive had a lower median
than itch-book in all 26 and met the lead screen in 23. The misses were
Clang varied on the original dense stream and Clang activity with both
hot and wide keys. On sparse Clang callbacks the v1.1 ratios were
0.945–0.998×. With only about 2.6% of frames selected, eliminating a
visitor call has fewer opportunities to pay off. Both larger callbacks
cleared both comparisons on the trade-heavy Clang shuffle. GCC showed
no need to change the ordinary build on this evidence.

## What the build can observe

The same pipeline, tape, compiler and flags can generate a different loop
when the sink changes. A runtime monitor that counts matches sees 100%
selection in all three dense cases. The optimized consumer object exposes
a more useful distinction.

1. Compile the **ordinary** header with the consumer's normal optimizations.
2. Ask [`feedforgec`](../../src/feedforgec/visitor_symbols.hpp) to inspect
   the GNU `nm` report. Look for one replay instantiation, its route table
   and its generated visitor's out-of-line call operator. Require all three
   to name the same instantiation in the pipeline namespace.
3. If they match, regenerate with the same code as `--inline-visitor`.
   Otherwise keep the ordinary header. Link only the final build. Neither
   choice adds a runtime branch or touches the checked tail.

| Consumer | Clang 19.1.7 | GCC 14.2 |
|---|---|---|
| Uniform arithmetic | Ordinary | Ordinary |
| Event-specific arithmetic | Force inline | Ordinary |
| Persistent activity by stock locate | Force inline | Ordinary |

These labels describe the results. The selector never sees the workload
labels, compiler brand or timing data. Each of the 24 independently linked
executables reproduced a [previous hash](../itch-callbacks/measurements.zip).
We also compared the entire adaptive executable directly with the selected
control in each build. This includes the harness and callback.

The [instruction profiles](../itch-callbacks/PROFILES.md) therefore apply
to the same Clang binaries. On the dense tape the varied loop went from
87.67 to 59 instructions per frame. Activity went from 105.50 to 71.
Both lost a call per selected prefix frame. Linked `.text` shrank by
224 and 272 bytes respectively, even as the individual replay functions
grew. The ordinary uniform loop already had no visitor calls.

## Trade-offs

- **Build cost.** The probe adds a full compilation of the replay
  translation unit. Here that consumed 5.1–7.4 CPU seconds per consumer
  in a single build. The [cost table](RESULTS.md#build-decisions) excludes
  linking. Once the right policy is stable, pin it explicitly to skip
  the extra build. Recheck it when changing tools, flags or callback code.
- **Why two passes?** In preliminary Clang 19 builds a `hot` annotation
  left both larger visitors out of line. A call-site `always_inline`
  changed the uniform binary too. Raising the optimizer's global inlining
  threshold to 450 changed every binary and grew code outside the visitor.
  We used neither compiler-private flags nor thresholds in the product.
- **Limits of symbols.** A retained definition cannot prove that a hot
  call reaches it, or that inlining makes a program faster. Symbol names
  can vary with demanglers and standard libraries. One generated namespace
  gets one final definition across translation units. The
  [extra consumers](HOLDOUT.md) test user callbacks marked `noinline`
  and multiple instantiations. A new Clang per-locate statistics sink
  selected inline and shrank object text from 1,826 to 1,715 bytes.
  Combining it with a second sink kept ordinary generation. Forcing the
  visitor left all three `noinline` sink functions present on both compilers.
  These are compile checks only.
- **Portability.** The automated CMake probe targets native Linux ELF64,
  GNU `nm` and optimized single-config builds without LTO. On other
  toolchains compare the ordinary and forced headers directly. macOS and
  Apple silicon remain unmeasured here.

## Reproduce

From the root of v1.2.0, Python 3.11+ can audit the archived decisions,
hashes, process schedule, independent observer outputs, results and chart
without compiling or fetching anything.

```sh
cd research/itch-visitor
python3 -m unittest -q
python3 analyze_visitor.py
```

To rerun only the decision step, build `feedforgec` and replay the six
complete archived reports. This works without `nm` on the verification host.

```sh
# From the repository root
cmake --preset release
cmake --build --preset release --target feedforgec --parallel 3
cd research/itch-visitor
compiler=../../build/release/src/feedforgec/feedforgec
python3 analyze_visitor.py --compiler "$compiler"
```

For a fresh collection first follow the [v1.1 build instructions](../itch-integration/README.md#reproduce)
in a separate checkout at its measured revision. Set `BASE` to the absolute
path of that study's `results/build` directory. This study reuses the
hash-checked inputs and dependency trees, recompiling all controls. Binary
identity requires the recorded Linux x86-64 toolchain and linker, including
libstdc++, GNU binutils 2.44 and SSSE3. Use a clean v1.2.0 checkout, new
output directories and permitted CPU IDs. From the same directory run

```sh
python3 build_visitor.py --base "$BASE" --compiler "$compiler" --work results/build
python3 trial.py --work results/build --out results/run --cpus 0 1 2 3 4
python3 analyze_visitor.py --archive results/run/measurements.zip --out results/report
python3 holdout.py --compiler "$compiler" --work results/extra > results/extra.md
```

Every cell uses the same [adapter and callback contracts](../itch-callbacks/PROTOCOL.md)
as the earlier study. Results describe full in-memory scans of valid,
synthetic BinaryFILE fragments. They include framing, projection, skips
and observer work. They exclude file I/O. See the [adapter notes](../itch-comparison/README.md)
for differences in malformed-input behavior.
