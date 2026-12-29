# Ten paths on common valid ITCH input

[Study](README.md) · [Protocol](PROTOCOL.md) · [API and validation differences](../itch-comparison/README.md)

Median **nanoseconds per input frame** in collection order **A** (CPU 3) / **B** (CPU 4). Lower values mean less time. Each number summarizes ten fresh processes. Compare within one column and one run. The five rows below itchcpp use experimental headers.

Each input has 1,048,576 synthetic frames. The shuffled and grouped versions use the same records. Grouping sorts by tag within each block of 128. The dates identify sources of type frequencies. The [offline explorer](README.md#verify-or-rerun) includes dispersion and every paired trial.

## Orders with GCC 14.2

| Path | Dec shuffled | Dec grouped | Aug shuffled | Aug grouped |
|---|---:|---:|---:|---:|
| FeedForge · shipped | 12.66 / 10.94 | 6.11 / 5.79 | 11.99 / 11.89 | 5.97 / 5.59 |
| groovg / itch-book | 13.59 / 12.44 | 10.30 / 10.02 | 13.15 / 12.25 | 10.52 / 10.13 |
| JumpCodeFrog / itch50-decoder | 12.22 / 11.32 | 6.86 / 6.47 | 13.33 / 11.70 | 6.70 / 6.44 |
| itchcpp · lazy views | 11.96 / 11.05 | 6.42 / 5.74 | 12.10 / 11.25 | 6.32 / 6.85 |
| itchcpp · eager parser | 15.12 / 13.15 | 8.40 / 8.04 | 14.03 / 14.39 | 8.38 / 8.34 |
| Size table | 11.63 / 11.04 | 6.18 / 5.71 | 12.84 / 11.20 | 5.76 / 5.35 |
| Table + scalar 2 + 4 | 11.58 / 11.49 | 5.50 / 5.08 | 11.04 / 11.10 | 5.75 / 5.29 |
| Table + SSSE3 | 11.88 / 10.88 | 5.15 / 4.94 | 12.29 / 12.38 | 5.23 / 4.90 |
| Table + prefetch | 12.13 / 10.88 | 5.81 / 5.22 | 11.56 / 10.95 | 5.56 / 5.52 |
| Table + SSSE3 + prefetch | 11.99 / 11.04 | 5.28 / 4.81 | 12.39 / 11.80 | 5.08 / 5.30 |

## Orders with Clang 19.1

| Path | Dec shuffled | Dec grouped | Aug shuffled | Aug grouped |
|---|---:|---:|---:|---:|
| FeedForge · shipped | 13.60 / 11.71 | 8.54 / 7.90 | 13.76 / 11.87 | 8.65 / 7.76 |
| groovg / itch-book | 12.91 / 11.69 | 7.35 / 6.04 | 11.96 / 11.45 | 6.58 / 6.03 |
| JumpCodeFrog / itch50-decoder | 12.42 / 11.66 | 7.64 / 6.16 | 13.20 / 11.59 | 7.07 / 6.57 |
| itchcpp · lazy views | 11.14 / 11.16 | 6.79 / 5.91 | 11.21 / 10.76 | 6.62 / 6.32 |
| itchcpp · eager parser | 13.88 / 12.53 | 10.06 / 8.51 | 15.15 / 12.35 | 9.63 / 8.89 |
| Size table | 13.46 / 11.40 | 7.74 / 7.11 | 11.92 / 11.34 | 7.74 / 6.96 |
| Table + scalar 2 + 4 | 11.88 / 11.69 | 7.48 / 6.30 | 12.51 / 11.26 | 7.66 / 6.21 |
| Table + SSSE3 | 11.01 / 9.71 | 5.47 / 4.64 | 10.39 / 9.50 | 5.35 / 4.88 |
| Table + prefetch | 11.88 / 11.77 | 8.44 / 7.03 | 13.91 / 11.64 | 8.46 / 7.12 |
| Table + SSSE3 + prefetch | 11.28 / 9.60 | 5.85 / 4.77 | 10.76 / 9.93 | 5.41 / 5.08 |

## Matches with GCC 14.2

| Path | Dec shuffled | Dec grouped | Aug shuffled | Aug grouped |
|---|---:|---:|---:|---:|
| FeedForge · shipped | 9.52 / 9.04 | 4.98 / 4.50 | 9.13 / 8.65 | 4.89 / 4.26 |
| groovg / itch-book | 2.99 / 2.70 | 2.89 / 2.61 | 2.78 / 2.55 | 3.24 / 2.68 |
| JumpCodeFrog / itch50-decoder | 3.48 / 3.28 | 3.61 / 3.04 | 3.30 / 3.05 | 3.90 / 3.13 |
| itchcpp · lazy views | 3.48 / 3.44 | 3.38 / 3.21 | 4.00 / 3.20 | 4.07 / 3.35 |
| itchcpp · eager parser | 12.91 / 11.86 | 7.34 / 7.06 | 12.78 / 11.69 | 7.24 / 6.62 |
| Size table | 3.64 / 3.16 | 3.38 / 2.99 | 3.54 / 2.83 | 3.98 / 3.06 |
| Table + scalar 2 + 4 | 3.15 / 2.86 | 3.51 / 3.01 | 3.21 / 3.27 | 3.22 / 2.90 |
| Table + SSSE3 | 3.15 / 3.05 | 3.08 / 3.11 | 3.16 / 2.92 | 3.31 / 2.88 |
| Table + prefetch | 3.22 / 3.06 | 3.86 / 3.01 | 3.71 / 2.93 | 3.49 / 3.30 |
| Table + SSSE3 + prefetch | 3.47 / 3.13 | 3.33 / 2.89 | 3.89 / 3.04 | 3.63 / 3.12 |

## Matches with Clang 19.1

| Path | Dec shuffled | Dec grouped | Aug shuffled | Aug grouped |
|---|---:|---:|---:|---:|
| FeedForge · shipped | 8.92 / 8.63 | 4.10 / 3.66 | 8.48 / 7.48 | 3.56 / 3.60 |
| groovg / itch-book | 3.56 / 3.31 | 3.30 / 3.09 | 3.57 / 3.18 | 3.46 / 3.13 |
| JumpCodeFrog / itch50-decoder | 3.65 / 3.00 | 3.47 / 2.98 | 3.41 / 3.20 | 3.18 / 3.03 |
| itchcpp · lazy views | 3.07 / 3.19 | 3.28 / 2.98 | 3.17 / 2.99 | 2.94 / 2.78 |
| itchcpp · eager parser | 11.98 / 10.86 | 6.49 / 6.16 | 11.57 / 10.76 | 6.07 / 6.26 |
| Size table | 3.57 / 3.66 | 3.73 / 3.34 | 3.93 / 3.35 | 3.64 / 3.31 |
| Table + scalar 2 + 4 | 3.63 / 3.41 | 3.66 / 3.28 | 3.77 / 3.18 | 3.50 / 3.39 |
| Table + SSSE3 | 4.00 / 3.39 | 3.70 / 3.36 | 3.43 / 3.48 | 3.51 / 3.37 |
| Table + prefetch | 3.83 / 3.24 | 3.80 / 3.22 | 4.08 / 3.20 | 3.31 / 3.35 |
| Table + SSSE3 + prefetch | 3.65 / 3.44 | 3.87 / 3.42 | 3.44 / 3.21 | 3.27 / 3.30 |
