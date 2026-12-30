# ITCH decoder experiments

[FeedForge](../README.md) ships a checked C++20 decoder. These studies test
alternatives on synthetic, in-memory inputs. Compare paths **within** a
study. The callback, host, compiler and unit of measurement vary across studies.

| Question | Start here |
|---|---|
| How do four open-source APIs compare on the same fields? | [Adapter contracts](itch-comparison/README.md) · [Ten replay paths](itch-acceleration/PEERS.md) |
| When is a lookup cheaper than a switch? | [Nine selection rates](itch-comparison/dispatch/README.md) · [Native arm64 replication](itch-comparison/dispatch/WORKFLOW.md#collect-on-an-m5) |
| What can the timer resolve? | [Six-byte timestamps, working sets and timing overhead](itch-performance/README.md) |
| Do vector loads and prefetch help? | [SIMD, batching and software prefetch](itch-acceleration/README.md) |
| How cheaply can we validate skipped messages? | [Sparse cursor](itch-sparse/README.md) · [Correctness checks](itch-sparse/GUARDS.md) |
| What happens when selection rates change? | [Adaptive dispatch](itch-adaptive/README.md) · [Transitions](itch-adaptive/TRANSITION.md) |
| What if every message triggers a callback? | [Dense decoding](itch-dense/README.md) · [Assembly](itch-dense/LOWERING.md) · [Callback sensitivity](itch-dense/CONSUMER.md) |
| Does prefetch reduce burst p99? | [Queued updates](itch-latency/README.md) · [Changing symbol locality](itch-locality/README.md) · [Recurring keys](itch-locality/RETENTION.md) |

## Check the evidence offline

From the repository root, use Python 3.11+ to verify the dispatch archive
or rebuild a report from the recorded trials.

```sh
python3 research/itch-comparison/dispatch/lab.py verify
python3 research/itch-locality/publish.py --out out/locality
```

Open `out/locality/FeedForge-Locality.html` in a browser. For the other
reports, use `publish.py` in the corresponding directory (`report.py` for
`itch-performance`) and choose a fresh output directory. The
[evidence workflow](../.github/workflows/itch-evidence.yml) verifies all
seven reports without collecting new timings.

To collect new data, follow the study's own protocol and pinned revision.
The [release benchmark](../docs/benchmarking.md) has a separate corpus,
measurement procedure and qualification rules.
