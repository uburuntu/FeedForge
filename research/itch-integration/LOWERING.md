# From a projection to a replay loop

[Trial design](PROTOCOL.md) · [All comparisons](RESULTS.md) · [Instruction counts](PROFILES.md) · [Generated example](../../pipelines/matches.toml)

The [compiler](../../src/feedforgec/emit_cpp.cpp) compares resolved event fields
by position, logical type, width and decimal scale. It can share the selected
loads when at least two events in a partial projection have the same integer
layout, each selected message fits in 255 bytes, and at most two field
positions need tag-dependent offsets. These tests use the schema. There is
no special case for the letters E, C or P.

## What the tag tells us

For the [matches projection](../itch-comparison/narrow.toml) the first two
offsets are constant. The route for a selected tag carries the other two.
Offsets start at the first byte of the payload.

| Tag | Payload bytes | Stock locate | Timestamp | Shares | Match |
|---|---:|---:|---:|---:|---:|
| E | 31 | 1 | 5 | 19 | 23 |
| C | 36 | 1 | 5 | 19 | 23 |
| P | 44 | 1 | 5 | 20 | 36 |

Each [prefix iteration](../../include/feedforge/profile/replay_checked.hpp)
has at least 257 bytes available. The two-byte prefix must describe a
nonempty payload no longer than 255 bytes. Its length must equal the
route length for the tag. Only then may the decoder use these offsets.
The timestamp loads four bytes at offset 5 and two at offset 9.

After a skip, a smaller table checks consecutive unselected frames.
Selected tags have zero entries even when another message shares their
length. At any unsupported frame the original loop resumes at that frame's
prefix, with the previous counters preserved. The callback can stop replay
before the next frame is touched.

## Why the callback matters

These are virtual addresses in the **timed Linux executables**. Compiler
versions, binary hashes and input identities are in `measurements.zip`.
The same C++ dispatch can compile to conditional moves, branches or a call.

| Executable | What the compiler emitted in the fast loop |
|---|---|
| `clang-matches-replay` | Comparisons with E and C at `0x4074` and `0x4086`, conditional moves at `0x4082` and `0x408f`. The common arithmetic stays inline. |
| `clang-matches-research` | The experimental Fused implementation also uses conditional moves, at `0x4253` and `0x425b`. |
| `gcc-matches-replay` | Conditional jumps at `0x462b` and `0x4635` distinguish C and E. |
| `clang-varied-replay` | A call at `0x3e9c` enters the field visitor at `0x4360`. It branches by event at `0x43b7` and `0x43bc`. |
| `clang-activity-replay` | A call at `0x400c` enters the visitor at `0x4520`, with jumps at `0x4585` and `0x458a`. This callback also updates per-symbol state. |

In the [raw Callgrind archive](profiles.zip), the file
`clang-varied-replay-rate-10000.out` records 393,195 calls from `0x3e9c`
to `0x4360` across 393,216 input frames. That is one call per frame
except the last seven frames per pass, where the ordinary loop takes
over. The caller and callee together process the same bytes as before.
This count cannot tell us how many cycles the call costs.

For the uniform observer, the Clang replay function occupies 1,285 bytes
versus 1,354 for Default and 1,753 for Fused. These function sizes exclude
the lookup tables. Replay adds a 1,024-byte route table, a 256-byte skip
table and a 512-byte general length table before linker effects. See the
[linked section sizes](RESULTS.md#build-costs) for what the executable pays.

Inspect a rebuilt executable with GNU binutils from the build directory.
Addresses can move on another toolchain.

```sh
nm -SC --size-sort bin/clang-matches-replay | grep replay_binary_file
objdump -dC --no-show-raw-insn bin/clang-matches-replay | less
```

Static assembly identifies different control flow. It cannot establish a
branch-miss count, a cache miss or the fraction of elapsed time due to a call.
For a deployment decision, measure the actual callback on representative
message orderings and span sizes.
