# Replay measurements

[Findings](README.md) · [Decision rule](PROTOCOL.md) · [Definitions](MECHANISM.md)

The first table in each section gives **nanoseconds per input frame**. Each number is the median of the three session medians. Each session contains six balanced process trials. The last three columns describe experimental headers.

The second table compares the pointer loop with itch-book using matched blocks. A value of 0.80× means 20% less time. The rule requires 0.95× or lower in all three sessions and at least 14 faster pairs. Only the shuffled December and August matches were primary comparisons.

## Matches with GCC 14.2

| Input | Switch | itch-book | Table | Gate | Offset | Pointer |
|---|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 9.247 | 2.897 | 3.218 | 3.159 | 2.678 | 2.560 |
| Dec · grouped | 4.741 | 2.819 | 3.248 | 3.516 | 2.558 | 2.431 |
| Aug · shuffled | 9.374 | 2.979 | 3.231 | 3.309 | 2.760 | 2.509 |
| Aug · grouped | 4.292 | 2.783 | 2.931 | 3.197 | 2.811 | 2.259 |
| Flat · shuffled | 11.709 | 2.845 | 3.134 | 3.370 | 2.746 | 2.697 |
| Sweep · 0% | 10.455 | 2.456 | 2.797 | 2.900 | 2.231 | 1.938 |
| Sweep · 2.62% | 10.106 | 2.608 | 3.089 | 3.176 | 2.726 | 2.353 |
| Sweep · 10% | 10.349 | 3.424 | 3.717 | 3.913 | 3.370 | 3.302 |
| Sweep · 50% | 11.211 | 7.542 | 8.140 | 9.892 | 9.176 | 9.798 |
| Sweep · 100% | 7.840 | 9.298 | 8.128 | 8.735 | 8.765 | 9.779 |

| Pointer / itch-book | A | B | C | Faster | Meets rule |
|---|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.870× | 0.840× | 0.814× | 16/18 | Yes |
| Dec · grouped | 0.857× | 0.794× | 0.904× | 16/18 | Yes |
| Aug · shuffled | 0.758× | 0.998× | 0.809× | 14/18 | No |
| Aug · grouped | 0.844× | 0.796× | 0.906× | 15/18 | Yes |
| Flat · shuffled | 0.900× | 0.880× | 1.120× | 12/18 | No |
| Sweep · 0% | 0.841× | 0.795× | 0.802× | 17/18 | Yes |
| Sweep · 2.62% | 0.857× | 0.936× | 0.884× | 14/18 | Yes |
| Sweep · 10% | 0.964× | 1.018× | 0.956× | 10/18 | No |
| Sweep · 50% | 1.393× | 1.437× | 1.362× | 2/18 | No |
| Sweep · 100% | 1.147× | 1.057× | 1.023× | 5/18 | No |

## Matches with Clang 19.1

| Input | Switch | itch-book | Table | Gate | Offset | Pointer |
|---|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 8.504 | 3.478 | 3.610 | 3.306 | 3.013 | 2.628 |
| Dec · grouped | 3.702 | 3.402 | 3.592 | 3.112 | 2.978 | 2.573 |
| Aug · shuffled | 8.546 | 3.399 | 3.574 | 3.538 | 3.001 | 2.574 |
| Aug · grouped | 3.730 | 3.431 | 3.573 | 3.284 | 2.992 | 2.637 |
| Flat · shuffled | 11.035 | 3.343 | 3.558 | 3.280 | 3.074 | 2.564 |
| Sweep · 0% | 8.341 | 3.024 | 3.432 | 2.714 | 2.483 | 2.021 |
| Sweep · 2.62% | 8.501 | 3.284 | 3.513 | 3.121 | 2.974 | 2.593 |
| Sweep · 10% | 10.415 | 3.994 | 4.801 | 4.275 | 4.552 | 3.928 |
| Sweep · 50% | 12.754 | 7.839 | 10.262 | 11.062 | 11.191 | 11.635 |
| Sweep · 100% | 12.656 | 7.287 | 11.328 | 12.952 | 12.510 | 13.195 |

| Pointer / itch-book | A | B | C | Faster | Meets rule |
|---|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.773× | 0.740× | 0.874× | 17/18 | Yes |
| Dec · grouped | 0.766× | 0.757× | 0.703× | 18/18 | Yes |
| Aug · shuffled | 0.755× | 0.757× | 0.782× | 17/18 | Yes |
| Aug · grouped | 0.804× | 0.727× | 0.734× | 18/18 | Yes |
| Flat · shuffled | 0.873× | 0.819× | 0.745× | 18/18 | Yes |
| Sweep · 0% | 0.676× | 0.664× | 0.619× | 18/18 | Yes |
| Sweep · 2.62% | 0.865× | 0.740× | 0.791× | 16/18 | Yes |
| Sweep · 10% | 0.934× | 0.972× | 0.919× | 11/18 | No |
| Sweep · 50% | 1.694× | 1.360× | 1.457× | 0/18 | No |
| Sweep · 100% | 1.838× | 1.809× | 2.042× | 0/18 | No |

## Orders with GCC 14.2

| Input | Switch | itch-book | Table | Gate | Offset | Pointer |
|---|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 11.920 | 12.717 | 11.948 | 11.508 | 12.487 | 12.941 |
| Dec · grouped | 5.834 | 10.381 | 6.207 | 5.904 | 6.875 | 7.666 |
| Aug · shuffled | 11.405 | 13.738 | 11.910 | 11.056 | 12.584 | 13.770 |
| Aug · grouped | 5.775 | 10.418 | 5.606 | 5.605 | 5.760 | 7.129 |

| Pointer / itch-book | A | B | C | Faster | Meets rule |
|---|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.986× | 1.091× | 0.884× | 9/18 | No |
| Dec · grouped | 0.754× | 0.790× | 0.671× | 16/18 | Yes |
| Aug · shuffled | 1.074× | 0.880× | 1.048× | 9/18 | No |
| Aug · grouped | 0.691× | 0.689× | 0.680× | 17/18 | Yes |

## Orders with Clang 19.1

| Input | Switch | itch-book | Table | Gate | Offset | Pointer |
|---|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 12.674 | 12.108 | 12.234 | 15.696 | 13.932 | 14.752 |
| Dec · grouped | 7.989 | 6.770 | 7.901 | 11.299 | 9.413 | 8.848 |
| Aug · shuffled | 12.045 | 12.411 | 11.170 | 14.673 | 13.417 | 14.630 |
| Aug · grouped | 8.804 | 6.776 | 7.312 | 11.984 | 9.336 | 8.926 |

| Pointer / itch-book | A | B | C | Faster | Meets rule |
|---|---:|---:|---:|---:|---:|
| Dec · shuffled | 1.178× | 1.204× | 1.173× | 3/18 | No |
| Dec · grouped | 1.180× | 1.267× | 1.430× | 2/18 | No |
| Aug · shuffled | 1.288× | 1.185× | 1.159× | 1/18 | No |
| Aug · grouped | 1.386× | 1.392× | 1.166× | 1/18 | No |
