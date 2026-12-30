# Adaptive visitor results

[Protocol](PROTOCOL.md) · [Raw records and symbol reports](measurements.zip) · [Measured revision](https://github.com/uburuntu/FeedForge/tree/0da50d4278c3d56511f4a5534561cf9a32317f62)

## Build decisions

Each adaptive executable matched the selected control byte for byte. The size columns give linked `.text` bytes. CPU seconds cover a single consumer compilation for the ordinary probe and one for the adaptive header. They exclude generation, inspection and linking.

| Compiler / observer | Selected | v1.1 | Forced | Adaptive | itch-book | Probe + final (s) |
|---|---|---:|---:|---:|---:|---:|
| clang-activity | inline | 9297 | 9025 | 9025 | 8049 | 5.19 + 4.16 |
| clang-matches | replay | 8225 | 8225 | 8225 | 7377 | 5.08 + 3.66 |
| clang-varied | inline | 8817 | 8593 | 8593 | 7617 | 5.23 + 4.04 |
| gcc-activity | replay | 11409 | 11217 | 11409 | 10145 | 6.33 + 3.26 |
| gcc-matches | replay | 10641 | 10641 | 10641 | 9601 | 7.36 + 6.39 |
| gcc-varied | replay | 10801 | 10673 | 10801 | 9777 | 6.73 + 4.31 |

## Adaptive wall time relative to each control

Lower is faster. Each entry shows three paired session ratios, their median and wins out of 24. **L** meets the 5% lead and win-count screen, **P** stays within 5%, and **M** misses preservation at least once. Only the specified primary comparisons decide the timing questions. The last column identifies the byte-identical control.

| Compiler / observer / input | vs v1.1 | vs itch-book | vs forced | Same bytes |
|---|---|---|---|---|
| clang / activity / 2019-08-30-shuffled | 0.998 · 0.947 · 1.147 → **0.998×** (11) M | 0.762 · 0.744 · 0.829 → **0.762×** (22) L | 0.998 · 1.066 · 1.201 → **1.066×** (10) M | forced |
| clang / activity / 2019-12-30-shuffled | 0.909 · 1.050 · 0.945 → **0.945×** (14) M | 0.703 · 0.796 · 0.690 → **0.703×** (21) L | 0.935 · 1.223 · 1.059 → **1.059×** (8) M | forced |
| clang / activity / hot | 0.780 · 0.808 · 0.774 → **0.780×** (22) L | 0.840 · 0.824 · 0.804 → **0.824×** (17) P | 0.968 · 1.073 · 0.976 → **0.976×** (14) M | forced |
| clang / activity / rate-10000 | 0.640 · 1.065 · 0.676 → **0.676×** (19) M | 0.775 · 0.924 · 0.785 → **0.785×** (19) L | 0.998 · 0.891 · 0.922 → **0.922×** (15) P | forced |
| clang / activity / trade-heavy | 0.853 · 0.848 · 0.731 → **0.848×** (18) L | 0.906 · 0.862 · 0.760 → **0.862×** (18) L | 1.100 · 1.062 · 0.997 → **1.062×** (9) M | forced |
| clang / activity / wide | 0.625 · 1.009 · 0.513 → **0.625×** (19) P | 0.834 · 1.054 · 0.751 → **0.834×** (16) M | 0.965 · 1.474 · 0.856 → **0.965×** (13) M | forced |
| clang / matches / 2019-08-30-shuffled | 0.998 · 1.109 · 1.063 → **1.063×** (9) M | 0.703 · 0.707 · 0.700 → **0.703×** (23) L | 0.975 · 1.010 · 1.009 → **1.009×** (11) P | v1.1 |
| clang / matches / 2019-12-30-shuffled | 0.880 · 1.288 · 0.935 → **0.935×** (12) M | 0.710 · 0.771 · 0.720 → **0.720×** (23) L | 0.924 · 1.123 · 0.998 → **0.998×** (10) M | v1.1 |
| clang / matches / rate-0 | 0.991 · 0.995 · 0.980 → **0.991×** (15) P | 0.688 · 0.647 · 0.574 → **0.647×** (24) L | 0.987 · 0.981 · 0.919 → **0.981×** (15) P | v1.1 |
| clang / matches / rate-10000 | 1.011 · 0.975 · 1.074 → **1.011×** (13) M | 0.520 · 0.531 · 0.582 → **0.531×** (24) L | 0.992 · 1.046 · 1.145 → **1.046×** (8) M | v1.1 |
| clang / varied / 2019-08-30-shuffled | 0.853 · 0.980 · 1.177 → **0.980×** (12) M | 0.566 · 0.661 · 0.694 → **0.661×** (21) L | 0.903 · 1.233 · 1.042 → **1.042×** (12) M | forced |
| clang / varied / 2019-12-30-shuffled | 0.956 · 0.922 · 0.969 → **0.956×** (15) P | 0.657 · 0.694 · 0.656 → **0.657×** (22) L | 1.076 · 1.052 · 1.023 → **1.052×** (11) M | forced |
| clang / varied / rate-10000 | 0.800 · 0.820 · 0.714 → **0.800×** (21) L | 0.863 · 0.864 · 0.819 → **0.863×** (17) P | 1.021 · 0.970 · 0.885 → **0.970×** (12) P | forced |
| clang / varied / trade-heavy | 0.685 · 0.824 · 0.817 → **0.817×** (22) L | 0.733 · 0.637 · 0.836 → **0.733×** (20) L | 0.985 · 1.020 · 0.852 → **0.985×** (12) P | forced |
| gcc / activity / 2019-08-30-shuffled | 1.141 · 0.963 · 1.043 → **1.043×** (10) M | 0.893 · 0.861 · 0.771 → **0.861×** (19) L | 1.227 · 1.105 · 0.868 → **1.105×** (11) M | v1.1 |
| gcc / activity / 2019-12-30-shuffled | 1.036 · 0.927 · 1.015 → **1.015×** (12) P | 0.848 · 0.745 · 0.835 → **0.835×** (19) L | 0.905 · 0.900 · 1.070 → **0.905×** (14) M | v1.1 |
| gcc / activity / rate-10000 | 0.929 · 1.037 · 1.082 → **1.037×** (11) M | 0.612 · 0.699 · 0.782 → **0.699×** (22) L | 0.938 · 1.115 · 1.107 → **1.107×** (10) M | v1.1 |
| gcc / activity / trade-heavy | 1.011 · 1.021 · 0.992 → **1.011×** (10) P | 0.729 · 0.664 · 0.739 → **0.729×** (22) L | 0.981 · 1.007 · 1.124 → **1.007×** (9) M | v1.1 |
| gcc / matches / 2019-08-30-shuffled | 0.982 · 1.177 · 1.025 → **1.025×** (11) M | 0.703 · 0.818 · 0.817 → **0.817×** (22) L | 0.878 · 1.282 · 0.999 → **0.999×** (10) M | v1.1 |
| gcc / matches / 2019-12-30-shuffled | 1.198 · 0.856 · 1.011 → **1.011×** (9) M | 0.827 · 0.782 · 0.805 → **0.805×** (21) L | 1.220 · 1.073 · 0.946 → **1.073×** (10) M | v1.1 |
| gcc / matches / rate-0 | 0.946 · 1.053 · 1.012 → **1.012×** (10) M | 0.657 · 0.688 · 0.598 → **0.657×** (24) L | 0.939 · 1.107 · 0.986 → **0.986×** (13) M | v1.1 |
| gcc / matches / rate-10000 | 0.999 · 0.973 · 0.933 → **0.973×** (15) P | 0.642 · 0.692 · 0.661 → **0.661×** (23) L | 0.903 · 1.003 · 0.892 → **0.903×** (17) P | v1.1 |
| gcc / varied / 2019-08-30-shuffled | 0.853 · 0.861 · 0.935 → **0.861×** (16) P | 0.746 · 0.779 · 0.826 → **0.779×** (21) L | 1.097 · 0.843 · 1.050 → **1.050×** (12) M | v1.1 |
| gcc / varied / 2019-12-30-shuffled | 1.095 · 0.842 · 0.908 → **0.908×** (17) M | 0.811 · 0.713 · 0.734 → **0.734×** (22) L | 1.081 · 0.805 · 0.969 → **0.969×** (15) M | v1.1 |
| gcc / varied / rate-10000 | 1.099 · 0.955 · 1.184 → **1.099×** (10) M | 0.702 · 0.652 · 0.823 → **0.702×** (21) L | 1.031 · 0.928 · 1.305 → **1.031×** (11) M | v1.1 |
| gcc / varied / trade-heavy | 1.122 · 1.063 · 0.999 → **1.063×** (10) M | 0.599 · 0.733 · 0.602 → **0.602×** (23) L | 0.967 · 1.071 · 0.928 → **0.967×** (13) M | v1.1 |

## Wall ns per input frame

Median of session medians, including skipped frames. Pairing happens before reduction in the table above, so dividing these rounded times can give different answers.

| Compiler / observer / input | v1.1 | Forced | itch-book | Adaptive |
|---|---:|---:|---:|---:|
| clang / activity / 2019-08-30-shuffled | 5.026 | 4.658 | 6.533 | 5.104 |
| clang / activity / 2019-12-30-shuffled | 5.302 | 4.602 | 6.555 | 4.856 |
| clang / activity / hot | 11.176 | 7.893 | 10.310 | 8.719 |
| clang / activity / rate-10000 | 13.476 | 9.078 | 12.218 | 8.270 |
| clang / activity / trade-heavy | 11.783 | 8.471 | 10.011 | 8.583 |
| clang / activity / wide | 81.581 | 58.275 | 65.739 | 53.908 |
| clang / matches / 2019-08-30-shuffled | 2.878 | 2.913 | 4.142 | 3.024 |
| clang / matches / 2019-12-30-shuffled | 3.230 | 3.060 | 4.042 | 3.061 |
| clang / matches / rate-0 | 1.873 | 1.850 | 2.678 | 1.842 |
| clang / matches / rate-10000 | 3.669 | 3.704 | 7.671 | 4.010 |
| clang / varied / 2019-08-30-shuffled | 2.904 | 2.914 | 4.602 | 3.046 |
| clang / varied / 2019-12-30-shuffled | 3.103 | 2.980 | 4.059 | 2.882 |
| clang / varied / rate-10000 | 8.850 | 7.024 | 8.480 | 6.813 |
| clang / varied / trade-heavy | 8.654 | 5.863 | 7.767 | 5.902 |
| gcc / activity / 2019-08-30-shuffled | 4.630 | 4.604 | 5.790 | 4.822 |
| gcc / activity / 2019-12-30-shuffled | 4.929 | 4.725 | 5.767 | 4.430 |
| gcc / activity / rate-10000 | 8.484 | 8.442 | 12.289 | 9.329 |
| gcc / activity / trade-heavy | 8.271 | 8.127 | 12.300 | 8.499 |
| gcc / matches / 2019-08-30-shuffled | 2.579 | 2.569 | 3.567 | 2.676 |
| gcc / matches / 2019-12-30-shuffled | 2.854 | 2.621 | 3.540 | 3.108 |
| gcc / matches / rate-0 | 1.510 | 1.553 | 2.353 | 1.478 |
| gcc / matches / rate-10000 | 6.870 | 7.283 | 10.137 | 6.834 |
| gcc / varied / 2019-08-30-shuffled | 3.104 | 2.746 | 3.552 | 2.753 |
| gcc / varied / 2019-12-30-shuffled | 3.008 | 2.759 | 3.662 | 2.582 |
| gcc / varied / rate-10000 | 6.140 | 5.908 | 10.001 | 6.594 |
| gcc / varied / trade-heavy | 6.564 | 6.858 | 10.503 | 6.644 |

## Timing diagnostics

Median paired ratios using thread CPU time or the third-fastest of 15 wall samples. Neither changes a primary result.

| Compiler / observer / input | CPU vs v1.1 | CPU vs itch-book | Low vs v1.1 | Low vs itch-book |
|---|---:|---:|---:|---:|
| clang / activity / 2019-08-30-shuffled | 0.970× | 0.763× | 0.968× | 0.721× |
| clang / activity / 2019-12-30-shuffled | 0.945× | 0.703× | 0.988× | 0.743× |
| clang / activity / hot | 0.781× | 0.825× | 0.774× | 0.866× |
| clang / activity / rate-10000 | 0.675× | 0.785× | 0.738× | 0.826× |
| clang / activity / trade-heavy | 0.850× | 0.863× | 0.776× | 0.786× |
| clang / activity / wide | 0.619× | 0.823× | 0.743× | 0.851× |
| clang / matches / 2019-08-30-shuffled | 1.064× | 0.701× | 1.049× | 0.719× |
| clang / matches / 2019-12-30-shuffled | 0.935× | 0.721× | 0.994× | 0.729× |
| clang / matches / rate-0 | 0.987× | 0.645× | 0.994× | 0.674× |
| clang / matches / rate-10000 | 1.010× | 0.530× | 1.005× | 0.536× |
| clang / varied / 2019-08-30-shuffled | 0.980× | 0.661× | 1.010× | 0.663× |
| clang / varied / 2019-12-30-shuffled | 0.956× | 0.657× | 0.966× | 0.682× |
| clang / varied / rate-10000 | 0.801× | 0.863× | 0.774× | 0.857× |
| clang / varied / trade-heavy | 0.818× | 0.762× | 0.739× | 0.744× |
| gcc / activity / 2019-08-30-shuffled | 1.042× | 0.860× | 0.982× | 0.747× |
| gcc / activity / 2019-12-30-shuffled | 1.015× | 0.844× | 1.011× | 0.766× |
| gcc / activity / rate-10000 | 1.075× | 0.725× | 1.075× | 0.687× |
| gcc / activity / trade-heavy | 1.010× | 0.729× | 0.989× | 0.724× |
| gcc / matches / 2019-08-30-shuffled | 1.025× | 0.817× | 1.001× | 0.736× |
| gcc / matches / 2019-12-30-shuffled | 1.017× | 0.806× | 1.002× | 0.784× |
| gcc / matches / rate-0 | 0.983× | 0.658× | 1.004× | 0.682× |
| gcc / matches / rate-10000 | 0.973× | 0.661× | 0.982× | 0.659× |
| gcc / varied / 2019-08-30-shuffled | 0.861× | 0.780× | 0.945× | 0.740× |
| gcc / varied / 2019-12-30-shuffled | 0.908× | 0.734× | 0.962× | 0.762× |
| gcc / varied / rate-10000 | 1.098× | 0.704× | 0.993× | 0.640× |
| gcc / varied / trade-heavy | 1.063× | 0.605× | 1.028× | 0.634× |

## Timing quality

AMD EPYC 9V74 80-Core Processor

Session 1 on CPU 1 had 36.0% stolen ticks, 828/832 flagged processes and 0 throttled cgroup periods.

Session 2 on CPU 2 had 36.7% stolen ticks, 826/832 flagged processes and 1 throttled cgroup periods.

Session 3 on CPU 2 had 37.8% stolen ticks, 825/832 flagged processes and 0 throttled cgroup periods.

Of 78 session ratios for identical binaries, 44 differed from parity by more than 5%. The median absolute difference from parity was 6.2%.
