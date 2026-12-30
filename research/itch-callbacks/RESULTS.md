# Replay with larger callbacks

[Trial design](PROTOCOL.md) · [All raw records](measurements.zip) · [Measured source](https://github.com/uburuntu/FeedForge/tree/d8b616e0c0bb933f054e74540193ae780687e305)

Each row compares the same synthetic bytes with one observer. Ratios are paired within execution blocks. Lower is faster. Values are **wall ns per input frame**, summarized by the median of the three session medians. The ratios use the paired measurements, so they may differ from the quotient of these rounded values.

| Compiler / callback / input | v1.1 | itch-book | Inline | Reorder |
|---|---:|---:|---:|---:|
| clang / activity / hot | 9.363 | 8.851 | 7.172 | 6.424 |
| clang / activity / rate-10000 | 14.122 | 9.241 | 7.906 | 7.249 |
| clang / activity / trade-heavy | 11.030 | 10.357 | 8.130 | 8.788 |
| clang / activity / wide | 77.146 | 64.588 | 52.448 | 52.729 |
| clang / matches / 2019-08-30-shuffled | 2.866 | 4.419 | 2.984 | 2.653 |
| clang / matches / 2019-12-30-shuffled | 2.878 | 4.026 | 2.985 | 2.978 |
| clang / matches / rate-0 | 1.846 | 2.764 | 1.763 | 1.809 |
| clang / matches / rate-10000 | 3.883 | 7.801 | 3.480 | 3.573 |
| clang / varied / rate-10000 | 9.438 | 8.057 | 6.231 | 5.631 |
| clang / varied / trade-heavy | 7.203 | 7.155 | 5.329 | 6.318 |
| gcc / activity / rate-10000 | 7.882 | 11.901 | 7.519 | 7.974 |
| gcc / activity / trade-heavy | 7.877 | 11.267 | 8.158 | 8.357 |
| gcc / matches / 2019-08-30-shuffled | 2.447 | 3.212 | 2.482 | 2.728 |
| gcc / matches / 2019-12-30-shuffled | 2.407 | 3.456 | 2.519 | 2.540 |
| gcc / matches / rate-0 | 1.411 | 2.174 | 1.426 | 1.483 |
| gcc / matches / rate-10000 | 5.889 | 9.109 | 6.128 | 5.959 |
| gcc / varied / rate-10000 | 6.361 | 10.471 | 6.129 | 6.523 |
| gcc / varied / trade-heavy | 6.063 | 10.291 | 5.981 | 6.010 |

## Within each session

Each cell shows three session ratios, their median, then wins out of 24. **L** meets the 5% lead and win-count criteria. **P** stays within the 5% limit. **M** misses that limit at least once. Only the comparisons identified in the protocol are decision criteria.

### Inline

| Compiler / callback / input | vs v1.1 | vs itch-book |
|---|---|---|
| clang / activity / hot | 0.767 · 0.804 · 0.779 → **0.779×** (20) L | 0.740 · 0.860 · 0.873 → **0.860×** (18) L |
| clang / activity / rate-10000 | 0.635 · 0.618 · 0.736 → **0.635×** (21) L | 0.821 · 0.843 · 0.875 → **0.843×** (21) L |
| clang / activity / trade-heavy | 0.742 · 0.849 · 0.705 → **0.742×** (22) L | 0.665 · 0.797 · 0.760 → **0.760×** (23) L |
| clang / activity / wide | 0.655 · 0.611 · 0.651 → **0.651×** (22) L | 0.861 · 0.695 · 0.823 → **0.823×** (20) L |
| clang / matches / 2019-08-30-shuffled | 0.950 · 1.091 · 0.799 → **0.950×** (13) M | 0.629 · 0.669 · 0.650 → **0.650×** (22) L |
| clang / matches / 2019-12-30-shuffled | 1.060 · 1.135 · 0.900 → **1.060×** (12) M | 0.801 · 0.786 · 0.650 → **0.786×** (22) L |
| clang / matches / rate-0 | 0.936 · 1.016 · 0.962 → **0.962×** (15) P | 0.646 · 0.655 · 0.680 → **0.655×** (24) L |
| clang / matches / rate-10000 | 0.903 · 0.942 · 0.930 → **0.930×** (18) L | 0.475 · 0.522 · 0.380 → **0.475×** (24) L |
| clang / varied / rate-10000 | 0.736 · 0.693 · 0.661 → **0.693×** (21) L | 0.879 · 0.784 · 0.884 → **0.879×** (19) L |
| clang / varied / trade-heavy | 0.780 · 0.756 · 0.830 → **0.780×** (20) L | 0.785 · 0.752 · 0.710 → **0.752×** (21) L |
| gcc / activity / rate-10000 | 0.893 · 1.046 · 1.007 → **1.007×** (11) P | 0.635 · 0.726 · 0.680 → **0.680×** (22) L |
| gcc / activity / trade-heavy | 0.857 · 1.033 · 1.031 → **1.031×** (10) P | 0.665 · 0.727 · 0.741 → **0.727×** (23) L |
| gcc / matches / 2019-08-30-shuffled | 0.917 · 0.981 · 0.998 → **0.981×** (13) P | 0.709 · 0.751 · 0.744 → **0.744×** (22) L |
| gcc / matches / 2019-12-30-shuffled | 1.037 · 1.076 · 0.956 → **1.037×** (10) M | 0.716 · 0.952 · 0.655 → **0.716×** (19) P |
| gcc / matches / rate-0 | 1.003 · 0.997 · 0.993 → **0.997×** (12) P | 0.674 · 0.656 · 0.640 → **0.656×** (23) L |
| gcc / matches / rate-10000 | 1.053 · 1.027 · 1.026 → **1.027×** (8) M | 0.708 · 0.646 · 0.690 → **0.690×** (23) L |
| gcc / varied / rate-10000 | 0.951 · 0.972 · 0.917 → **0.951×** (14) P | 0.567 · 0.640 · 0.575 → **0.575×** (24) L |
| gcc / varied / trade-heavy | 1.028 · 1.035 · 0.956 → **1.028×** (12) P | 0.667 · 0.641 · 0.611 → **0.641×** (22) L |

### Reorder

| Compiler / callback / input | vs v1.1 | vs itch-book | vs Inline |
|---|---|---|---|
| clang / activity / hot | 0.684 · 0.648 · 0.634 → **0.648×** (22) L | 0.749 · 0.707 · 0.728 → **0.728×** (21) L | 0.919 · 0.818 · 0.780 → **0.818×** (18) L |
| clang / activity / rate-10000 | 0.664 · 0.602 · 0.765 → **0.664×** (22) L | 0.835 · 0.805 · 0.769 → **0.805×** (20) L | 0.988 · 0.922 · 0.910 → **0.922×** (15) P |
| clang / activity / trade-heavy | 0.913 · 0.978 · 0.656 → **0.913×** (18) P | 0.843 · 0.883 · 0.698 → **0.843×** (19) L | 1.235 · 1.130 · 0.980 → **1.130×** (7) M |
| clang / activity / wide | 0.580 · 0.757 · 0.678 → **0.678×** (21) L | 0.730 · 0.806 · 0.753 → **0.753×** (17) P | 0.838 · 1.294 · 0.957 → **0.957×** (13) M |
| clang / matches / 2019-08-30-shuffled | 1.005 · 0.990 · 0.852 → **0.990×** (13) P | 0.566 · 0.594 · 0.622 → **0.594×** (24) L | 0.912 · 0.890 · 1.012 → **0.912×** (17) P |
| clang / matches / 2019-12-30-shuffled | 1.035 · 1.032 · 0.887 → **1.032×** (11) P | 0.756 · 0.799 · 0.599 → **0.756×** (23) L | 0.891 · 0.992 · 1.044 → **0.992×** (12) P |
| clang / matches / rate-0 | 0.989 · 1.006 · 0.928 → **0.989×** (13) P | 0.644 · 0.652 · 0.642 → **0.644×** (24) L | 1.047 · 1.000 · 0.980 → **1.000×** (10) P |
| clang / matches / rate-10000 | 0.961 · 0.906 · 0.916 → **0.916×** (19) P | 0.486 · 0.497 · 0.412 → **0.486×** (24) L | 1.027 · 0.972 · 1.009 → **1.009×** (12) P |
| clang / varied / rate-10000 | 0.622 · 0.646 · 0.686 → **0.646×** (22) L | 0.728 · 0.772 · 0.782 → **0.772×** (21) L | 0.841 · 0.974 · 0.947 → **0.947×** (16) P |
| clang / varied / trade-heavy | 0.819 · 0.890 · 0.971 → **0.890×** (20) P | 0.848 · 0.861 · 0.962 → **0.861×** (18) P | 1.100 · 1.150 · 1.105 → **1.105×** (6) M |
| gcc / activity / rate-10000 | 0.889 · 1.012 · 0.927 → **0.927×** (16) P | 0.624 · 0.719 · 0.613 → **0.624×** (23) L | 0.979 · 1.025 · 0.965 → **0.979×** (14) P |
| gcc / activity / trade-heavy | 0.925 · 1.231 · 0.989 → **0.989×** (12) M | 0.711 · 0.934 · 0.679 → **0.711×** (22) L | 1.086 · 1.225 · 0.953 → **1.086×** (9) M |
| gcc / matches / 2019-08-30-shuffled | 1.114 · 0.981 · 1.038 → **1.038×** (10) M | 0.753 · 0.819 · 0.773 → **0.773×** (19) L | 1.205 · 0.998 · 1.013 → **1.013×** (10) M |
| gcc / matches / 2019-12-30-shuffled | 1.003 · 1.149 · 1.028 → **1.028×** (8) M | 0.683 · 0.847 · 0.797 → **0.797×** (19) L | 1.018 · 0.941 · 1.130 → **1.018×** (13) M |
| gcc / matches / rate-0 | 1.024 · 0.999 · 0.993 → **0.999×** (9) P | 0.678 · 0.671 · 0.648 → **0.671×** (23) L | 1.013 · 1.000 · 0.984 → **1.000×** (13) P |
| gcc / matches / rate-10000 | 1.042 · 1.014 · 0.974 → **1.014×** (11) P | 0.660 · 0.672 · 0.643 → **0.660×** (23) L | 0.984 · 1.027 · 0.981 → **0.984×** (11) P |
| gcc / varied / rate-10000 | 0.967 · 1.014 · 1.035 → **1.014×** (10) P | 0.619 · 0.613 · 0.647 → **0.619×** (24) L | 1.046 · 1.029 · 1.067 → **1.046×** (7) M |
| gcc / varied / trade-heavy | 1.064 · 0.953 · 1.024 → **1.024×** (11) M | 0.667 · 0.578 · 0.684 → **0.667×** (22) L | 1.014 · 0.916 · 1.112 → **1.014×** (11) M |

## Identical-binary control

These additional pairs run the same Clang v1.1 executable twice per block. The ratio divides the first process by the second. Any apparent difference includes scheduling and order effects.

- Matches — 1.000 · 0.981 · 0.998 → **0.998×** (13) P
- Varied — 1.092 · 1.035 · 1.006 → **1.035×** (8) M
- Activity — 0.880 · 0.989 · 0.945 → **0.945×** (13) P

## Inline diagnostics

Medians of paired session ratios. The lower tail uses the third-smallest wall time among the 15 scans in each process. Neither diagnostic changes a screen.

| Compiler / callback / input | Thread CPU vs v1.1 | Thread CPU vs itch-book | Lower tail vs v1.1 | Lower tail vs itch-book |
|---|---:|---:|---:|---:|
| clang / activity / hot | 0.779× | 0.860× | 0.772× | 0.844× |
| clang / activity / rate-10000 | 0.635× | 0.843× | 0.727× | 0.845× |
| clang / activity / trade-heavy | 0.742× | 0.759× | 0.742× | 0.760× |
| clang / activity / wide | 0.651× | 0.823× | 0.674× | 0.754× |
| clang / matches / 2019-08-30-shuffled | 0.951× | 0.650× | 0.967× | 0.710× |
| clang / matches / 2019-12-30-shuffled | 1.061× | 0.787× | 1.017× | 0.720× |
| clang / matches / rate-0 | 0.961× | 0.657× | 1.004× | 0.678× |
| clang / matches / rate-10000 | 0.929× | 0.476× | 0.922× | 0.496× |
| clang / varied / rate-10000 | 0.695× | 0.881× | 0.766× | 0.872× |
| clang / varied / trade-heavy | 0.780× | 0.752× | 0.762× | 0.753× |
| gcc / activity / rate-10000 | 1.007× | 0.681× | 0.967× | 0.678× |
| gcc / activity / trade-heavy | 1.018× | 0.729× | 0.994× | 0.724× |
| gcc / matches / 2019-08-30-shuffled | 0.981× | 0.747× | 1.018× | 0.760× |
| gcc / matches / 2019-12-30-shuffled | 1.037× | 0.711× | 1.034× | 0.806× |
| gcc / matches / rate-0 | 0.998× | 0.656× | 0.998× | 0.687× |
| gcc / matches / rate-10000 | 1.028× | 0.691× | 1.047× | 0.683× |
| gcc / varied / rate-10000 | 0.952× | 0.575× | 0.972× | 0.616× |
| gcc / varied / trade-heavy | 1.030× | 0.640× | 0.987× | 0.612× |

## Machine and timing quality

AMD EPYC 9V74 80-Core Processor

Session 1 on CPU 1 had 37.4% stolen ticks, 619/624 flagged processes and 0 throttled cgroup periods (0 µs).

Session 2 on CPU 1 had 35.1% stolen ticks, 616/624 flagged processes and 0 throttled cgroup periods (0 µs).

Session 3 on CPU 1 had 35.8% stolen ticks, 617/624 flagged processes and 0 throttled cgroup periods (0 µs).

## Persistent activity

The table has 65,536 rows of 64 bytes. Each digest includes all rows after 18 complete replays, including setup and warm-up.

- rate-10000 — 8,000 distinct rows, digest `4f87973bc0dff442`.
- trade-heavy — 8,000 distinct rows, digest `2453f55704d57771`.
- hot — 128 distinct rows, digest `847eba262bcd2d09`.
- wide — 56,621 distinct rows, digest `2f1004be7bf182e8`.

## Executable size

Whole-binary `.text` / `.rodata` in bytes.

| Compiler / callback | v1.1 | itch-book | Inline | Reorder |
|---|---:|---:|---:|---:|
| clang / activity | 9,297 / 2,548 | 8,049 / 1,080 | 9,025 / 2,548 | 9,025 / 2,548 |
| clang / matches | 8,225 / 2,538 | 7,377 / 1,072 | 8,225 / 2,538 | 8,225 / 2,538 |
| clang / varied | 8,817 / 2,538 | 7,617 / 1,072 | 8,593 / 2,538 | 8,593 / 2,538 |
| gcc / activity | 11,409 / 2,592 | 10,145 / 840 | 11,217 / 2,592 | 11,217 / 2,592 |
| gcc / matches | 10,641 / 2,592 | 9,601 / 840 | 10,641 / 2,592 | 10,641 / 2,592 |
| gcc / varied | 10,801 / 2,592 | 9,777 / 840 | 10,673 / 2,592 | 10,673 / 2,592 |
