# Can the decoder usefully work ahead?

Run a single exploratory collection on one permitted Linux x86-64 logical CPU. Build first. Pin the parent and all children. Keep source hashes, Git revision, build identities, compiler versions, guest topology, resource snapshots, raw timings and assembly evidence. Compare like work within each compiler. Keep the production generator and runtime unchanged.

## Three independent measurements

| Input at the timer boundary | Question | Primary control |
|---|---|---|
| [Mixed BinaryFILE fragment](packed/METHODS.md) | Does a shuffle save work on selected records? Does reading 512 bytes ahead help? | Size table, then the same table with scalar 2+4 timestamp |
| [Contiguous E payloads](batch/METHODS.md) | Can two records share a vector profitably after paying for lane assembly and output stores? | Specialized scalar with identical output |
| [Indexed 64-byte slots](prefetch/METHODS.md) | Is there enough lead time to cover an irregular read? | Same decoder without a hint, with an extra address-only control at 16 slots |

Use GCC and Clang, C++23, `-O3 -DNDEBUG -fno-lto` and identical target flags within each replay comparison. For batch decoding, enable the additional instructions on just the relevant functions. Keep memory, batch and replay results separate. These are throughput experiments. No arrival process, I/O, trade processing or queueing is measured.

## Ten paths on the same wire bytes

Use the original [peer pins](../itch-comparison/sources.json), adapters and [reference projections](../itch-comparison/reference.py) with newly generated FeedForge headers. Apply `-mssse3` to **all ten** packed paths, including the five FeedForge research builds, shipped switch and four external APIs. Compilers may use those instructions in any path. Run both the eight-tag orders projection and three-tag E/C/P matches projection on both [historical frequency mixes](../itch-comparison/mixes.json), shuffled and grouped within blocks of 128. These are synthetic records with previously studied distributions. Use shuffled December as the lead comparison for both compilers and projections. Show the other cells alongside it in the full results.

- Check seven inputs including three coverage fixtures against [pinned digests](packed/references.json). Compare the ordered field byte stream against the independent reference in optimized and ASan/UBSan builds. Probe C++ allocation during replay separately. Test the timed executable's four-word observer. JumpCodeFrog rejects the extra `O` on the 23-tag probe, as expected. The timing streams omit that tag.
- Use the original [steady-clock driver](../itch-comparison/timing.hpp). Each process preloads a 64-byte-aligned copy, verifies one pass, then doubles the number of whole passes until a batch reaches 5 ms. Run one warmup and retain three batches. Include framing, field conversion, callbacks, the common observer and per-pass checks. Exclude file I/O, allocation, pre-touch and between-batch byte comparisons.
- Interleave 16 compiler × projection × input combinations in random order within each of ten blocks. In each combination use a separately relabeled Williams design. Each path appears in each position once and follows every other path once within the ten blocks. Start a new process for each path. Keep all 1,600 observations. Flag any process with a sample ≤2.5 ms, relative MAD over 5% or interpolated p95–p05 span over 20% of its median. Flags describe unstable batches, never per-event tails.
- Compare `simd/table`, `simd/split`, `hint/table` and `both/simd`. Compare the public switch and the experimental paths with `itch-book` as the closest external API. Publish every external path, including both itchcpp APIs. This measures the exposed API and adapter, including inlining and validation choices on common valid input. A path that accepts more malformed input has a different contract.

## Interpretation

Take the median batch cost per input unit in each trial and the median across trials. Report paired cost as `exp(median(log(candidate / control)))`, the relative median absolute deviation, and the count of strictly faster pairs. The batch and indexed designs use eight blocks each. Compare T0 at distance 16 with both address-only and NTA at 16, and inspect adjacent distances and linear access before drawing conclusions. Include losses. Never pool working sets, divide unrelated medians or splice in faster runs. A failed check invalidates a collection.

The same virtual machine, compiler families and synthetic populations recur across the research series. These are correlated comparisons. Inspect consistency across workload changes. Small rankings, individual minima across distances and causal cache explanations need independent replication on dedicated hardware. No optimization promotion or release threshold is implied.
