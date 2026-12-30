# When the callback costs more than dispatch

[Paired timings](RESULTS.md) · [Linked code](PROFILES.md) · [Sparse callbacks](SPARSE.md) · [Protocol](PROTOCOL.md) · [Raw observations](measurements.zip)

**Clang beat itch-book on both larger callbacks. The same change missed
the uniform replay target on four of eight inputs across two compilers.**
We made visitor inlining an explicit generation option. Omit it to keep
the v1.1 output. The decision is per generated pipeline, with no runtime
test for which sink or message distribution is in use.

![Inline versus v1.1 and itch-book for seven Clang callback and input combinations](figures/callbacks.svg)

Each dot shows the median of three session ratios. The lines span the
session results. The study measures complete in-memory scans of synthetic
ITCH fragments, including framing, selected fields and callbacks. It
cannot establish per-event latency. The [adapter contracts](../itch-comparison/README.md)
explain differences between the APIs on invalid data.

## What changed

In [v1.1](../itch-integration/README.md), the shared replay prefix is
inlined but its generated visitor can be a separate call. The new
[emitter](../../src/feedforgec/emit_cpp.cpp) can put `FEEDFORGE_FORCE_INLINE`
on that small function object. The typed sink is still ordinary consumer
code. No fields, branches, validation or observer work were removed at the
source level. A successful inline gives the optimizer visibility into both
the loop and the work done per tag.

The [instruction profiles](PROFILES.md) follow the exact timed Clang
binaries. Across three passes totaling 393,216 frames, v1.1 executed 393,195 calls
for each larger observer. The checked tail accounts for the remaining
seven frames per pass. Inline executed zero calls in either replay loop.

| Fully selected callback | Instructions per frame, v1.1 → Inline | Inline / v1.1 | Inline / itch-book | Wins vs itch-book |
|---|---:|---:|---:|---:|
| Event-specific arithmetic | 87.67 → 59.00 | 0.693× | 0.879× | 19/24 |
| Activity by stock locate | 105.50 → 71.00 | 0.635× | 0.843× | 21/24 |
| Same arithmetic for all tags | 69.00 → 64.00 | 0.930× | 0.475× | 24/24 |

The varied and activity replay functions grew by 89 and 134 bytes,
respectively. The entire executable text sections **shrank** by 224 and
272 bytes once the separate functions disappeared. Predicted conditional
miss counts barely moved. That combination supports an inlining explanation.
Instruction counts cannot isolate how many cycles the call itself cost.

## Does it transfer?

- **Tag order.** The original 131,072 frames contain 87,384 executions,
  21,841 priced executions and 21,847 trades. Leaving E as the implicit
  case instead of P lowered modeled misses from 567 to 389 per thousand
  frames. Reorder took 0.947× Inline time for varied arithmetic. On the
  trade-heavy shuffle it took 1.105×. We kept the original switch order.
- **Locality.** The activity table occupies 4 MiB. Only 8,000 rows
  (500 KiB) are touched in the original tape. Restricting the locates to
  128 rows or spreading them over 56,621 rows gave 0.860× and 0.823×
  itch-book time. The independent [oracle](../itch-latency/oracle.py)
  checks all 65,536 rows after the same 18 scans for each process.
- **Compiler.** On GCC 14, the varied and stateful ratios against v1.1
  were 0.951× and 1.007×. Both beat itch-book, but GCC already handled
  these callbacks well. There is little evidence for changing an existing
  GCC pipeline.
- **Selection.** Both sparse Clang uniform cases missed the 5% session
  limit against v1.1, as did GCC December and GCC 100%. Dense uniform
  Clang did improve.

## What happens when the larger callbacks run sparsely?

The [324-process follow-up](SPARSE.md) kept the Clang binaries and both
million-frame sparse inputs. Across the two inputs, Inline beat itch-book
in 34/36 varied pairs and 36/36 activity pairs. Against v1.1, activity
took 0.895× and 0.920× as long. Varied arithmetic took 0.838× and 0.886×,
but one December session reached 1.143×. Uniform August was slower than
v1.1 in all three follow-up sessions. This supports trying Inline for
stateful pipelines even when selection changes. It cannot establish a
blanket no-regression claim.

