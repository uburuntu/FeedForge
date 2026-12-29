# Checking strict replay at the skip boundary

The [guard](guard.cpp) compares one-shot BinaryFILE replay with the public frame-at-a-time APIs. A separate `binary_file_cursor` advances only after the previous frame has been handled. The [independent ITCH layout](../../tests/reference/itch50_oracle.hpp) checks standalone `decode_one` classification, wire type, actual size and expected size. The two fixed projections use the error policy for unknown types. The two paths must produce identical ordered typed events, including every projected field, and agree on all 12 scalar members of the [replay result](../../include/feedforge/result.hpp), including defaulted error details.

| Cases per projection | Input family | Failure it can expose |
|---:|---|---|
| 524,288 | Every 16-bit prefix, both complete and one byte short, for A, E, S and an unknown tag | Early length narrowing, treating a partial frame as a decode error, marker handling |
| 49,152 | Every byte tag at lengths 1–64, then with either 256 or 65,280 added to those lengths | High-byte aliases, incorrect selection or skipped-size checks, signed indexing |
| 195,840 | Every byte tag × lengths 1–255 in spans of 256, 257 and 258 bytes | Changes at entry to the guarded loop |
| 2,237 | Every truncation of a mixed stream, including all known tags, a run of 40 skips, an execution, a marker and one trailing byte | Offsets at a truncated tail or a fast-path boundary |
| 704 | All 64 starting alignments × stop indices 0–10 on that stream | Misaligned reads, stop accounting and callback order |
| 6 | First callback changes future input using a mutable alias | Interpreting a later frame before a callback can change its prefix, tag or projected field |
| 165 | Stop, wrong size, unknown type or marker with trailing data after 0–32 skips | Reading bytes beyond a terminal decision |

Short frames and stream truncations use exact-size allocations. In AddressSanitizer builds the terminal cases also poison the unread suffix **inside the span**. This catches instrumented loads that stay within the overall allocation while violating [stop semantics](../../docs/generated-api.md#strict-binaryfile-replay). The model and optimized replay share the field decoder. The separate [replay oracle](../itch-comparison/dispatch/conformance/replay.cpp) checks projected bytes independently and covers chunking.

To test one generated header set, run this from the study directory with `HEADERS` set to the directory containing `itch50_matches.hpp` and `feedforge/generated/nasdaq/itch50_order_events.hpp`.

```sh
work=$(mktemp -d)
for projection in orders matches; do
  flag=
  if [ "$projection" = matches ]; then flag=-DITCH_MATCHES; fi
  "${CXX:-g++}" -std=c++20 -O1 -g0 -fsanitize=address,undefined \
      -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie \
      $flag -I "$HEADERS" -I ../../include guard.cpp -o "$work/$projection" &&
      "$work/$projection" || exit 1
done
```

Each successful executable prints `772392 replay checks passed`. These checks run separately from timing.
