# Dispatch pilot · protocol 1

The primary question is whether replacing the **second** switch with a size table reduces replay time when FeedForge emits few events. Test both GCC and Clang. Keep all alternatives, rates, orders and both broader controls, including losses. The [six-path protocol](../PROTOCOL.md) and [internal release benchmark](../../../docs/benchmarking.md) remain separate. No result here qualifies a shipping change.

## Treatments

- `switch` is the original generator. Its order header must reproduce the checked-in bytes.
- `table` keeps selected cases first, then reads the size from a 512-byte array indexed by unsigned tag. A zero entry means unknown.
- `unified` first loads a 32-bit route from a 1,024-byte array. The low half gives the exact wire length. The upper half selects the typed handler, with zero for a known skip. An entirely zero route is unknown.
- `hot` handles Add (`A`) and Delete (`D`) before the remaining cases. Both tags are selected in the order projection and skipped in the match projection. The same exact size checks apply.
- `nojt` compiles the original header with `-fno-jump-tables`. This diagnostic can affect other switches and code layout too.

Build with both compilers on Linux x86-64 using the same libstdc++, `-std=c++23 -O3 -DNDEBUG -fno-lto` and no architecture-specific tuning. Generate headers once and share them across both toolchains. Inspect the resulting ELF files. If treatments produce identical binaries, keep both positions as a noise check.

## Inputs and checks

For each of nine selection rates (0, 1, 2.62, 10, 25, 50, 75, 98.41 and 100 percent), use **131,072 frames and 4,718,592 bytes**. Always select executions and non-cross trades (E/C/P). The sink consumes type, stock locate, 48-bit timestamp, shares and match number. Vary the frequency of selected tags while keeping the projection fixed. The target E:C:P mixture is 4:1:1. The skipped A:D:F:I:U:X mixture is 6:2:2:1:1:1. Integer corrections preserve exactly 34 payload bytes per frame on average in each nonempty group. [Source and seed](inputs.py).

Pair one shuffled stream with a stable tag sort of each successive 128-frame block. Preserve the records. The two orders differ in adjacency and alignment. The sweep controls aggregate traffic, but per-tag widths and loads vary. A 100% pass still decodes only the projected fields. These are artificial mixes.

Separately, replay the two [frozen 2019 frequency profiles](../mixes.json), shuffled, through **both** the narrow and eight-event order projections. Each contains 1,048,576 synthetic frames. Their tag frequencies, data sizes and field costs differ from the sweep. No input reconstructs the original trading session.

Before timing, compare all 256 tags × lengths 0–64 × two sink decisions against a Python oracle. Verify the ordered ASan/UBSan trace, check replaceable global C++ allocation calls in a separate build and compare the timed executable's digest and counts to [an independent reader](../reference.py). This does not cover every possible payload, flow sequence or allocator.

## Sampling

Each compiler and workload receives a ten-row Williams design for five treatments. Each lane occupies each position twice and every distinct directed neighbor pair occurs twice. Use deterministic shuffled labels and rows, then shuffle the order of the 44 compiler/workload combinations in each round. Run sequentially on one available logical CPU. Keep all 2,200 fresh processes. [Schedule and analysis](study.py).

The existing [timer](../timing.hpp) measures repeated replay in preloaded memory including framing, error and count checks and an order-sensitive observer. It excludes file reads, setup, compilation and full buffer comparisons. Double passes until calibration reaches 6 ms. Use two warmups and five measured batches. Divide each process median by passes × input frames. Report median process cost and the exponentiated median of the ten paired log time ratios to `switch`. Retain all batch flags from [the parent analysis](../analyze.py), with a 3 ms floor. No outlier deletion, significance claims or single-message latency estimates. A virtual CPU does not guarantee a dedicated physical core.

## Mechanism

Use [GNU binutils](inspect_code.py) for static sites, symbol extents and whole-section sizes. Use [Callgrind](simulate.py) separately on the December controls and both orders at 2.62% and 50%. Check identical executable and input hashes. Count three whole calls to `replay_binary_file`. Model a 32 KiB, 8-way first-level instruction and data cache and an 8 MiB, 16-way last-level cache, all with 64-byte lines. Simulated predictor and cache results cannot establish physical misses, cycles or stalls. Collect hardware counters separately on a capable host.
