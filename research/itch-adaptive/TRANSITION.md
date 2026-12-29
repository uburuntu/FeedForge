# Replay checks across changes in selection rate

[transition.cpp](transition.cpp) adds **914 checks per generated header and compiler** to the [short-input coverage](../itch-sparse/GUARDS.md). Each replay is compared with the frame-at-a-time API. The [original oracle](../itch-sparse/guard.cpp) compares 12 summary and error fields and every typed event in order. An independent ITCH layout validates each standalone decode decision.

## Two directions, seven boundaries

The tests alternate three 128 KiB phases in each direction, starting sparse or dense. Both projections emit the same fraction of events on the base patterns. Every 8 KiB ends with a 14-byte system event followed by a 33-byte execution, including their length prefixes.

| 8 KiB pattern | Body counts before the final S and E | Selected frames |
|---|---|---:|
| Sparse | 88 S, 89 B, 97 I | 1 / 276 |
| Dense | 67 E, 69 C, 72 P | 209 / 210 |

At offsets of 8, 16, 32, 64, 128, 256 and 384 KiB, replace the 47-byte ending with a 46-byte P or a 48-byte H and B pair, or leave it intact. A new frame then starts one byte before, exactly at, or one byte after the boundary. The first placement splits its two-byte length prefix across the boundary. These offsets exercise input geometry independently of how the policy counts windows. A passing replay checks observable behavior and cannot by itself establish which mode executed.

| Checks | Coverage |
|---:|---|
| 2 | Both unmodified three-phase streams |
| 546 | 2 directions × 7 boundaries × 3 placements × 13 exact buffer sizes, including cuts inside a prefix or payload and around the 257-byte guard |
| 294 | The same 42 placements × 7 terminal cases. Stop on a delivery, reject an unknown tag, reject wrong lengths for selected and skipped tags, reject a 275-byte alias of a 19-byte tag, accept a final marker and reject trailing bytes after a marker |
| 70 | 2 directions × 7 boundaries × 5 callback mutations |
| 2 | An uninterrupted run of skips covering at least 384 KiB, followed by delivery and either completion or callback stop |

## Callback ordering

The execution ending at each boundary triggers a change to the next length, tag, or a field in a later execution. Changing A to C preserves the exact size and makes the matches projection emit an extra event. The orders projection must change the event type. The reference replays the already modified suffix, which leaves its prefix unchanged.

With AddressSanitizer enabled, the suffix stays poisoned until that execution callback runs. The callback unpoisons it and writes through a mutable alias. Terminal cases also poison the unread bytes after a stop, decode failure or premature end marker. This catches instrumented reads that would cross a callback or termination boundary. Run with the same C++20, ASan, UBSan and projection flags as the sparse guards. A successful invocation prints `914 transition checks passed`.
