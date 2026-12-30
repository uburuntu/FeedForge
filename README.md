![FeedForge generates C++20 market data decoders. A 31-byte ITCH Order Executed message projects to stock locate 258, timestamp 84281096, 34 shares and match number 51.](assets/feedforge-map.svg)

[![CI](https://github.com/uburuntu/FeedForge/actions/workflows/ci.yml/badge.svg)](https://github.com/uburuntu/FeedForge/actions/workflows/ci.yml)
[![CodeQL](https://github.com/uburuntu/FeedForge/actions/workflows/codeql.yml/badge.svg)](https://github.com/uburuntu/FeedForge/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/uburuntu/FeedForge)](https://github.com/uburuntu/FeedForge/releases/latest)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**FeedForge compiles a wire schema and a list of requested fields into a checked C++20 decoder.** At runtime it reads Nasdaq TotalView-ITCH 5.0 records from memory, checks their lengths and calls your code with typed events. The per-message path needs no heap allocation.

[Run the demo](#from-schema-to-decoded-events) · [Inside the decoder](research/itch-performance/README.md) · [Compare four projects](research/itch-acceleration/PEERS.md) · [Adaptive prefetch](research/itch-locality/README.md) · [Use the C++ API](docs/generated-api.md)

The graphic follows a [synthetic test fixture](tests/fixtures/itch50/13_order_executed.toml) through the [four-field projection](research/itch-comparison/narrow.toml). Each bar is one payload byte. The decoder reads the colored fields and leaves the tracking and order reference numbers out of the event.

FeedForge 1.0 supports offline BinaryFILE replay. Its [compatibility policy](docs/compatibility.md) covers the public C++ source, CMake and CLI interfaces. Live networking, order books and exchange certification are outside its scope.

## How does FeedForge compare with other ITCH decoders?

We replayed the same **1,048,576 synthetic frames** through ten paths from
four open-source projects. Each path had to produce the same ordered fields.
Orders selected 98.41% of the December mix. Matches selected just 2.62%.

[![Nanoseconds per input frame for FeedForge, itch-book, itch50-decoder and two itchcpp APIs. The shipped switch trails selective peers on sparse matches.](research/itch-acceleration/figures/peers.svg)](research/itch-acceleration/PEERS.md)

**On sparse matches, the shipped switch took roughly three times as long as
itch-book with GCC.** Most frames still need a length check. A small size
table closed much of the gap. For orders, shuffling two fields at once
helped Clang. It beat a two-load scalar timestamp reader in **75 of 80**
paired trials across both mixes, both orderings and two runs. GCC favored
the shuffle in 44 of 80.

The results include framing, the decoder API and a common field consumer.
They measure throughput on one noisy Linux x86-64 VM. The five experimental
paths stay under `research/`. The public C++20 decoder is unchanged.

[Full comparison and repeat](research/itch-acceleration/PEERS.md) ·
[SIMD and software prefetching](research/itch-acceleration/README.md) ·
[Methods and sources](research/itch-acceleration/PROTOCOL.md)

### When should a callback prefetch?

Always prefetching the next state row [nearly doubled p99 on hot keys](research/itch-latency/README.md).
What if the callback could recognize recent symbols and skip that work?

**Guard** samples a short, bounds-checked prefix, then chooses direct
updates or a prefetch buffer for the whole call. We measured 64-frame
bursts with a per-symbol activity monitor, including classification,
checked decoding and every pending write.

[![Paired p99 relative to direct updates. Guard cuts fixed wide p99 by about 47% on Clang and 48% on GCC. Always prefetching costs much more on hot keys.](research/itch-locality/figures/overview.svg)](research/itch-locality/README.md)

On fixed wide keys, Guard beat direct writes in **24 of 24 pairs**
under each compiler. But when locality flipped every four calls, the
Clang p99 for the whole stream fell **38%** while hot-phase p99 rose
**17.5%**. In a separate experiment, we changed the switching rules and
added a 512-byte table for recurring keys. Hot calls then took **1.0%**
longer than direct writes under Clang. One session still exceeded
our 5% limit.

[Changing locality](research/itch-locality/README.md) ·
[Remembering recurring keys](research/itch-locality/RETENTION.md) ·
[Measurement protocol](research/itch-locality/PROTOCOL.md) ·
[Dense throughput](research/itch-dense/README.md)

These synthetic results cover in-memory replay on a shared Linux VM.
The public decoder is unchanged. Generate the interactive report with
Python 3.11+ and open `out/locality/FeedForge-Locality.html`. Select
**Fast switches**, then change **All calls** to **All hot**.

```sh
python3 research/itch-locality/publish.py --out out/locality
```

<details>
<summary>Earlier studies on burst latency, dense and sparse replay, SIMD and prefetching</summary>

### Does the throughput lead survive at p99?

On a long, fully selected stream with a simple arithmetic callback, our
experimental **Fused** decoder took [49.5% less time than itch-book](research/itch-dense/README.md)
under Clang. We then timed complete **64-frame calls** that update counts,
shares and the last match for each symbol. Fused beat itch-book at p99 in
**8 of 12** dense, wide-key pairs, short of the nine we required.

Changing only the stock locate bytes moved Fused p99 from **0.49 µs**
with 64 active keys to **2.80 µs** with 56,749. Could we fetch the next
state row while processing earlier updates?

[![Prefetching state rows 16 updates ahead cut dense wide-key p99 by 17% under Clang and 22% under GCC. With hot keys it nearly doubled p99.](research/itch-latency/figures/queue.svg)](research/itch-latency/README.md)

In a separate experiment, a 16-entry queue with prefetch reduced paired
dense p99 by **17% under Clang** and **22% under GCC** on wide keys.
It nearly doubled p99 on hot keys. Every queued update finished inside the
timed call. A consumer that needs immediate writes cannot use this approach.

These synthetic tests measure in-memory service time on a shared VM.
The [study](research/itch-latency/README.md) includes the misses, the effect
of competing memory traffic and the clock overhead. Open
`out/latency/FeedForge-Latency.html` to explore all paired trials offline.

```sh
python3 research/itch-latency/publish.py --out out/latency
```

[Burst latency study](research/itch-latency/README.md) ·
[Measurement protocol](research/itch-latency/PROTOCOL.md) ·
[Full results](research/itch-latency/RESULTS.md) ·
[Dense throughput study](research/itch-dense/README.md)

### What if every message needs a callback?

On the original **100% selected matches** test, the earlier adaptive decoder
lost every Clang trial to [itch-book](https://github.com/groovg/itch-book).
Three message types carry the same four requested fields. **Fused** reads
those fields before choosing the typed callback. Clang can then use two
conditional moves to distinguish the tags for this consumer.

[![Clang 19.1 on dense and sparse matches. Fused took 3.797 ns per dense frame versus 7.694 for itch-book and 10.400 for Run + SSSE3.](research/itch-dense/figures/overview.svg)](research/itch-dense/README.md)

Fused used **49.5% less paired time than itch-book** on the dense shuffle
and won **24 of 24** pairs. When we changed the callback arithmetic by
event type, its advantage fell to **16.1%**. On the two sparse shuffles
with the original consumer, Fused took
**7.6–11.8% less time than Run + SSSE3**. At zero selections it narrowly
missed the 5% session limit. GCC favored the earlier SIMD path on some
predictable dense inputs.

These figures cover synthetic, in-memory replay on one shared Linux VM.
The new emitter is experimental. The public decoder is unchanged.

[Dense replay study](research/itch-dense/README.md) ·
[Generated code and assembly](research/itch-dense/LOWERING.md) ·
[Different callbacks](research/itch-dense/CONSUMER.md) ·
[All eight paths](research/itch-dense/RESULTS.md)

Generate the offline report with Python 3.11+ and open
`out/dense/FeedForge-Dense.html` to inspect individual pairs, change
compilers or follow the byte offsets for each event.

```sh
python3 research/itch-dense/publish.py --out out/dense
```

### Can one decoder handle both extremes?

The [sparse cursor](research/itch-sparse/README.md) checks runs of unselected
records with a 256-byte length table. It beat itch-book on sparse matches
but added 10–26% to replay time on broad orders. **What if the decoder
started scanning only after the first skip?**

[![Eight replay paths on the same shuffled December mix. Matches are measured against itch-book and orders against the shipped switch.](research/itch-adaptive/figures/overview.svg)](research/itch-adaptive/README.md)

We tested that policy with scalar loads and the earlier
[SSSE3 reader](research/itch-acceleration/packed/generate.py).
**Run + SSSE3 beat itch-book in 90 of 96 shuffled match trials** and
stayed within 5% of the sparse cursor or faster in every session. On broad
orders it met the same margin against the shipped switch in **five of
eight** comparisons. GCC missed three. The existing static SIMD path
often remained faster on dense traffic.

[Adaptive dispatch study](research/itch-adaptive/README.md) ·
[Changing traffic](research/itch-adaptive/README.md#when-traffic-changes) ·
[Full results](research/itch-adaptive/RESULTS.md) ·
[Boundary checks](research/itch-adaptive/TRANSITION.md)

Build the offline dashboard with Python 3.11+ and open
`out/adaptive/FeedForge-Adaptive.html`. Inspect the 24 trial pairs behind
each ratio or change the byte budget in the window simulator.

```sh
python3 research/itch-adaptive/publish.py --out out/adaptive
```

### SIMD and software prefetching

Recompute the results and open `out/itch/FeedForge-Acceleration.html` to
compare any two paths, inspect individual trials and see the emitted instructions.
Python 3.11+ is the only dependency for the offline report.

```sh
python3 research/itch-acceleration/publish.py --out out/itch
```

### Can we close the gap on sparse matches?

On the December input, **1,021,102 of 1,048,576 frames** need validation
but no callback. The shipped GCC build makes an indirect jump for each
of those skips. The [experimental compiler](research/itch-sparse/skip.inc)
generates a 256-byte table of exact skip lengths. A pointer loop checks
runs of skippable frames and returns to the ordinary decoder at the first
record it cannot prove safe to skip.

[![The pointer loop took 0.76 to 0.84 times itch-book's time on shuffled matches across GCC, Clang and two synthetic mixes.](research/itch-sparse/figures/comparison.svg)](research/itch-sparse/README.md)

In three follow-up sessions the loop beat the shipped switch in **72 of 72**
paired trials and itch-book in **64 of 72**. Its median time per frame was
**16–24% lower than itch-book's** across the four comparisons. GCC on August
had one near tie, so only three passed the consistency rule. On broad orders
the loop took **10–26% longer than the shipped switch**. It stays experimental.

[Why it works and when it loses](research/itch-sparse/README.md) ·
[Every session](research/itch-sparse/RESULTS.md) ·
[Correctness checks](research/itch-sparse/GUARDS.md) ·
[Build the interactive report](research/itch-sparse/README.md#verify-or-reproduce)

</details>

## From schema to decoded events

With a C++20 compiler, CMake and Ninja installed, run the self-contained demo.

```sh
make demo
```

![FeedForge synthetic order-event demo](assets/feedforge-demo.gif)

<details>
<summary>See the generated header, demo output and compiler stages</summary>

The audited
[`totalview_itch_5_0.toml`](schemas/nasdaq/totalview_itch_5_0.toml) schema and
[`order_events.toml`](pipelines/order_events.toml) projection produce the
committed
[`itch50_order_events.hpp`](generated/include/feedforge/generated/nasdaq/itch50_order_events.hpp)
C++20 header, which
[`synthetic_order_events.cpp`](examples/synthetic_order_events.cpp) invokes.

The demo replays an embedded, format-valid synthetic BinaryFILE session. It
contains no captured or licensed exchange data. The projection selects three
order events from four input frames; the generated decoder validates and skips
the unselected system event before delivering typed C++ values.

```text
FeedForge synthetic order-event showcase
source=embedded format-valid synthetic bytes; no captured exchange data
event=add_order order=1001 side=buy shares=250 stock=FFORGE price=185.2500 timestamp_ns=1000000
event=order_executed order=1001 executed_shares=100 match=9001 timestamp_ns=1000500
event=order_replace old_order=1001 new_order=1002 shares=150 price=185.3000 timestamp_ns=1001000
summary status=complete frames=4 emitted=3 known_skipped=1 bytes=124
```

At runtime there is no schema parsing or dynamic dispatch. FeedForge-owned work
on the per-message decode path remains allocation-free; console output belongs
to the demo sink.

```mermaid
flowchart LR
    Schema[ITCH schema TOML] --> Frontend[feedforgec frontend]
    Projection[Projection TOML] --> Frontend
    Frontend --> FFIR[Resolved FFIR]
    FFIR --> Backend[C++ backend]
    Backend --> Header[Deterministic C++20 header]
    Runtime[Header-only runtime] --> Decoder[Generated checked decoder]
    Header --> Decoder
    Bytes[BinaryFILE bytes] --> Decoder
    Decoder --> Sink[Statically bound typed sink]
    Sink --> Output[Decoded values and replay summary]
```

</details>

## What does it cost to skip a message?

A decoder that emits one event in 38 still has to check the other 37 records.
FeedForge normally uses a second switch to validate those skipped messages.
We tried a 512-byte lookup table and measured how the result changed with
the compiler, the fraction of messages selected and their order.

[![Across nine selection rates, the lookup cut replay time most on sparse shuffled inputs. At 2.62% selection, the paired ratio on GCC was 0.29 shuffled and 0.62 grouped.](assets/selectivity.svg)](research/itch-comparison/dispatch/README.md)

**Message order mattered.** At 2.62% selection, the lookup took 29% of the
original replay time with GCC on shuffled records. Grouping those same records
by type within blocks of 128 raised that ratio to 62%. With Clang the ratios
were 40% and 81%. Every pass covered exactly 131,072 frames and 4,718,592 bytes.

These are paired throughput measurements on a noisy Linux VM. The experimental
generators live under `research/`. The shipped decoder is unchanged.

**Audit the charts offline.** From a checkout, Python 3.11+ can recompute all
220 estimates from 2,200 raw process records and check both SVGs byte for byte.

```sh
python3 research/itch-comparison/dispatch/lab.py verify
```

[Check the streaming decoder](research/itch-comparison/dispatch/WORKFLOW.md#check-the-decoder) ·
[Inspect the assembly](research/itch-comparison/dispatch/README.md#what-the-compilers-did) ·
[Reproduce the experiment](research/itch-comparison/dispatch/README.md#reproduce-the-linux-pilot)

## Does a faster field reader speed up replay?

A Nasdaq timestamp occupies six bytes. We tried three ways to read it with
two loads, including overlapping 32-bit reads that stay inside the field.
All three alternatives beat the stock reader in the isolated loop at every
tested offset. Full orders replay told a different story.

[![Three complete runs showed lower replay time for all alternatives under Clang. GCC results straddled parity.](research/itch-performance/figures/replication.svg)](research/itch-performance/README.md)

Clang favored the alternatives in **18 of 18** replay comparisons. GCC
favored them in **10 of 18**. All three collections used the same binaries on
different logical CPUs of one noisy Linux VM. We kept the shipped reader.

The [working-set study](research/itch-performance/README.md#2-where-the-input-lives)
follows the same messages through linear and permuted addresses from 16 KiB
to 128 MiB. The [per-message timing study](research/itch-performance/README.md#3-what-the-timer-can-resolve)
shows how a large shift in the distribution can leave p99 unchanged.

Build the offline explorer and CSV tables from the raw measurements with Python 3.11+.

```sh
python3 research/itch-performance/report.py --out out/itch-study
```

Open `out/itch-study/FeedForge-Performance.html` to inspect the paired trials,
compiler output and exact percentile ticks. [Methods and limitations](research/itch-performance/README.md)

## What does specialization buy?

With an inlined consumer that reads four fields from three message types,
GCC 14.2 on Linux x86-64 produced **byte-identical assembly** from the
four-field and all-field projections. Changing the field order changed the
instruction schedule. [Reproduce the experiment](research/itch-comparison/README.md#a-compiler-result-worth-following-up)
to see which loads survive on your compiler.

The [cross-project study](research/itch-comparison/README.md) compares
FeedForge with groovg/itch-book, JumpCodeFrog/itch50-decoder and the eager
and lazy APIs of itchcpp. All six paths must produce the same field values
in the same order. Two workloads exercise different selectivity.

| Consumer | Events emitted per 1,048,576 synthetic frames¹ |
|---|---:|
| Add, modify, execute and trade events | 1,031,860 (98.41%) |
| Executions and non-cross trades | 27,474 (2.62%) |

¹ The December mix uses [published type counts](research/itch-comparison/mixes.json).
The messages and their order are synthetic. The optional C++23 study tools
are separate from the C++20 runtime and release benchmarks.

### Archived optimization results

The generated decoder contains four retained structural optimizations evaluated
under the archived benchmark contract 1.0.0. On one recorded Apple M4 Max and
AppleClang configuration, all three predeclared synthetic targets cleared their
5% median and 3% uncertainty-adjusted acceptance thresholds.

| Predeclared target | Median reduction in ns/message |
|---|---:|
| All-message `decode_one` | 22.75% |
| Order-event mixed `decode_one` | 7.34% |
| Known-unselected order-event replay | 44.67% |

These are comparative microbenchmark results, not feed latency or production
throughput claims. The [performance case study](docs/performance-case-study.md)
publishes all eight guarded cases, rejected hypotheses, code-size cost,
environment limits, content IDs, and the redacted holdout conclusion.

## Scope

FeedForge 1.0 includes the following components.

- a header-only C++20 runtime exposed as `FeedForge::runtime`;
- a C++23 host compiler exposed as `FeedForge::compiler`;
- deterministic generation of self-contained pipeline headers;
- explicit runtime API epoch/revision compatibility and 64-bit replay offsets;
- bounded schema and pipeline compilation with stable diagnostics;
- portable, bounds-checked one-shot and caller-buffered chunked BinaryFILE
  decoding;
- an independently transcribed differential decode oracle and seven libFuzzer
  targets spanning the runtime and compiler frontends;
- a validated local vcpkg overlay plus deterministic synthetic conformance
  bundle tooling for portable integration checks;
- benchmark contract 2.0.0, with deterministic correctness smoke for 16
  one-shot and chunked-replay cases plus content-addressed evidence tooling;
- allocation-free FeedForge-owned work on the per-message decode path; and
- a documented 1.x compatibility policy for public C++ source, CMake consumers,
  and compiler CLI automation, without a binary ABI promise.

| Surface | Contract |
|---|---|
| Runtime and generated code | Strict C++20; GCC 11 or Clang 14 minimum |
| Host compiler | Required C++23 features; native MSVC 19.38 configure bound; CI-qualified on current GCC, Clang 18 with libc++ 18, macOS 15 AppleClang, and Windows 2022 MSVC/ClangCL |
| Platform policy | Linux x86-64 Tier 1; macOS arm64 and Windows x64 Tier 2; emulated s390x big-endian probe |
| Protocol scope | Nasdaq TotalView-ITCH 5.0 over in-memory BinaryFILE |
| Delivery | Statically bound typed sinks with explicit stop/error outcomes |

Live networking, packet recovery, order-book reconstruction, strategy logic,
and runtime schema parsing are outside the project boundary. See
[Architecture](docs/architecture.md) for component boundaries and deliberate
limits.

## Requirements

- CMake 3.25 or newer (3.25.2 is exercised with runtime-only and full compiler
  configurations);
- Ninja for the shared project presets;
- GCC 11, Clang 14, or a compatible C++20 compiler and standard library for the
  runtime and generated code; and
- a CI-qualified C++23 compiler and standard library when building
  `feedforgec`.

Python 3.11 or newer is required only for synthetic conformance bundle and
benchmark artifact generation or verification.

The project has no external runtime dependency. On POSIX development hosts,
GNU Make is an optional source-tree command catalog; consumers and native
Windows developers continue to use CMake directly.

## Build and test

The default Make target lists the available development workflows. Start with
the environment check and focused suite:

```sh
make
make doctor
make quick
```

Use `make dev` for the full Debug suite and generated-byte check, `make release`
for an optimized build, `make sanitizers` for ASan+UBSan, and `make fuzz-smoke`
for bounded local libFuzzer runs. `make compiler-exceptions` repeats the full
suite and generated-byte check with the exception-enabled toml++ ABI. The
wrapper delegates to the shared CMake presets; direct CMake commands remain
documented in [the development workflow](docs/development.md).

To configure only the C++20 runtime without requiring a C++23 host toolchain:

```sh
cmake -S . -B build/runtime \
  -DFEEDFORGE_BUILD_COMPILER=OFF \
  -DFEEDFORGE_BUILD_TESTS=OFF \
  -DFEEDFORGE_BUILD_EXAMPLES=OFF
cmake --build build/runtime
```

## Generate and replay

The maintainer verification flow builds the host compiler, regenerates the two
canonical headers from their audited schema and pipelines, checks them
byte-for-byte, and builds the order-events replay example:

```sh
make generated-refresh CONFIRM=regenerate
make dev
make replay-empty
```

`generated-refresh` is explicitly guarded because it rewrites committed source;
ordinary builds and installs never do so. `replay-empty` uses
`itch50_order_events` against a valid empty complete session and reports
`status=complete` with two bytes consumed. Use `make replay REPLAY_FILE=<path>`
for a BinaryFILE you are permitted to process. The example reports exact replay
status, counters, consumed bytes, and framing or decode error category, and
performs file I/O and input allocation before entering replay.

To generate a one-off header under the build tree instead:

```sh
make pipeline-compile \
  GENERATED_OUTPUT=build/manual/itch50_order_events.hpp
```

## CMake consumers

Install FeedForge into a prefix:

```sh
make install PREFIX=build/install
```

Then consume the runtime and either committed canonical pipeline from a
separate CMake project:

```cmake
find_package(FeedForge CONFIG REQUIRED)
target_link_libraries(
  my_decoder
  PRIVATE
    FeedForge::generated::itch50_order_events
)
```

When the compiler is installed, `feedforge_generate()` creates a generated
interface target without writing into the source tree:

```cmake
feedforge_generate(
  NAME order_events
  SCHEMA nasdaq_totalview_itch_5_0
  PIPELINE "${CMAKE_CURRENT_SOURCE_DIR}/order_events.toml"
)

target_link_libraries(
  my_decoder
  PRIVATE FeedForge::generated::order_events
)
```

The committed targets are `FeedForge::generated::itch50_all` and
`FeedForge::generated::itch50_order_events`. They remain available in a
runtime-only install configured with `FEEDFORGE_BUILD_COMPILER=OFF`; this path
requires neither C++23 nor toml++. Custom generation requires an install that
contains `FeedForge::compiler`.

FeedForge 1.0 processes caller-provided Nasdaq BinaryFILE byte spans only. It
does not provide live networking, recovery, order-book reconstruction, exchange
certification, or production-trading guarantees.

## Documentation

- [Adaptive dispatch under sparse, dense and changing traffic](research/itch-adaptive/README.md)
- [Closing the sparse matches gap with a checked skip loop](research/itch-sparse/README.md)
- [SIMD, software prefetching and the ten-path comparison](research/itch-acceleration/README.md)
- [Timestamp decoding, memory locality and per-message timing](research/itch-performance/README.md)
- [Dispatch experiments and selectivity sweep](research/itch-comparison/dispatch/README.md)
- [Comparing open-source ITCH decoders](research/itch-comparison/README.md)
- [Architecture](docs/architecture.md)
- [Compatibility](docs/compatibility.md)
- [Compiler CLI](docs/compiler-cli.md)
- [Compiler limits](docs/compiler-limits.md)
- [Security model](docs/security-model.md)
- [Development workflow](docs/development.md)
- [Adoption and integration guide](docs/adoption.md)
- [Schema format](docs/schema-format.md)
- [Pipeline format](docs/pipeline-format.md)
- [Generated C++ API](docs/generated-api.md)
- [Testing and fixture provenance](docs/testing.md)
- [Local vcpkg overlay](docs/vcpkg.md)
- [Synthetic conformance bundle](docs/conformance-bundle.md)
- [Benchmark contract](docs/benchmarking.md)
- [v0.6 benchmark evaluation](docs/v0.6-benchmark-evaluation.md)
- [Performance case study](docs/performance-case-study.md)
- [Schema audit](docs/schema-audit.md)
- [v1.0.0 release notes](RELEASE_NOTES.md)

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and review expectations.
Please report security-sensitive findings through the private process in
[SECURITY.md](SECURITY.md), not a public issue.

## License

FeedForge is licensed under the Apache License 2.0. See [LICENSE](LICENSE).
