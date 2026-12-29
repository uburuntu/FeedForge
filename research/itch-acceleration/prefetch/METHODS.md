# How far ahead should the decoder prefetch?

An indexed decoder can know the address of a later message before it finishes
the current one. A hint issued too late may be useless. One issued too soon can
compete for cache capacity or outstanding requests. The same distance in slots
also represents a different time window for a fast decoder and a slow one.

## One allocation, eight paths per decoder

The [C++ kernels](variants.cpp) reuse the [footprint scan](../../itch-performance/footprint/scan.cpp)
and its observer with two generated ITCH decoders. Each decoder has its own
baseline. Compare each row to that decoder on the same block, compiler,
layout and footprint.

| Path | Operation before decoding the current slot |
|---|---|
| `none` | Original generated decoder loop |
| `addr16` | Read the index 16 slots ahead and compute its address, consumed by empty inline assembly |
| `t0_1`, `t0_4`, `t0_16`, `t0_32`, `t0_64` | Read-prefetch the future slot with locality 3 at the stated distance |
| `nta_16` | Read-prefetch 16 slots ahead with locality 0 |

The address control keeps the extra bounds test, index read and address
calculation. It gives context for the cost of looking ahead. Register pressure
and scheduling can change, so differences between paths need not equal the
cost of an individual instruction. Distance counts **logical messages**. Under
permutation the next slot need not be adjacent in memory. Every hint is guarded
by a remaining-length check. The loop issues no hints beyond a pass boundary.

The collector disassembles the linked GCC and Clang executables using GNU
`objdump`. The [verifier](experiment.py) checks that the expected `prefetcht0`
or `prefetchnta` sites appear and that neither control contains a prefetch
instruction. The ZIP includes the scan bodies. A static instruction establishes
neither a successful fill nor a specific cache destination.

## Stable input and balanced order

Use the [prior footprint design](../../itch-performance/footprint/METHODS.md)
with 16 KiB, 1 MiB, 16 MiB and 128 MiB of 64-byte slots. The additional
sequential 32-bit index vector adds 6.25%. In the permuted layout only physical
placement changes. Each 256-message tile emits seven E/C/P events. All six
original tiles and their layout seeds are reused for the first six blocks.
Blocks seven and eight repeat tiles one and two with fresh permutation seeds.
Repeating a small tag pattern can train the branch predictor.

Each fresh process shares one layout between all 16 paths. The stock switch
and size-table groups each go first in four blocks. Within each decoder,
an eight-row Williams design puts every path in every position once and every
ordered pair of distinct paths next to each other once. The [schedule](experiment.py)
shuffles the 16 compiler, layout and size combinations per block. There are
128 processes, 2,048 path observations and 256 estimates.

All scans check the original bytes before and after the trial and compare each
pass with an independent Python field checksum and event count. ASan/UBSan
builds also exercise every path on all six tiles at 16 KiB. The timed binaries
use C++23, `-O3 -DNDEBUG -fno-lto` and separate translation units per decoder.
The timer covers the indexed scan, observer and pass-result checks. It excludes
allocation, initialization, byte comparisons and reporting. No file framing or
network input is timed.

## Estimation and limitations

Warm each path for one quarter of a measured batch, at least one whole pass.
For the three smaller sizes, take the median of three 524,288-frame batches.
At 128 MiB use one complete 2,097,152-frame pass per block after a separate
full warmup pass. This bounds runtime and leaves large scans more exposed to
interruptions. Keep all eight block observations.

Report median ns/frame, relative median absolute deviation and the exponential
of the median log time ratio to `none`. A win means strictly lower time within
the paired block. Do not divide displayed medians to reconstruct the ratio.
Multiple distances on a shared VM make the minimum especially vulnerable to
selection bias. Compare neighboring distances and paired counts before choosing
a candidate for replication. No hardware event counts or per-message latency
estimates are inferred from these throughput results.
