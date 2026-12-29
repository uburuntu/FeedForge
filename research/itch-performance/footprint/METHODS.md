# What changes when the input no longer fits?

Each trial calls the generated C++23 `decode_one` on already delimited ITCH messages.
A [switch](../../itch-comparison/dispatch/README.md) and the 512-byte size table
decode **the same slots through the same indices**. Both validate skipped records.
A third loop, **touch**, reads just the payload length and tag, then adds them to
a checksum. It provides a reference for the cost of fetching these fields. Its
instruction mix and memory-level parallelism differ from the decoder. Subtracting
its time would give a misleading estimate of dispatch cost.

## Hold the logical stream fixed

A tile has 256 messages made from the repository's reviewed ITCH fixtures.
Seven (four E, two C and one P) emit events, a 2.734375% selection rate. The other
249 comprise 132 A, 45 D, 26 F, 23 X and 23 U. Each of six blocks uses a fresh,
deterministically shuffled tile and varied field values. The tile repeats exactly
at every size and in both layouts, so each block preserves tag history and wire
bytes. A 256-record period may make prediction easier than a nonrepeating stream.

A slot is 64-byte aligned and contains a length byte, the original payload and
padding. Every message fits within one 64-byte line. The horizontal axis counts
the **slot array alone**. A separate sequential vector holds one 32-bit physical
slot index per message, adding 6.25% to every footprint. For example, 32 MiB of
slots requires 2 MiB of indices. Instruction and other data footprints are extra.

- **Linear** walks slots in increasing address order.
- **Random** uses Fisher–Yates swaps driven by MT19937 with a deterministic
  seed per size and block. Messages are placed using the inverse layout so the
  consumer still receives exactly the linear stream. The index vector remains
  sequential. Consecutive loads can overlap, unlike a serial pointer chase.

Each trial allocates and fills both arrays and verifies all slot bytes before
and after sampling. The verifier checks permutation fingerprints across compilers.
Setup, file reads and those full-array comparisons are outside timing.

## Compare complete passes

One fresh process per compiler, layout, size and block tests all three paths on
the same allocation. Six blocks exercise each of the six path orders once per
configuration. The compiler, layout and size combinations are shuffled within
each block. Each path warms up with a quarter of the measured passes, rounded
down with a minimum of one full pass. It then records three steady-clock batches
of at least 524,288 frames each, always using an integer number of passes.

The [observer](scan.cpp) consumes the message tag, stock locate, timestamp, share
count and match number. A Python wire reader computes the expected order-sensitive
64-bit checksum and count. Every pass compares its result with this reference.
Both decoders compile in separate translation units with distinct namespaces,
without LTO. A compiler barrier at each pass also protects the touch loop. Separate
ASan/UBSan builds exercise all six small tiles before collection.

The estimate is the median of six block-level costs. Each cost uses the median
batch time divided by frames processed. Relative MAD measures block dispersion.
The paired ratio is the exponential of the median log table/switch ratio across
the same six blocks. All measurements remain in the estimate. Raw durations,
warmups, checksums and path orders are available for each trial.

## Interpretation

Working-set size and locality can change the availability of useful prefetch,
the number of outstanding loads, TLB behavior and cache pressure together.
Reported cache capacities are context only. A VM can move execution to different
physical resources, and this test measures neither cache residency nor hardware
misses. Results describe warmed, indexed throughput. Packed BinaryFILE replay
includes framing and different alignment, so use the original dispatch study for
that question.