## How much to trust the numbers

All four primary comparisons passed the [predeclared screen](PROTOCOL.md).
The controls were rerun in each block, using the exact v1.1 and itch-book
binary hashes. All four paths agreed on the ordered selected fields.
Every process checked the appropriate observer and activity state.

**1,852 of 1,872 processes had timing warnings.** The VM reported
35.1–37.4% stolen ticks with no measured cgroup throttling. Two runs of
the same varied binary differed by 9.2% in one session. Even the direction
of the December uniform comparison changed between sessions. We retained
every run and every miss. Treat the ratios as host-specific estimates.
The [clock diagnostics](RESULTS.md#inline-diagnostics) give the same
direction for the two primary observers.

## Try it

From a checkout containing the new [CLI option](../../docs/compiler-cli.md#inlining-the-shared-visitor),
build the compiler, then generate the matches example.

```sh
cmake --preset release
cmake --build --preset release --target feedforgec
build/release/src/feedforgec/feedforgec compile \
  --schema schemas/nasdaq/totalview_itch_5_0.toml \
  --pipeline pipelines/matches.toml --inline-visitor --output build/matches.hpp
```

Try the flag with your sink, especially where disassembly shows a separate
per-frame visitor. Compare separate builds of the same pipeline. The profile
stays `replay_checked.v1` and the checked short tail, `decode_one` and chunked
replay remain unchanged. A projection without a shared prefix rejects the
flag. CMake users can pass `INLINE_VISITOR` to `feedforge_generate`.

## Verify or reproduce

Check all published records offline with Python 3.11+ from the repository root.

```sh
cd research/itch-callbacks
python3 -m unittest -q
python3 compare.py
python3 sparse.py
python3 profile_loops.py verify
python3 figure.py
```

For the following **historical** build and recheck commands, use
[68be392](https://github.com/uburuntu/FeedForge/tree/68be392de1ecb88f9a6abf43682fe9c61cb721b2).
The [v1.2 study](../itch-visitor/README.md) rechecks these linked binaries
with the updated version strings.

The measured compiler enabled Inline unconditionally for eligible
projections. The final compiler reproduces the two measured headers
with the option off and on. We also matched all twelve linked FeedForge
binaries. This check requires the recorded compilers and link environment.
From the repository root after building the compiler, run

```sh
python3 research/itch-callbacks/recheck.py --compiler build/release/src/feedforgec/feedforgec
```

For a fresh run on Linux x86-64, first reproduce the [v1.1 build](../itch-integration/README.md#reproduce)
at its measured revision and retain `results/build`. The build script
pins those binary hashes, including the itch-book adapter. Use the same
Clang 19.1.7 and GCC 14.2 toolchains, dependencies and linker. Set
`BASE` to the absolute path of that directory. The script symlinks its
inputs and dependencies into the new working directory.

Use a separate clean checkout for the measured emitter. Choose permitted
CPU IDs. Run the profilers only after the native measurements finish.

```sh
# At the publication checkout root
PUBLISHED="$PWD/research/itch-callbacks"
git worktree add --detach ../ff-callbacks d8b616e0c0bb933f054e74540193ae780687e305
cd ../ff-callbacks
cmake --preset release
cmake --build --preset release --target feedforgec
cd research/itch-callbacks
python3 build.py --work results/build --base "$BASE" \
  --compiler ../../build/release/src/feedforgec/feedforgec
python3 collect.py --work results/build --out results/run --cpus 0 1 2 3 4
for script in compare sparse profile_loops figure; do cp "$PUBLISHED/$script.py" .; done
cp results/run/measurements.zip .
python3 sparse.py --work results/build --out results/sparse --cpus 0 1 2 3 4
cp results/sparse/sparse.zip .
python3 profile_loops.py collect --work results/build --out results/profiles
python3 compare.py --write
python3 sparse.py --write
python3 figure.py --write
```
