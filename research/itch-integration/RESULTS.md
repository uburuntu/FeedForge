# Replay profile results

[Study design](PROTOCOL.md) · [Measured revision](https://github.com/uburuntu/FeedForge/tree/374971f064c5083022d093d1e2d4905ae4c3451d) · [Raw observations](measurements.zip)

## Wall time

Median nanoseconds per input frame. Each ratio is Replay divided by its control in matched blocks. Lower is better. Research uses Fused for matches and Table for orders. The activity and varied observers use the matches projection.

| Compiler / observer / stream | Default | Replay | Research | itch-book | vs default | vs research | vs itch-book |
|---|---:|---:|---:|---:|---:|---:|---:|
| clang / activity / rate-10000 | 25.145 | 24.217 | 16.086 | 18.463 | 0.922× | 0.953× | 1.158× |
| clang / matches / 2019-08-30-shuffled | 14.558 | 4.353 | 4.312 | 6.198 | 0.307× | 1.029× | 0.815× |
| clang / matches / 2019-12-30-shuffled | 13.907 | 4.555 | 3.926 | 6.711 | 0.302× | 1.028× | 0.648× |
| clang / matches / rate-0 | 16.555 | 4.023 | 3.947 | 6.188 | 0.256× | 0.973× | 0.640× |
| clang / matches / rate-10000 | 22.390 | 8.686 | 7.477 | 14.412 | 0.335× | 1.056× | 0.518× |
| clang / orders / 2019-12-30-grouped | 16.304 | 8.543 | 11.722 | 11.312 | 0.648× | 0.828× | 0.711× |
| clang / orders / 2019-12-30-shuffled | 18.998 | 16.840 | 20.887 | 21.404 | 0.812× | 0.833× | 0.768× |
| clang / varied / rate-10000 | 18.412 | 13.664 | 11.035 | 14.308 | 0.861× | 1.345× | 1.029× |
| gcc / activity / rate-10000 | 18.627 | 16.152 | 14.445 | 26.715 | 0.792× | 0.956× | 0.611× |
| gcc / matches / 2019-08-30-shuffled | 16.598 | 3.571 | 3.509 | 4.633 | 0.211× | 0.968× | 0.683× |
| gcc / matches / 2019-12-30-shuffled | 14.785 | 4.777 | 4.460 | 5.888 | 0.307× | 0.990× | 0.725× |
| gcc / matches / rate-0 | 22.270 | 3.040 | 3.343 | 4.403 | 0.134× | 1.013× | 0.663× |
| gcc / matches / rate-10000 | 13.476 | 11.624 | 15.219 | 15.051 | 0.865× | 0.895× | 0.877× |
| gcc / orders / 2019-12-30-grouped | 10.755 | 10.045 | 9.159 | 16.368 | 0.844× | 1.197× | 0.519× |
| gcc / orders / 2019-12-30-shuffled | 18.697 | 20.157 | 17.846 | 24.231 | 1.095× | 1.086× | 0.974× |
| gcc / varied / rate-10000 | 14.494 | 12.302 | 11.285 | 19.324 | 0.858× | 1.148× | 0.702× |

## Running time

Thread CPU nanoseconds per frame. Diagnostic only. The wall-time screens above take precedence.

| Compiler / observer / stream | Default | Replay | Research | itch-book | vs default | vs research | vs itch-book |
|---|---:|---:|---:|---:|---:|---:|---:|
| clang / activity / rate-10000 | 25.167 | 24.234 | 16.097 | 18.475 | 0.922× | 0.953× | 1.158× |
| clang / matches / 2019-08-30-shuffled | 14.086 | 4.358 | 4.321 | 6.219 | 0.307× | 1.035× | 0.812× |
| clang / matches / 2019-12-30-shuffled | 13.916 | 4.560 | 3.932 | 6.717 | 0.303× | 1.028× | 0.648× |
| clang / matches / rate-0 | 16.566 | 4.027 | 3.955 | 6.192 | 0.256× | 0.980× | 0.650× |
| clang / matches / rate-10000 | 22.402 | 8.699 | 7.484 | 14.424 | 0.343× | 1.057× | 0.518× |
| clang / orders / 2019-12-30-grouped | 16.313 | 8.553 | 11.726 | 11.704 | 0.649× | 0.828× | 0.710× |
| clang / orders / 2019-12-30-shuffled | 19.006 | 16.848 | 20.895 | 21.411 | 0.812× | 0.833× | 0.768× |
| clang / varied / rate-10000 | 18.424 | 13.672 | 11.041 | 14.316 | 0.909× | 1.345× | 1.029× |
| gcc / activity / rate-10000 | 18.643 | 16.162 | 14.453 | 26.755 | 0.792× | 0.956× | 0.611× |
| gcc / matches / 2019-08-30-shuffled | 16.608 | 3.576 | 3.514 | 4.678 | 0.209× | 0.968× | 0.683× |
| gcc / matches / 2019-12-30-shuffled | 14.795 | 4.784 | 4.464 | 5.894 | 0.307× | 0.990× | 0.725× |
| gcc / matches / rate-0 | 22.285 | 3.042 | 3.345 | 4.392 | 0.134× | 1.013× | 0.664× |
| gcc / matches / rate-10000 | 13.483 | 11.627 | 15.231 | 15.110 | 0.865× | 0.883× | 0.779× |
| gcc / orders / 2019-12-30-grouped | 10.763 | 10.055 | 9.166 | 16.377 | 0.843× | 1.197× | 0.519× |
| gcc / orders / 2019-12-30-shuffled | 18.706 | 20.165 | 17.853 | 24.239 | 1.095× | 1.086× | 0.974× |
| gcc / varied / rate-10000 | 14.505 | 12.312 | 11.295 | 19.339 | 0.858× | 1.148× | 0.700× |

## All wall-time comparisons

Each entry gives the three session ratios, then the number of faster pairs out of 24. **L** clears the lead screen, **P** clears only the preservation screen, **M** misses both. These are descriptive outside the comparisons specified in the protocol.

| Compiler / observer / stream | vs default | vs research | vs itch-book |
|---|---|---|---|
| clang / activity / rate-10000 | 1.272 · 0.922 · 0.833 (13) **M** | 1.477 · 0.953 · 0.774 (11) **M** | 1.661 · 1.158 · 1.064 (8) **M** |
| clang / matches / 2019-08-30-shuffled | 0.331 · 0.307 · 0.271 (23) **L** | 1.101 · 0.991 · 1.029 (11) **M** | 0.535 · 0.815 · 0.856 (20) **L** |
| clang / matches / 2019-12-30-shuffled | 0.259 · 0.311 · 0.302 (24) **L** | 1.028 · 0.853 · 1.221 (11) **M** | 0.648 · 0.655 · 0.574 (19) **L** |
| clang / matches / rate-0 | 0.256 · 0.244 · 0.264 (24) **L** | 0.865 · 0.973 · 1.095 (12) **M** | 0.640 · 0.525 · 0.743 (24) **L** |
| clang / matches / rate-10000 | 0.330 · 0.384 · 0.335 (24) **L** | 0.877 · 1.056 · 1.164 (11) **M** | 0.476 · 0.518 · 0.541 (21) **L** |
| clang / orders / 2019-12-30-grouped | 0.712 · 0.648 · 0.500 (21) **L** | 0.892 · 0.828 · 0.812 (18) **L** | 0.711 · 0.937 · 0.704 (17) **P** |
| clang / orders / 2019-12-30-shuffled | 0.765 · 0.889 · 0.812 (16) **P** | 0.870 · 0.833 · 0.733 (18) **L** | 0.686 · 0.877 · 0.768 (18) **L** |
| clang / varied / rate-10000 | 0.861 · 1.088 · 0.800 (13) **M** | 1.321 · 1.863 · 1.345 (4) **M** | 0.976 · 1.320 · 1.029 (10) **M** |
| gcc / activity / rate-10000 | 0.792 · 0.722 · 0.812 (20) **L** | 0.956 · 1.085 · 0.847 (15) **M** | 0.611 · 0.546 · 0.664 (23) **L** |
| gcc / matches / 2019-08-30-shuffled | 0.255 · 0.180 · 0.211 (24) **L** | 0.968 · 0.793 · 1.035 (15) **P** | 0.528 · 0.802 · 0.683 (19) **L** |
| gcc / matches / 2019-12-30-shuffled | 0.307 · 0.273 · 0.307 (24) **L** | 1.387 · 0.858 · 0.990 (11) **M** | 0.878 · 0.620 · 0.725 (19) **L** |
| gcc / matches / rate-0 | 0.171 · 0.134 · 0.131 (24) **L** | 1.091 · 1.013 · 0.961 (12) **M** | 0.888 · 0.663 · 0.603 (18) **L** |
| gcc / matches / rate-10000 | 1.015 · 0.845 · 0.865 (18) **P** | 0.895 · 1.014 · 0.787 (15) **P** | 0.877 · 0.886 · 0.676 (19) **L** |
| gcc / orders / 2019-12-30-grouped | 0.844 · 0.843 · 1.068 (13) **M** | 1.197 · 0.887 · 1.217 (11) **M** | 0.476 · 0.519 · 0.779 (22) **L** |
| gcc / orders / 2019-12-30-shuffled | 1.256 · 1.095 · 1.077 (6) **M** | 1.138 · 1.086 · 1.037 (9) **M** | 0.974 · 0.994 · 0.914 (13) **P** |
| gcc / varied / rate-10000 | 0.858 · 0.918 · 0.637 (16) **P** | 1.289 · 1.148 · 0.963 (9) **M** | 0.702 · 0.730 · 0.596 (23) **L** |

## Host and timing quality

AMD EPYC 9V74 80-Core Processor

`g++ (Debian 14.2.0-19) 14.2.0`

`Debian clang version 19.1.7 (3+b1)`

Session 1 ran on CPU 4. The guest reported 54.3% stolen ticks and 499/512 processes triggered at least one timing warning. All observations were kept.

Session 2 ran on CPU 3. The guest reported 53.7% stolen ticks and 502/512 processes triggered at least one timing warning. All observations were kept.

Session 3 ran on CPU 3. The guest reported 50.9% stolen ticks and 494/512 processes triggered at least one timing warning. All observations were kept.

## Build costs

CPU milliseconds for the consumer translation unit (median of three), plus linked executable section sizes in bytes. The peer is header-only. The generated header size column counts FeedForge output only.

| Compiler | Projection | Path | Compile ms | .text | .rodata | Header |
|---|---|---|---:|---:|---:|---:|
| gcc | matches | default | 5891.5 | 10177 | 949 | 74107 |
| gcc | matches | replay | 7897.6 | 10641 | 2592 | 75466 |
| gcc | matches | research | 8272.9 | 10545 | 2592 | 76950 |
| gcc | matches | book | 8789.5 | 9601 | 840 | — |
| gcc | orders | default | 5852.6 | 11601 | 1041 | 105994 |
| gcc | orders | replay | 5265.9 | 11377 | 1408 | 105318 |
| gcc | orders | research | 3671.4 | 11425 | 1408 | 105114 |
| gcc | orders | book | 4360.2 | 11409 | 936 | — |
| clang | matches | default | 6879.5 | 8289 | 905 | 74107 |
| clang | matches | replay | 5804.5 | 8225 | 2538 | 75466 |
| clang | matches | research | 5528.8 | 8689 | 2538 | 76950 |
| clang | matches | book | 6000.1 | 7377 | 1072 | — |
| clang | orders | default | 6200.9 | 10577 | 905 | 105994 |
| clang | orders | replay | 6297.9 | 9217 | 1354 | 105318 |
| clang | orders | research | 6699.8 | 10225 | 1354 | 105114 |
| clang | orders | book | 7149.6 | 8545 | 1168 | — |
