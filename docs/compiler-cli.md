# Compiler CLI

`feedforgec` is a C++23 host tool. The `validate`, `compile` and `dump-ir`
commands are silent on success.

```text
feedforgec validate --schema <file> [--pipeline <file>]
feedforgec compile --schema <file> --pipeline <file> --output <file>
feedforgec dump-ir --schema <file> --pipeline <file> --output <file>
feedforgec --version
feedforgec --help
```

`validate` parses and validates without writing output. `compile` writes one
deterministic C++20 header. `dump-ir` writes one canonical FFIR JSON document
for inspection and reproducibility checks. FFIR JSON is not a stable public
interchange format.

The output must not name either input. The parent directory must already
exist. FeedForge creates a temporary sibling exclusively, writes and flushes
it, closes it, then atomically replaces the destination with `rename` on POSIX
or `MoveFileExW` on Windows. A failed validation, emission, or write leaves an
existing destination unchanged and removes compiler-owned temporary files.
This is normal-operation atomicity, not a filesystem transaction or a power
failure durability guarantee.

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

Schema and pipeline files are untrusted compiler inputs. Exceeding any of these
limits returns `FFLIMIT001` and exit status 2.

| Resource | Limit |
|---|---:|
| Schema or pipeline source | 1,048,576 bytes each |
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
