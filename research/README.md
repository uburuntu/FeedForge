# ITCH decoder experiments

[FeedForge](../README.md) ships a checked C++20 decoder. These studies test
the released profiles and experimental alternatives on synthetic, in-memory inputs. Compare paths **within** a
study. The callback, host, compiler and unit of measurement vary across studies.

| Question | Start here |
|---|---|
| Can the build choose the visitor for my sink? | [v1.2 decision matrix](itch-visitor/README.md) · [26 paired comparisons](itch-visitor/RESULTS.md) · [Method](itch-visitor/PROTOCOL.md) |
| What if the callback changes? | [Visitor inlining](itch-callbacks/README.md) · [Branch and instruction profiles](itch-callbacks/PROFILES.md) · [Paired trials](itch-callbacks/RESULTS.md) |
| Should I switch from `portable_checked` to `replay_checked`? | [v1.1 profile comparison](itch-integration/README.md) · [Emitted code](itch-integration/LOWERING.md) · [Paired results](itch-integration/RESULTS.md) |
| How do four open-source APIs compare on the same fields? | [Adapter contracts](itch-comparison/README.md) · [Ten replay paths](itch-acceleration/PEERS.md) |
| When is a lookup cheaper than a switch? | [Nine selection rates](itch-comparison/dispatch/README.md) · [Native arm64 replication](itch-comparison/dispatch/WORKFLOW.md#collect-on-an-m5) |
| What can the timer resolve? | [Six-byte timestamps, working sets and timing overhead](itch-performance/README.md) |
| Do vector loads and prefetch help? | [SIMD, batching and software prefetch](itch-acceleration/README.md) |
| How cheaply can we validate skipped messages? | [Sparse cursor](itch-sparse/README.md) · [Correctness checks](itch-sparse/GUARDS.md) |
| What happens when selection rates change? | [Adaptive dispatch](itch-adaptive/README.md) · [Transitions](itch-adaptive/TRANSITION.md) |
| What if every message triggers a callback? | [Dense decoding](itch-dense/README.md) · [Assembly](itch-dense/LOWERING.md) · [Callback sensitivity](itch-dense/CONSUMER.md) |
| Does prefetch reduce burst p99? | [Queued updates](itch-latency/README.md) · [Changing symbol locality](itch-locality/README.md) · [Recurring keys](itch-locality/RETENTION.md) |

## Verify the v1.2 visitor study

Run `python3 research/itch-visitor/analyze_visitor.py` with Python 3.11+
to check the raw observations, executable identities, results and chart.
See [reproduction](itch-visitor/README.md#reproduce) to regenerate
from archived symbols or run the benchmark.

## Verify the v1.1 profile comparison

Python 3.11+ can verify the three recorded sessions and the published chart
offline, including in the source archives. From the root, run

```sh
python3 research/itch-integration/study.py verify
python3 research/itch-integration/figure.py
python3 research/itch-integration/sustain.py
python3 research/itch-integration/diagnose.py verify
```

## Verify the v1.0 studies

The historical archives fingerprint the compiler, runtime, canonical headers
and fixtures. To run today's validators against the original inputs, start
in a Git clone with Bash, tar and Python 3.11+. The helper reads the studies
from HEAD and the measured sources from [4e7e085](https://github.com/uburuntu/FeedForge/tree/4e7e085da685c445cf75e65185516acc4af4a9ea).
A full clone works offline. For a shallow clone missing that commit, fetch
it once with the command printed by the helper.

```sh
bash research/stage-history.sh
cd out/itch-history
python3 research/itch-comparison/dispatch/lab.py verify
python3 research/itch-locality/publish.py --out out/locality
```

Use the staged directory as the root for verification. Open
`out/locality/FeedForge-Locality.html` there. The other six reports use
`publish.py` in the study directory (`report.py` for `itch-performance`).
Reuse the staged copy or pass a fresh destination to `stage-history.sh`
when HEAD changes. The [evidence workflow](../.github/workflows/itch-evidence.yml)
runs the same checks without collecting timings.

## Repeat a historical collection

Timing collectors check for a clean Git checkout. Use a separate worktree
for the original [M5 pilot](itch-comparison/dispatch/WORKFLOW.md#collect-on-an-m5)
or the pinned revision specified by the study. From your clone's root, run

```sh
git worktree add --detach ../FeedForge-itch-v1 4e7e085da685c445cf75e65185516acc4af4a9ea
cd ../FeedForge-itch-v1
```

Follow the study's collection steps there. The original M5 pilot covers
dispatch and six decoder paths. The [release benchmark](../docs/benchmarking.md)
has a separate corpus, measurement procedure and qualification rules.
