# Sensitivity to longer timing windows

[Original results](RESULTS.md) · [Raw data](sustained.zip)

After the first session, we chose the three primary Clang cases and two
early preservation misses. This follow-up uses the **same executables**
and raises the calibration target from 6 to 50 ms. The warning floor rises
from 3 to 25 ms. Each of three sessions uses all six permutations of Replay,
Default and itch-book, in randomized blocks. Each trial has one warm-up and
five recorded batches. The selection was informed by earlier data. These
18 pairs per comparison cannot replace or upgrade the original screens.

Ratios are Replay divided by its control. Each cell lists the three paired
wall-time ratios, their median and the count of faster pairs. Lower is better.
The thread clock is recorded as a diagnostic. All 270 processes are retained.

| Workload | vs Default | vs itch-book |
|---|---|---|
| clang / matches / 2019-12-30-shuffled | 0.335 · 0.287 · 0.322 → **0.322×** (18/18) | 0.747 · 0.975 · 0.662 → **0.747×** (14/18) |
| clang / matches / 2019-08-30-shuffled | 0.291 · 0.322 · 0.320 → **0.320×** (18/18) | 0.788 · 0.794 · 0.768 → **0.788×** (14/18) |
| clang / matches / rate-10000 | 0.360 · 0.250 · 0.325 → **0.325×** (18/18) | 0.593 · 0.480 · 0.630 → **0.593×** (17/18) |
| clang / activity / rate-10000 | 0.950 · 0.995 · 0.942 → **0.950×** (9/18) | 1.096 · 0.731 · 1.251 → **1.096×** (6/18) |
| gcc / orders / 2019-12-30-shuffled | 1.055 · 1.123 · 0.791 → **1.055×** (9/18) | 0.916 · 0.982 · 0.812 → **0.916×** (10/18) |

- Session 1 on CPU 4 had 52.9% stolen ticks and 86/90 processes with timing warnings.
- Session 2 on CPU 0 had 51.4% stolen ticks and 84/90 processes with timing warnings.
- Session 3 on CPU 2 had 47.2% stolen ticks and 80/90 processes with timing warnings.
