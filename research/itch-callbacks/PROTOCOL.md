# Callback experiment design

Can a change to `feedforgec` recover the cost of out-of-line callbacks on
Clang 19 without giving back the sparse and dense matches gains? Keep the
[v1.1 harness](../itch-integration/PROTOCOL.md) and its valid, synthetic
BinaryFILE fragments. Compare **fresh** observations within each block.

## Decisions before collection

- **Inline** is the compiler candidate. Force the generated visitor into the
  checked prefix loop, leaving the sink itself and the checked tail alone.
- **Reorder** also switches the implicit case from P to E in the already
  validated C/E/P switch. This exploratory header edit uses the pilot's
  knowledge of the input mix. It cannot substitute for Inline in the tests
  below. There is no hot-tag assumption in the compiler.
- **v1.1** uses the original `replay_checked` profile. **itch-book** uses the
  same public adapter as v1.1. Require both sets of linked controls to match
  the [published hashes](../itch-integration/measurements.zip) and all four
  paths to match independently computed, ordered event traces.
- The Clang primary cases are event-specific arithmetic and persistent
  activity updates on the original 100% selected stream. Call a lead over
  a control only for **≤0.95× wall time in every session and ≥18/24 faster
  pairs**. Require this separately against v1.1 and itch-book. Preservation
  requires **≤1.05× v1.1 in every session** on each compiler for each
  uniform input (0%, 2.62%, 2.63%, 100%). No pooling across cases.
- GCC callback comparisons, changes of input distribution, Reorder,
  identical-binary pairs, lower quantiles and thread CPU clocks are
  diagnostic. They cannot rescue a missed primary comparison. No
  statistical confidence level attaches to these descriptive tests.

## Challenges and controls

Both compilers also see a fresh shuffle with the counts of E and P
exchanged. Frames and selection rate stay fixed. Total bytes and field
values can change, so compare only within an input. For Clang activity
also replace only stock locates in the original dense tape with the same
pseudorandom sequence masked to 7 or 16 bits. The 65,536-row table is
allocated in all cases. Distinct rows touched need not fill it.

The pilot tried inlining, dispatch order, immediate offsets versus shared
loads, branch hints and dispatch by size. Its short trials informed the
candidates and timing design. They never enter these results.

## Collection and reduction

Use three sessions with a [load-based vCPU probe](../itch-integration/study.py)
before each. Within each session use two independently permuted four-way
Williams squares per cell. Rotate the cell order in each block. Launch
fresh pinned processes. After each block run an additional pair of the
same Clang v1.1 binary for each original dense observer to expose noise.

Every measured batch is one full replay. Use a 1 ns calibration target to
force one pass in the unchanged harness, one warm-up and 15 measured
batches. This keeps the number of passes, callback state and input scans
identical even when calibration hits a scheduling pause. Verify the
activity digest after exactly 18 passes including the initial reference.
Input checks, state initialization, digest and I/O remain outside timing.
Flag any batch ≤100 µs, MAD/median >5% or p95–p05 spread >20%. Keep all
observations. Record clock, guest steal and cgroup throttling diagnostics.

Compare process medians within blocks. Each session ratio is the exponential
of the median paired log ratio. Summarize by the median of the three session
ratios. Show the third-smallest of 15 samples as an additional lower-tail
diagnostic. These are whole-stream throughput measurements on one shared
machine. They cannot establish per-event latency.
