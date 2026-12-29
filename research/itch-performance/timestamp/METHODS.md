# Six bytes, two scales

A TotalView-ITCH timestamp is a 48-bit big-endian integer at payload offset 5. The [portable reader](../../../include/feedforge/wire/load_big_endian.hpp) folds six bytes into a 64-bit value. Can we reduce the cost of that operation and still see a difference once framing, validation and the order observer run?

## Keep all reads inside the field

| [Reader](readers.hpp) | Byte ranges, inclusive | Combination after conversion to host order |
|---|---|---|
| Stock | 0 through 5 in sequence | Shift left eight and OR each byte |
| 4+2 | 0–3 and 4–5 | Shift the first word left 16 and OR |
| 2+4 | 0–1 and 2–5 | Shift the first word left 32 and OR |
| Overlap | 0–3 and 2–5 | Shift the first word left 16 and OR |

The overlap repeats the same two bytes in bits 16–31, so OR preserves their value. Each candidate copies into local unsigned integers with fixed-size `memcpy`, uses `std::byteswap` on little-endian hosts and widens before shifting. No alignment or padding contract changes. A single eight-byte load would need two additional readable bytes.

[Bounds tests](bounds.cpp) use an exact six-byte allocation under ASan and UBSan, walking ones and zeros, both extremes and 65,536 deterministic random values. The random values also exercise every offset modulo 64. The timed executables must match the independent observer on every applicable input before collection.

## What each measurement includes

**Field loop.** [The probe](probe.cpp) reads 256 values at a 64-byte stride from a 64-byte-aligned 16,448-byte buffer. Every placement stores the same sequence and has the same expected sum. Optimize normally at `-O3`. Inspect `timestamp_walk` for the executed loop and `timestamp_once` for an isolated function compiled into the same binary. The measured cost includes accumulation and amortized loop and harness work.

Offsets 0, 1, 56 and 58 keep the field inside one line. Offsets 59 through 63 cross a 64-byte boundary. **A split field need not cause a split load.** At offset 60 the four-byte part of 4+2 ends exactly at the boundary. At offset 62 the two-byte part of 2+4 does the same. The 64-byte stride can also encounter page boundaries. This is an alignment sensitivity check on a small repeatedly scanned buffer.

**Order replay.** The original [generated header](../../../generated/include/feedforge/generated/nasdaq/itch50_order_events.hpp) is compiled unchanged for stock. Each alternative changes only the decoder profile alias in a temporary copy. The profile delegates all widths except six to the stock reader. The [order receiver](../../itch-comparison/feedforge.cpp) consumes every projected field. The [independent Python reader](../../itch-comparison/reference.py) checks counts and four rolling digest words.

Each pass reads 131,072 synthetic frames at December 30, 2019 [tag frequencies](../../itch-comparison/mixes.json), covering 4,024,379 bytes and 128,983 emitted events. The grouped arrangement sorts each shuffled 128-frame block by tag. It preserves record contents while changing adjacency and possibly alignment. The denominator is all input frames.

## Pair the observations

[The schedule](experiment.py) uses two independently relabeled four-row Williams squares per compiler and input. Each reader occupies each position twice and follows each other reader twice. A fixed seed shuffles workload order within each round. The total is 704 fresh processes across 11 inputs, two compilers, four readers and eight rounds.

The [shared timer](../../itch-comparison/timing.hpp) doubles the pass count to reach 2.5 ms, warms up twice and records five batches. Divide the process median by passes and frame count. Compare within a block using candidate time divided by stock time. Aggregate with the exponential of the median of eight log ratios. Count a flagged process once if any measured batch is at most 1.25 ms, the relative median absolute deviation exceeds 5% or the interpolated p95–p05 range exceeds 20% of the median. All observations remain.

## Inspect the actual binary

Each compiler emits a separate assembly listing per treatment and workload type. The probe and order builds use the same optimization flags. In the Linux pilot both stock field loops issue six byte loads. GCC 14.2 instead uses a four-byte load and two byte loads in the generated order path. Clang 19.1.7 retains six byte loads there and unrolls the candidate field loops twofold. Code size and instruction scheduling can change alongside the load strategy.

| ELF replay symbol, bytes | Stock | 4+2 | 2+4 | Overlap |
|---|---:|---:|---:|---:|
| GCC 14.2 | 2,507 | 2,531 | 2,531 | 2,483 |
| Clang 19.1.7 | 3,645 | 2,219 | 2,235 | 2,123 |

Read the second hexadecimal column from `nm -S <binary> | grep replay_binary_file` on the matching order build. These sizes include the whole replay function. The field loop cannot establish the time saved inside a decoder. Neither measurement isolates hardware stalls or predicts single-message latency.
