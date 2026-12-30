# How the symbol working set changes

Each [stream](streams.py) contains 131,072 complete ITCH frames in 4,718,592 bytes. A pass has 2,048 calls of 64 frames. Only Order Executed (E), Order Executed With Price (C) and Trade (P) trigger the activity callback.

The two stationary controls reproduce the [previous dense tapes](../itch-latency/TAPES.md) byte for byte. All six fully selected streams keep the same tags, order, frame boundaries, quantities, timestamps and match numbers. Only the two Stock Locate bytes in a selected payload can change. The final two streams use the previous 50% and 2.62% selection mixes, preserving all unselected records.

## Workloads

Hot and wide label the target key distribution in each call. All alternating streams start hot. Each row counts selected events by target distribution and distinct state rows touched over one full pass.

| Stream | Pattern in calls | Hot events | Wide events | Distinct rows |
|---|---|---:|---:|---:|
| `hot` | Fixed 64 adjacent keys | 131,072 | 0 | 64 |
| `wide` | Uniform over 65,536 possible keys | 0 | 131,072 | 56,749 |
| `rotate` | New 64 scattered keys every 128 calls | 131,072 | 0 | 1,024 |
| `slow` | 128 hot, 128 wide | 65,536 | 65,536 | 41,382 |
| `fast` | 4 hot, 4 wide | 65,536 | 65,536 | 41,516 |
| `skew` | 64 mostly hot, 64 mostly wide | 65,536 | 65,536 | 37,880 |
| `mixed` | As in slow, 50% selected | 32,743 | 32,793 | 25,843 |
| `sparse` | As in slow, 2.62% selected | 1,707 | 1,727 | 1,772 |

At 64 bytes per row, both adjacent and scattered hot sets occupy 4 KiB of row data. Scattered keys can touch more pages and map multiple rows to the same cache set. A policy based on the numerical size of a locate could misclassify `rotate` throughout. The 16 disjoint sets also exercise replacement of one hot set by another.

The slow and fast patterns reuse the same scattered hot set. Their hot intervals last 8,192 and 256 frames respectively. Shortening the interval makes detection delay more consequential. The selection controls retain the slow schedule in **input frames**. Sparse traffic gives the policy fewer updates to learn from, including 352 calls without any matches per pass.

## Reproduce each key

1. Take the [wide input](../itch-latency/tapes.py) for the selection rate. The wide key is shared at each selected frame position across rates. Its low six bits index the 64 hot keys.
2. For scattered keys, draw the low 16 bits of SplitMix64 words seeded with `0x50414C45545445`. Keep the first 1,024 unique keys in draw order and split them into 16 sets of 64. Use the first set for slow, fast, mixed and sparse. Rotate and skew advance to another set every 128 calls.
3. In skew, each 128-call pair of phases shares the same scattered set. Independently draw one SplitMix64 word per frame with seed `0x534B4557`. Use the wide key when the remainder modulo 100 is below 5 in the hot phase or 80 in the wide phase. This selects the wide source 3,259 and 52,422 times respectively out of 65,536 draws per phase type. A wide key can coincide with a scattered key.

The [tests](test_streams.py) pin all eight SHA-256 hashes, restore the original frames by undoing just the selected locate edits, and reconstruct the mappings from the emitted bytes. Run `python3 -m unittest -q test_streams` in this directory.

The synthetic keys exercise the full 16-bit domain, including zero. A target label describes how the generator drew a key. It does not establish whether a load hits cache or whether a prefetch helps. The traces repeat exactly, align phase changes with call boundaries and have no trading-day or arrival-time semantics.
