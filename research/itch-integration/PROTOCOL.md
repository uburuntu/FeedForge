# Integration trial design

**Question.** Does a normal `feedforgec` build with `profile = "replay_checked"`
preserve the Clang matches gains from the experimental compiler? What happens
on GCC, on less selective projections and with a stateful callback?

## Before collection

Compare four builds per cell. Compile the same observer and input driver
with each adapter using `-std=c++23 -O3 -DNDEBUG -fno-lto -mssse3` on Linux
x86-64. C++23 is shared because the peer and observer use it. The generated
API is C++20. Each measured path uses the same flags, including SSSE3
availability. There is no CPU-specific tuning or profile-guided training.

- **Default** and **Replay** are two outputs of the same host compiler.
  Only the TOML profile changes. Require default bytes to match the archived
  switch after normalizing the generator version.
- **Research** uses the [Fused matches](../itch-dense/README.md) or
  [Table orders](../itch-comparison/dispatch/README.md) header from the
  [pinned manifest](../itch-dense/headers.json) with today's runtime.
- **itch-book** uses [the pinned peer and dependency](../itch-comparison/sources.json).
  The [API differences](../itch-comparison/README.md) still apply.

All streams are valid markerless synthetic fragments. Replay includes
framing, field selection, callbacks and completion checks. Use the archived
[reference hashes](../itch-sparse/references.json). Compare ordered field
bytes with those references before timing. Check observer words in every
process and monitor final state against the [activity oracle](../itch-latency/oracle.py).
The inputs are identical across paths within a cell.

| Projection | Input | Callback |
|---|---|---|
| Matches | December and August shuffled, 1,048,576 frames apiece | Common arithmetic |
| Matches | 0% and 100% selected, 131,072 frames apiece | Common arithmetic |
| Matches | Same 100% selected frames | [Varied arithmetic](../itch-dense/CONSUMER.md) |
| Matches | Same 100% selected frames | Common arithmetic plus [4 MiB per-locate state](../itch-latency/ACTIVITY.md) |
| Orders | December shuffled and grouped by type within 128-frame blocks, 1,048,576 frames apiece | Common arithmetic |

## Decisions fixed before the main run

1. Primary comparisons are Clang on each shuffled matches stream at 2.62%,
   2.63% and 100% selection with common arithmetic, against both Default and
   itch-book. Claim a consistent lead in a cell only if Replay uses ≤0.95×
   the baseline time in **each** session and wins ≥18 of 24 paired blocks.
2. For preservation against Default, require ≤1.05× time in each session
   on both orders workloads, zero selections and each alternative callback,
   for each compiler. Report misses individually. Apply the same tolerance
   to the Research comparison to assess the cost of integration.
3. All other comparisons are descriptive. The screens have no statistical
   confidence level. A miss precludes claiming preservation on that workload.
   No threshold for machine code size or compilation cost. Report both.

An optional `pilot` uses a different schedule and shorter clocks. It cannot
enter the main archive. Fix the code and benchmark inputs before `collect`.

## Timing and reduction

Three sessions run the same binaries. In the pilot, two reads of
`/proc/stat` on the pinned CPU differed by 270 stolen ticks in roughly five
seconds. Before **each** main session, busy-loop on every candidate guest CPU
for two one-second windows, with no decoder involved. Prefer the lowest
worst fraction of stolen ticks, breaking ties by the sum of both fractions
and then CPU number. Pin to that CPU for the entire session. A CPU may
repeat. Record all probe intervals and session tick deltas. The host can
reschedule the guest at any time.

Per cell and session, two independently permuted 4×4 Williams squares balance lanes
across positions and adjacent ordered pairs within blocks. Shuffle cells
within each block. Each observation starts a fresh process. The
[clock](../itch-comparison/timing.hpp) loads, aligns, touches and verifies
the fragment before calibration. Repeated full passes double to at least
6 ms. Keep one warm-up and five measured batches. File I/O, input integrity
checks between batches, state initialization and final digest are untimed.
Compute ns/input frame from the process median. Keep every observation,
including [quality warnings](../itch-comparison/analyze.py) for short,
dispersed or noisy samples.

Within a session, take the median log Replay/baseline ratio across matched
blocks and exponentiate. Give sessions equal weight by taking their median.
Show absolute times as medians of session medians. Ratios calculated from
these absolute times can differ from the paired estimates.

Thread CPU time brackets the wall clock in each batch. It is a diagnostic
for possible preemption and contention, never a correction for wall time.
Apply identical paired reductions. A warning or a disagreement between
clocks never removes a row or upgrades a missed wall-time screen.

Measure adapter compilation with `-c` and linked executable `.text` and
`.rodata` sizes. Compilation cost uses child user + system CPU time excluding
linking. Repeat the two ordinary observers three times per compiler and
path, rotating order in separate worker processes. Keep the final object for linking. Cache state and
concurrent VM activity limit precision. The results measure single-thread
throughput on a shared VM. They establish neither burst p99 nor live latency.
