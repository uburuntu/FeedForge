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

[Run the demo](#from-schema-to-decoded-events) · [Integrate the decoder](docs/adoption.md) · [Compare four projects][peers] · [Browse the experiments][studies]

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

## How does FeedForge compare with other ITCH decoders?

On a synthetic mix where only **2.62%** of frames triggered a callback,
the shipped decoder took about **3× as long as itch-book** with GCC.
How cheaply can we validate the frames we skip?

[![Time per input frame for FeedForge, itch-book, itch50-decoder and itchcpp on orders and sparse matches](research/itch-acceleration/figures/peers.svg)][peers]

The [four-project comparison][peers] measured framing, decoding and a common
consumer over 1,048,576 valid synthetic frames per input. Each path had to
produce the same ordered fields. [Error handling differs across APIs][apis].

| Experiment | Where it helped | Where it lost ground |
|---|---|---|
| [Skip runs of unselected frames][sparse] | A 256-byte length table cut time by 16–24% against itch-book on shuffled sparse matches. | Broad orders took 10–26% longer than the shipped decoder. |
| [Share loads across message types][dense] | On 100% selected shuffled matches, Clang took 49.5% less time than itch-book across 24 pairs. | Changing the callback arithmetic narrowed the lead to 16.1%. |
| [Adapt prefetch to symbol locality][locality] | With widely scattered keys, p99 for 64-frame bursts fell 47–48% against direct writes. | When locality flipped every four calls, Clang's overall p99 fell 38% but hot-phase p99 rose 17.5%. |

These are separate experiments on shared Linux x86-64 VMs. The experimental
paths live under `research/`. The [study index][studies] links the protocols,
raw evidence and offline reports.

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
[apis]: https://github.com/uburuntu/FeedForge/tree/main/research/itch-comparison
[narrow]: https://github.com/uburuntu/FeedForge/blob/main/research/itch-comparison/narrow.toml
[sparse]: https://github.com/uburuntu/FeedForge/tree/main/research/itch-sparse
[dense]: https://github.com/uburuntu/FeedForge/tree/main/research/itch-dense
[locality]: https://github.com/uburuntu/FeedForge/tree/main/research/itch-locality
