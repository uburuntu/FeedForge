# Dense matches experiment

## What would count as a win?

Choose **Fused** before collecting balanced trials. Short exploratory runs on this machine informed the choice, including the original sweep and sparse mixes. Discard those timings. Rebuild all controls and run one implementation across the full matrix. Do not choose a different variant per input.

The primary question is about Clang. Apply these screens to ratios of time per frame. Lower is better.

| Claim | Input | Control | Required result |
|---|---|---|---|
| Beat itch-book on the original dense test | `rate-10000` | itch-book | ≤0.95× in each session and ≥18 wins in 24 paired trials |
| Preserve sparse performance | December and August shuffled, separately | Run + SSSE3 | ≤1.05× in each session on both mixes |
| Retain the earlier sparse result | Same two shuffles | Sparse cursor | Same 1.05× limit |
| Keep the sparse lead | Same two shuffles | itch-book | Same 0.95× and 18 wins test on each mix |

Report the first two screens jointly and the last two as cross-checks. Repeat every comparison separately under GCC. Also report grouped historical and flat inputs, **all** density and phase controls, regressions and individual session ratios. The four [new 100% populations](POPULATIONS.md) test generalization separately. A claim across inputs requires every input named in the claim to pass. These are practical thresholds on one shared VM without an inferential confidence level.

## Intervention

- Compare the [released switch](../../src/feedforgec/emit_cpp.cpp), [groovg/itch-book](https://github.com/groovg/itch-book/tree/b502b002abf650760b79c010b3ae3a8f82896ae8), [sparse cursor](../itch-sparse/skip.inc), [Run and Run + SSSE3](../itch-adaptive/README.md) and three [experimental emitters](dense.inc). All eight use the previous harness, the same four projected values, tag and ordered observer. Keep validation and public callbacks. The peer can do different internal work, including decoding a wider message.
- All three new versions add the same checked prefix and run scanner before the size-table decoder. **Split** places fixed-offset scalar loads inside each event arm. **Shared** reads the four fields once before the typed switch with the portable profile. **Fused** uses the shared placement with fixed-size `memcpy` and endian conversion. All three split the six-byte timestamp into four and two bytes. Compare Fused with Split for placement and addressing, and with Shared for the load idiom. The optimizer can erase source differences. Comparing Fused with Run changes multiple things.
- Timing uses C++23 `-O3 -DNDEBUG -fno-lto -mssse3` for every adapter. Validate bytes, replay status, counts, ordered traces, sanitizer traces, allocation probes and observer words before timing. Use C++20 with ASan and UBSan for each new header's [boundaries](../itch-sparse/GUARDS.md), [transitions](../itch-adaptive/TRANSITION.md), [field tests](FIELDS.md), [sink overloads](sink.cpp), streaming transcript and [extra schema policies](../itch-sparse/policy.py). Verify unchanged all-selected output and unchanged orders versus the table control.

## Replication

1. Freeze the inputs, generated headers, dependencies and [measurement sources](dense.py). Use the 14 existing matches cases plus four new ones. See the [prior protocol](../itch-adaptive/PROTOCOL.md) for common controls and [changing streams](../itch-adaptive/REGIMES.md). All streams are synthetic and valid. The dated mixes use historical frequencies only.
2. Pin three sequential sessions to guest CPUs 3, 4 and 1. Use three new seeds and the [same eight-way Williams schedule](../itch-adaptive/design.py). In each session interleave 36 compiler/input cells in eight blocks, balancing every position and adjacent ordered pair within a cell. Do no profiling or building while timing.
3. Collect 6,912 fresh processes. Each checks the 64-byte aligned input, doubles passes until at least 6 ms, warms for one batch and measures five. The timer covers framing, checking, selected callbacks and the common observer, excluding loading, setup, calibration and comparisons of input buffers. This estimates single-threaded in-memory throughput. It cannot establish per-event latency.
4. Keep every process. Reduce batches to median ns per input frame, match processes in the same block and use `exp(median(log(candidate / control)))` per session. Take the median of those three ratios. Separately report the median of session median times. Dividing the absolute times can give a different answer. As before, flag any process with a batch ≤3 ms, relative MAD >5% or p95 minus p05 >20% of median.
5. Diagnose afterwards with disassembly and Callgrind instruction and branch simulation on the **same binaries**. Simulator results describe a model. Do not use simulator wall time or equate its predicted misses to hardware measurements.
