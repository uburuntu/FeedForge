# Dense matches controls

Each synthetic stream contains 131,072 valid ITCH frames and emits 131,072 typed events. E is an execution, C an execution with price and P a non-cross trade. The [matches projection](../itch-comparison/narrow.toml) reads stock locate, timestamp, shares and match number from each. These fields occupy identical offsets in E and C. In P, shares and match number move.

| Input | E | C | P | Framed bytes | Tag changes |
|---|---:|---:|---:|---:|---:|
| `rate-10000` | 87,384 | 21,841 | 21,847 | 4,718,592 | 65,616 |
| `repeat` | 87,384 | 21,841 | 21,847 | 4,718,592 | 65,470 |
| `cluster` | 87,384 | 21,841 | 21,847 | 4,718,592 | 3,071 |
| `equal` | 43,691 | 43,691 | 43,690 | 5,111,801 | 87,448 |
| `trades` | 0 | 0 | 131,072 | 6,029,312 | 0 |

A tag change counts a different type on two consecutive frames within one pass. It cannot measure branch prediction.

- **Repeat the original mix.** The [previous sweep](../itch-sparse/cases.py) rounds a 4:1:1 mixture to keep exactly 36 bytes per frame on average. A fresh deterministic seed changes both the permutation and field values in `repeat`.
- **Change order alone.** Within each consecutive block of 128 frames from `repeat`, `cluster` stably sorts complete records by tag. Every field travels with its message. This also changes alignment and the sequence of observed values.
- **Balance the three tags.** `equal` increases the fraction of P and makes E less dominant. This changes both the mix of field offsets and total bytes.
- **Exercise only the alternative offsets.** `trades` fixes the tag to P while changing projected values. Each frame is 46 bytes including the length prefix. A decoder cannot gain from recognizing an E or C prefix on this input.

Compare paths within each row. Only `repeat` and `cluster` share the exact record population. A different seed tests sensitivity to the synthetic generator and does not establish performance on a real exchange capture.

The [generator](populations.py) uses the common [fixtures and field variation](../itch-comparison/corpus.py). An [independent Python parser](../itch-comparison/reference.py) checks framing and layout, projects each event and computes the observer words from the wire bytes. The [frozen references](populations.json) pin the four new inputs, histograms, observer values and ordered trace digests. The [earlier references](../itch-sparse/references.json) pin `rate-10000`.
