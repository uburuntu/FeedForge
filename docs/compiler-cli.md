# Compiler CLI

`feedforgec` is a C++23 host tool. The `validate`, `compile` and `dump-ir`
commands are silent on success.

```text
feedforgec validate --schema <file> [--pipeline <file>]
feedforgec compile --schema <file> --pipeline <file> --output <file> [--inline-visitor | --visitor-symbols <file>]
feedforgec dump-ir --schema <file> --pipeline <file> --output <file>
feedforgec --version
feedforgec --help
```

`validate` parses and validates without writing output. `compile` writes one
deterministic C++20 header. `dump-ir` writes one canonical FFIR JSON document
for inspection and reproducibility checks. FFIR JSON is not a stable public
interchange format.

The output must not name any input. The parent directory must already
exist. FeedForge creates a temporary sibling exclusively, writes and flushes
it, closes it, then atomically replaces the destination with `rename` on POSIX
or `MoveFileExW` on Windows. A failed validation, emission, or write leaves an
existing destination unchanged and removes compiler-owned temporary files.
This is normal-operation atomicity, not a filesystem transaction or a power
failure durability guarantee.

## Inlining the shared visitor

Since 1.2, `--inline-visitor` asks the C++ compiler to
inline the generated bridge between the checked replay loop and a typed
sink. Try it when disassembly shows a separate visitor call for each
selected frame. From the source tree with `feedforgec` on your path, run

```sh
feedforgec compile --schema schemas/nasdaq/totalview_itch_5_0.toml \
  --pipeline pipelines/matches.toml --inline-visitor --output matches.hpp
```

The flag applies only to `compile`. It requires a partial `replay_checked`
projection eligible for [shared loads](architecture.md#profiles-and-backend-variants).
An ineligible projection returns `FFEMIT001` and leaves an existing output
untouched. The equivalent [CMake keyword](adoption.md) is `INLINE_VISITOR`.

### Choose from the consumer object

Use `--visitor-symbols` instead of `--inline-visitor` to base the decision
on the compiled sink. The [CMake example](adoption.md#choosing-a-replay-visitor)
automates both passes. For a manual build on Linux, start with `replay.cpp`
that includes `"matches.hpp"` and calls `replay_binary_file()`. Use the
same compiler, flags and include paths for both passes.

```sh
set -e
schema=schemas/nasdaq/totalview_itch_5_0.toml
pipeline=pipelines/matches.toml
feedforgec compile --schema "$schema" --pipeline "$pipeline" --output matches.hpp
c++ -std=c++20 -O3 -DNDEBUG -fno-lto -Iinclude -I. -c replay.cpp -o probe.o
nm -S -C --defined-only probe.o > visitor.nm
feedforgec compile --schema "$schema" --pipeline "$pipeline" \
  --visitor-symbols visitor.nm --output matches.hpp
c++ -std=c++20 -O3 -DNDEBUG -fno-lto -Iinclude -I. -c replay.cpp -o replay.o
```

Link only `replay.o`. The compiler reads a GNU `nm` text report for one
unstripped ELF64 object. It looks for a single replay instantiation in
the pipeline namespace with matching routes and an out-of-line lambda
operator. A match requests forced inlining with the same eligibility
checks as `--inline-visitor`. Missing or ambiguous symbol evidence
keeps ordinary generation. Unreadable files and oversized reports are
errors. Both options apply only to `compile` and cannot be combined.

The matcher recognizes a specific demangled spelling tested with
libstdc++ and GNU binutils 2.44. Other standard libraries or demanglers
may produce different names. A symbol can survive even when a hot call
site was inlined. Inspect the generated code and measure your own case
before deciding. Rebuild the probe whenever the consumer changes.

Neither option changes FFIR, fingerprints, runtime requirements or
callback order. Use the same final header across all translation units
for each namespace. For side-by-side tests use separate binaries or
distinct namespaces. See the [adaptive visitor study](https://github.com/uburuntu/FeedForge/tree/v1.2.0/research/itch-visitor).

## Exit status

| Status | Meaning |
|---:|---|
| 0 | Success |
| 2 | CLI, TOML, semantic, limit, or emission error |
| 3 | Input or output I/O error |
| 4 | Unexpected internal compiler failure |

Diagnostics begin with a stable code such as `FFSCHEMA002`, `FFLIMIT001`, or
`FFIO001`, followed by normalized source and object paths.

## Compiler limits

TOML and symbol reports are untrusted compiler inputs. Exceeding any of these
limits returns `FFLIMIT001` and exit status 2.

| Resource | Limit |
|---|---:|
| Schema, pipeline or symbol report | 1,048,576 bytes each |
| TOML nesting | 32 values |
| TOML nodes | 32,768 per document |
| Identifier | 128 bytes |
| C++ namespace | 16 components and 512 bytes |
| Documentation or provenance string | 4,096 bytes |
| User-defined schema types | 256 |
| Messages | 94 |
| Pipeline projections | 94 |
| Fields in one message or projection | 1,024 |
| Total schema or projected fields | 8,192 |
| Allowed values on one field | 256 values and 65,535 total bytes |
| Generated C++ or canonical FFIR JSON | 16,777,216 bytes |

Limits count bytes, not Unicode code points. FeedForge identifiers are ASCII by
grammar. The published Nasdaq schema and canonical pipelines are substantially
below every limit.

Run the host compiler with ordinary least privilege and review generated source
before using inputs from an untrusted party. Runtime bounds are described in
[Security model](security-model.md).
