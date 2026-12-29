# Pack two ITCH fields with one byte shuffle

The [generator](generate.py) accepts the two SHA-256-pinned [table headers](../../itch-comparison/dispatch/README.md). It writes separate experimental headers for each treatment. The shipped decoder, message-size checks and fallback size table stay unchanged. All variants target little-endian x86-64 with SSSE3.

| Treatment | Selected fields | BinaryFILE lookahead |
|---|---|---|
| `table` | Original reader | None |
| `split` | Timestamp via two-byte and four-byte copies and byte swaps | None |
| `simd` | One 16-byte copy and SSSE3 byte shuffle for two fields | None |
| `hint` | Original reader | T0, 512 bytes ahead |
| `both` | Same shuffle as `simd` | T0, 512 bytes ahead |

Compare `simd` with `split` to test whether combining fields helps beyond the [scalar timestamp change](../../itch-performance/timestamp/METHODS.md). Compare `hint` with `table` and `both` with `simd` to see whether the prefetch effect depends on the field reader. The separate `switch` control also changes fallback dispatch.

## How the mask works

Offsets start at the message tag. After the selected handler checks the exact payload size, a fixed-size `memcpy` reads an unaligned 16-byte window. `PSHUFB` selects bytes by window index. A mask byte with its top bit set writes zero, shown as a dash. Each output lane is listed from least to most significant byte.

| Projection | Payload window, inclusive | Timestamp, low 64 bits | Second field, high 64 bits |
|---|---|---|---|
| Orders | 3–18 | `7 6 5 4 3 2 – –` | `15 14 13 12 11 10 9 8` |
| Matches | 0–15 | `10 9 8 7 6 5 – –` | `2 1 – – – – – –` |

Both masks reverse payload bytes 5 through 10 into a zero-extended 48-bit timestamp. Orders also extract the order reference, using the original reference for Replace. The shortest selected order payload is Delete at 19 bytes, so the load can end exactly on the last valid byte. Matches extract the stock locate. Their shortest selected payload has 31 bytes. Static assertions constrain every specialized window. A custom decoder profile keeps its original field loads.

The shuffle works **within one record**. Variable-length framing still advances serially. Extracting values from vector registers costs instructions, and a sparse projection reaches this code infrequently. The hint applies to every one-shot replay frame with more than 512 bytes remaining at its length prefix. The guard keeps the address inside the input even at end of stream. A hardware prefetcher may already be fetching those lines. Chunked replay never speculates past the caller's buffer.

## Recheck the generated readers

From this directory, set `HEADERS` to the dispatch build's header directory containing `table/`. Use a fresh output path.

```sh
WORK=$(mktemp -d)
python3 generate.py --headers "$HEADERS" --out "$WORK/packed"
python3 check.py --headers "$WORK/packed" --cxx g++ --manifest "$WORK/gcc.json"
python3 check.py --headers "$WORK/packed" --cxx clang++-19 --sanitize --manifest "$WORK/clang.json"
cmp "$WORK/gcc.json" "$WORK/clang.json"
```

[The check](check.py) compiles all eight combinations against the [independent replay model](../../itch-comparison/dispatch/conformance/replay.cpp). Every transcript must match the [original reference](../../itch-comparison/dispatch/baseline/conformance.json), including truncations, fragmented inputs, malformed sizes, callback stops and repeated finish calls.

Sanitizer mode adds ASan, UBSan and [allocation-edge tests](edges.cpp). For all 23 known tags, these tests place lengths 0 through 64 in exact-size allocations and valid payloads at all 64 starting offsets. Separate BinaryFILE fragments of 511, 512 and 513 bytes exercise the prefetch boundary. Sanitizers check ordinary memory accesses. The address bound for the hint follows directly from its guard.
