![FeedForge generates C++20 market data decoders. A 31-byte ITCH Order Executed message projects to stock locate 258, timestamp 84281096, 34 shares and match number 51.](assets/feedforge-map.svg)

[![CI](https://github.com/uburuntu/FeedForge/actions/workflows/ci.yml/badge.svg)](https://github.com/uburuntu/FeedForge/actions/workflows/ci.yml)
[![CodeQL](https://github.com/uburuntu/FeedForge/actions/workflows/codeql.yml/badge.svg)](https://github.com/uburuntu/FeedForge/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/uburuntu/FeedForge)](https://github.com/uburuntu/FeedForge/releases/latest)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**FeedForge generates checked C++20 decoders for Nasdaq TotalView-ITCH 5.0.**
Give `feedforgec`, the C++23 host tool, a [wire schema](schemas/nasdaq/totalview_itch_5_0.toml)
and the [fields you want](pipelines/order_events.toml). The resulting header
validates BinaryFILE records in memory and calls your sink with typed events.
The decoder allocates no heap memory per message.

[Run the demo](#from-schema-to-decoded-events) · [Integrate the decoder](docs/adoption.md) · [Compare replay profiles](#which-replay-profile-should-i-use) · [Browse the experiments][studies]

The diagram follows a [31-byte test payload](tests/fixtures/itch50/13_order_executed.toml)
through a [four-field projection][narrow]. Each bar represents one byte.
The tracking number and order reference never enter the event.

## From schema to decoded events

With Make, CMake 3.25+, Ninja and a C++20 compiler, run

```sh
make demo
```

![Demo replaying four synthetic frames and emitting an add, execution and replacement](assets/feedforge-demo.gif)

The demo uses a committed header and 124 embedded bytes. It checks all four
frames, skips a system event and emits three order events. You can run it without exchange data
or building `feedforgec`.

To use that same header in your own project, run `make install-runtime`,
then point `CMAKE_PREFIX_PATH` at the resulting `build/runtime-install`.

```cmake
find_package(FeedForge CONFIG REQUIRED)
target_link_libraries(my_app PRIVATE FeedForge::generated::itch50_order_events)
```

The [consumer template](examples/consumer-template/main.cpp) shows the sink
and replay call. FeedForge supports offline replay, including caller-buffered
chunks. Live networking, order books and exchange certification are outside
[its scope](docs/compatibility.md).

## Which replay profile should I use?

Both committed headers use `portable_checked`. For repeated replay of a
small set of event types, try **`replay_checked`** in your pipeline TOML.
With a C++23 host compiler, generate the [matches example](pipelines/matches.toml)
and use the resulting C++20 header in your application.

```sh
make pipeline-compile PIPELINE=pipelines/matches.toml \
  GENERATED_OUTPUT=build/itch50_matches.hpp
```

The replay profile validates skipped messages with a length table. When the
selected events project compatible fields, it reads those values once before
choosing the typed callback. [The compiler checks eligibility](docs/architecture.md#profiles-and-backend-variants).
Short tails and unsupported records return to the ordinary checked loop.

[![Replay time compared with the default profile and itch-book under GCC and Clang](research/itch-integration/figures/overview.svg)][integration]

On Clang 19, `replay_checked` won **71 of 72** paired runs against the
default and **60 of 72** against itch-book across the three primary
matches workloads. Each used the same callback arithmetic for every
selected event. Switching to event-specific arithmetic put itch-book
ahead on the same fully selected bytes.

Keep the default for general use. On GCC 14, replaying shuffled orders
took 9.5% longer in the median comparison. These synthetic throughput
tests ran on a shared Linux VM with over 50% stolen CPU time. The
[longer batches][sustained] show how sensitive the results are to timing
conditions. Measure your own callback and input mix before switching.

## Does the callback change the result?

Yes. In one [Clang profile][callbacks], a larger callback left a separate
visitor call on **393,195 of 393,216** fully selected frames. Forcing
inlining eliminated those calls, but it changed the uniform loop too.

**New in v1.2** — [`VISITOR_PROBE`](docs/adoption.md#choosing-a-replay-visitor)
lets the build inspect your optimized consumer before generating the final
header. It costs one extra compilation. The decoder does no sampling at
runtime. You can also [request inlining directly](docs/compiler-cli.md#inlining-the-shared-visitor).
Existing pipelines keep the ordinary visitor.

[![Adaptive replay time relative to v1.1 and itch-book on 26 callback and input combinations](research/itch-visitor/visitor.svg)][visitor]

In the [v1.2 study][visitor], both uniform builds matched the v1.1
executables byte for byte. On fully selected Clang inputs, the adaptive
build used **20.0% less time for varied arithmetic** and **32.4% less
for stateful updates** than v1.1 in the median paired comparison.
It took 13.7% and 21.5% less time than itch-book, respectively.

Neither larger callback cleared the strict lead criteria against both
controls. Even identical uniform binaries missed the 5% timing limit in
six of eight cases. This shared VM measures synthetic replay throughput
with considerable noise. Treat the ratios as exploratory.

[Adaptive results and raw data][visitor] · [Callback profiles][callbacks] · [v1.1 replay trials][integration] · [Four-project comparison][peers] · [All experiments][studies]

## Documentation

| Goal | Guides |
|---|---|
| Integrate | [CMake and custom pipelines](docs/adoption.md) · [Generated API](docs/generated-api.md) · [vcpkg](docs/vcpkg.md) |
| Generate | [Compiler CLI and limits](docs/compiler-cli.md) · [Schema](docs/schema-format.md) · [Pipeline](docs/pipeline-format.md) |
| Review | [Architecture](docs/architecture.md) · [Security model](docs/security-model.md) · [Schema audit](docs/schema-audit.md) |
| Verify | [Development](docs/development.md) · [Testing](docs/testing.md) · [Conformance bundle](docs/conformance-bundle.md) |
| Measure | [Benchmark contract](docs/benchmarking.md) · [Performance case study](docs/performance-case-study.md) · [Decoder studies][studies] |

[Release notes](RELEASE_NOTES.md) · [Contributing](CONTRIBUTING.md) · [Report a vulnerability privately](SECURITY.md) · [Apache 2.0](LICENSE)

[studies]: https://github.com/uburuntu/FeedForge/tree/main/research
[peers]: https://github.com/uburuntu/FeedForge/blob/main/research/itch-acceleration/PEERS.md
[narrow]: https://github.com/uburuntu/FeedForge/blob/main/research/itch-comparison/narrow.toml
[integration]: https://github.com/uburuntu/FeedForge/tree/main/research/itch-integration
[sustained]: https://github.com/uburuntu/FeedForge/blob/main/research/itch-integration/SUSTAINED.md
[callbacks]: https://github.com/uburuntu/FeedForge/tree/main/research/itch-callbacks
[visitor]: https://github.com/uburuntu/FeedForge/tree/v1.2.0/research/itch-visitor
