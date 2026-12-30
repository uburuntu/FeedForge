# Larger callbacks on sparse Clang inputs

[Main results](RESULTS.md) · [Raw data](sparse.zip)

We added this diagnostic after the main study. It cannot upgrade an original miss.
It reuses the same executables, inputs and [timing rules](PROTOCOL.md), removing
Reorder and using all six permutations of the remaining paths in each session.
Each entry lists the session ratios, their median and wins out of 18. Lower is faster.

| Observer / input | Inline vs v1.1 | Inline vs itch-book |
|---|---|---|
| matches / 2019-12-30-shuffled | 0.920 · 1.017 · 1.042 → **1.017×** (10) | 0.564 · 0.664 · 0.543 → **0.564×** (16) |
| varied / 2019-12-30-shuffled | 0.838 · 1.143 · 0.836 → **0.838×** (12) | 0.537 · 0.854 · 0.655 → **0.655×** (16) |
| activity / 2019-12-30-shuffled | 0.839 · 0.895 · 0.946 → **0.895×** (12) | 0.594 · 0.554 · 0.855 → **0.594×** (18) |
| matches / 2019-08-30-shuffled | 1.013 · 1.118 · 1.145 → **1.118×** (4) | 0.636 · 0.701 · 0.891 → **0.701×** (16) |
| varied / 2019-08-30-shuffled | 0.886 · 0.924 · 0.835 → **0.886×** (11) | 0.609 · 0.601 · 0.633 → **0.609×** (18) |
| activity / 2019-08-30-shuffled | 0.844 · 0.920 · 0.921 → **0.920×** (15) | 0.635 · 0.618 · 0.748 → **0.635×** (18) |

- Session 1 on CPU 1 had 37.3% stolen ticks and 108/108 flagged processes.
- Session 2 on CPU 3 had 40.1% stolen ticks and 108/108 flagged processes.
- Session 3 on CPU 1 had 37.6% stolen ticks and 107/108 flagged processes.
