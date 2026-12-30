# Paired ITCH streams for callback locality

Each marker-free BinaryFILE fragment contains **131,072 messages in 4,718,592 bytes**. The [generator](tapes.py) reproduces three [prior sweeps](../itch-sparse/cases.py) and checks their hashes against the [original manifest](../itch-sparse/references.json). The dense stream selects every message, the mixed stream selects half and the sparse stream selects about 2.62%. Only E, C and P trigger a callback.

## Change the state addresses while keeping the frame layout

Generate one SplitMix64 word per **input frame** with a separate seed, `0x4C4F43415445`. Restart this sequence for every stream. Advancing through skips means a given frame number gets the same candidate key at every selection rate. In selected payloads, overwrite only the two-byte big-endian Stock Locate at offsets 1 and 2. Leave skipped frames untouched.

- **Wide** uses the low 16 bits, spanning 0–65,535.
- **Hot** uses the low 6 bits of the same word, spanning 0–63.

A paired comparison preserves each record's length, alignment, type, timestamp, shares and match number. The synthetic keys include zero and use the full wire range as a stress test. They have no real symbol mapping, trading-day continuity or exchange-directory semantics. Changing the key distribution changes both locality and the frequency of repeated updates to the same state. It also changes the values passed to the uniform observer.

## How much state receives updates?

The [activity callback](ACTIVITY.md) uses a 64-byte entry per key. The full 65,536-entry allocation spans 4 MiB for both localities. Count the unique entries actually updated over a complete pass.

| Selection | Events | Hot keys | Hot bytes | Wide keys | Wide bytes |
|---|---:|---:|---:|---:|---:|
| Dense | 131,072 | 64 | 4,096 | 56,749 | 3,631,936 |
| Mixed | 65,536 | 64 | 4,096 | 41,484 | 2,654,976 |
| Sparse | 3,434 | 64 | 4,096 | 3,360 | 215,040 |

Repeated passes use the same records. The wide sparse stream touches far fewer entries than the dense stream, scattered across the same address range. These byte counts exclude input, code, samples and other memory. They cannot establish cache residency, hardware misses or the cost of an individual miss.

The [frozen manifest](tapes.json) pins both source and rewritten input digests. The [tests](test_tapes.py) walk every frame in lockstep, including skipped records, to verify unchanged bytes and common per-position keys. Run `python3 -m unittest -q test_tapes` from this directory.
