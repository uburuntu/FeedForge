# A per-locate match callback

The [activity callback](activity.hpp) models a single-threaded feed monitor. After replay, it can answer how many messages and shares arrived through each of three paths for a given stock locate, and which match the monitor saw last. The decoder supplies five values per selected message. The tag chooses the counters, the locate indexes the state, and the timestamp, share quantity and match number supply the update.

Each row is exactly 64 bytes and aligned to 64 bytes. All eight entries are unsigned 64-bit integers.

| Word | Contents | Update |
|---|---|---|
| 0–1 | Order Executed (E) | Add one message and its executed shares |
| 2–3 | Order Executed With Price (C) | Add one message and its executed shares |
| 4–5 | Trade (P) | Add one message and its traded shares |
| 6–7 | Last timestamp in ns and match number | Overwrite both for every selected message |

The callback uses arrival order. Even if the timestamp goes backward, as it can when a synthetic stream repeats, the last message wins. Counts and quantities accumulate modulo 2⁶⁴. An unselected message updates no row. Separate counters preserve the source type. This projection omits printability, prices, cross trades and broken trade corrections. Adding these counters would not give consolidated trading volume. The monitor also cannot reconstruct the order book.

## Memory footprint

The row array always allocates 4 MiB before replay. A 16-bit index reaches any of the 65,536 rows with one direct lookup and no allocation, hashing or synchronization. The two extreme locates, 0 and 65,535, are valid *array indices* in the stress inputs. The experiment makes no assumption that an exchange assigns every such identifier to a stock.

Restricting selected messages to 64 locates touches at most 4 KiB of row data. Spreading them across the full domain can touch up to 4 MiB. Multiply the distinct selected locate count by 64 to obtain the row bytes actually addressed in a full scan. A sparse stream can touch far fewer rows than the addressable capacity. This metric excludes the wire stream, generated code, tables and timing buffers. It describes locality demand and cannot determine a hardware cache miss rate.

## Independent check

The [Python oracle](oracle.py) uses the [wire reference](../itch-comparison/reference.py) in two ways. One reader computes the original four ordered observer words for a single scan. A separate reader extracts a 21-byte record for each selected message. Python groups those records by locate and computes the row values for one pass, then scales only the six additive counters by the number of complete scans. The last timestamp and match number remain unchanged across identical repetitions.

After the scan, C++ folds all rows in ascending locate order, including empty rows. It consumes the eight integer values above in order. The accumulator starts at `0xcbf29ce484222325`. Each step XORs the next integer into the accumulator, then multiplies by `0x100000001b3` modulo 2⁶⁴. Python checks the same digest. No padding bytes or host byte order enter the calculation.

The digest checks the final state. Different histories can produce that same state. The [offline tests](test_oracle.py) demonstrate this distinction, exercise field limits, repeated scans, empty and skipped streams, malformed framing and out-of-order timestamps, and verify example digests using modular exponentiation to jump over empty rows.

```sh
python3 -m unittest -q test_oracle
```
