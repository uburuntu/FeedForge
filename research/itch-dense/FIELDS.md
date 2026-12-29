# Independent checks for the matches projection

[fields.cpp](fields.cpp) constructs BinaryFILE frames from numeric fixtures, writes the values in big-endian order and checks the receiving C++ overload against the original numbers. It calls only one-shot replay. The expected callback sequence and summary use neither the generated field readers nor the timed observer.

The [matches pipeline](../itch-comparison/narrow.toml) emits three distinct event types. The four projected values occupy 160 bits. The table gives zero-based half-open byte ranges within each payload, including its tag at offset zero.

| Tag | Payload bytes | Locate | Timestamp | Shares | Match number | Expected overload |
|---|---:|---|---|---|---|---|
| E | 31 | [1, 3) | [5, 11) | [19, 23) | [23, 31) | `execution` |
| C | 36 | [1, 3) | [5, 11) | [19, 23) | [23, 31) | `priced_execution` |
| P | 44 | [1, 3) | [5, 11) | [20, 24) | [36, 44) | `trade` |

## Coverage

Each case checks typed callbacks in order and all twelve scalar members of the replay result, including offsets and error details. Each group runs with the start of the first frame at all 64 byte offsets in a cache line.

| Group | Construction | Replay calls |
|---|---|---:|
| Selected bits | 3 tags × 322 bit patterns × 2 patterns in unrequested bytes × 2 stop policies × 64 offsets | 247,296 |
| Consecutive callbacks | 27 ordered triples of E, C and P × 4 stop positions including no stop × 64 offsets | 6,912 |
| Invalid sizes | 4 tags × 6 invalid payload lengths × 64 offsets | 1,536 |
| **Total per build** | | **255,744** |

- The first event walks a single one and then a single zero through all 160 bits, including the high bit of each field. Two uniform values complete the set. A complementary pattern in unrequested bytes helps catch incorrect masks and offsets. Eight following events keep the first record away from the tail. The sink either stops immediately or continues through the zero marker.
- The triples appear between two leading and eight trailing A records. A and C each occupy 36 payload bytes. Some pairs differ only in the discriminator. The sink stops at each possible callback in turn, or consumes the entire marker-free fragment.
- After a C event and two A skips, a malformed E, C, P or A has a length of one, one below or above its correct size, its correct size plus 256, or either other legal size from the set of 31, 36 and 44. The frame is present in full. The decoder must report its exact tag and size error without dispatching the invalid record.

These are structural tests. Some field values deliberately exceed what a real exchange would emit. Complementing unused bytes checks that those changes leave output invariant. It cannot detect a load whose unwanted bits are always discarded. The [boundary tests](../itch-sparse/GUARDS.md) and [transition tests](../itch-adaptive/TRANSITION.md) separately exercise truncations, terminal reads and mutation of future input.
