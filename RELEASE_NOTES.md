# FeedForge v1.1.0

FeedForge can now generate a specialized checked decoder for repeated
in-memory replay. Set `profile = "replay_checked"` in a pipeline and
regenerate its header. Existing pipelines and both bundled headers keep
their `portable_checked` behavior.

## Try the matches projection

From the source tree with CMake 3.25+, Make, Ninja and a C++23 host
toolchain, run

```sh
make pipeline-compile PIPELINE=pipelines/matches.toml \
  GENERATED_OUTPUT=build/itch50_matches.hpp
```

The [example](https://github.com/uburuntu/FeedForge/blob/v1.1.0/pipelines/matches.toml)
selects executions, priced executions and trades. For partial projections
the compiler can validate skipped messages by table lookup. When the
selected events have compatible integer fields, it can also share loads
across message types. A six-byte timestamp uses exactly four plus two
bytes. Short tails, long records and exceptional cases go through the
ordinary checked decoder. The generated API preserves typed callbacks,
stop positions, error reporting and incomplete-input handling.

## Where it helps

Across three synthetic Clang matches workloads, including 100% selection,
Replay beat the default in 71 of 72 paired runs and itch-book in 60 of 72.
All six primary comparisons passed the prespecified timing criteria.
Longer batches also favored Replay in 45 of 54 pairs against itch-book,
but one session fell short of the original 5% margin.
Changing the callback reversed the dense result against itch-book. Only
six of ten broader comparisons with the default stayed within the 5%
limit in every session. The experimental Fused decoder still had a lower
median time in each primary workload.

**Benchmark your own callback before switching.** The shared x86-64 VM
reported over 50% stolen CPU time in each primary session. The study
measures single-threaded throughput over synthetic BinaryFILE records in
memory. It cannot establish production latency or a portable speedup.

[Charts, code generation, longer batches and raw data](https://github.com/uburuntu/FeedForge/tree/v1.1.0/research/itch-integration) · [Benchmark design](https://github.com/uburuntu/FeedForge/blob/v1.1.0/research/itch-integration/PROTOCOL.md)

## Compatibility and verification

- The runtime and generated headers require C++20. Existing 1.0 headers
  work with the 1.1 runtime. `replay_checked.v1` requires runtime API
  epoch 1, revision 1. `portable_checked.v1` still accepts revision 0.
- Schema, pipeline and FFIR format versions stay at 1. The 1.x source,
  CMake and CLI compatibility policy continues. Rebuild consumers after
  upgrading. The project makes no binary ABI guarantee.
- Differential tests and fuzzing exercise both profiles. The release
  requires successful CI, C++ security analysis and fuzz checks on the
  tagged commit. The research workflow verifies archived results offline.
- Download either source archive and check its digest in `SHA256SUMS`.
  With both archives present, run `sha256sum -c SHA256SUMS`.

[Compatibility policy](https://github.com/uburuntu/FeedForge/blob/v1.1.0/docs/compatibility.md) · [Previous release](https://github.com/uburuntu/FeedForge/releases/tag/v1.0.0) · [Full changes](https://github.com/uburuntu/FeedForge/compare/v1.0.0...v1.1.0)
