# Adaptive dispatch measurements

[Findings](README.md) · [Protocol](PROTOCOL.md) · [Decision counts](#decisions) · [Code size](#code-size)

Absolute costs are **ns per input frame**, given as the median of three session medians. Run + SSSE3 is the primary candidate. Its paired ratios use the median across three session ratios. A ratio under 1 means less time. The two estimators can differ.

## Repeatability

Each session has eight matched pairs. The lead screen requires at least 18 wins out of 24 and a ratio of 0.95× or less in every session. Preservation allows up to 1.05× in every session. All selected refers to the matches sweep. The last column gives the range of median ratios over all 512 ways to omit one pair per session. This exploratory sensitivity check has no confidence level. It does not affect the screens.

### Sparse preservation vs Sparse cursor

| Input | Compiler | A | B | C | Median | Faster | Pass | Omit one per session |
|---|---|---:|---:|---:|---:|---:|:---:|---:|
| Dec · shuffled | GCC 14.2 | 1.04757× | 0.87403× | 0.93474× | 0.93474× | 16/24 | Yes | 0.911–0.959× |
| Dec · shuffled | Clang 19.1 | 0.89668× | 0.95092× | 0.90018× | 0.90018× | 19/24 | Yes | 0.897–0.924× |
| Aug · shuffled | GCC 14.2 | 1.03194× | 1.03084× | 1.02896× | 1.03084× | 10/24 | Yes | 1.017–1.045× |
| Aug · shuffled | Clang 19.1 | 0.86369× | 1.00146× | 0.93832× | 0.93832× | 18/24 | Yes | 0.932–0.945× |

### Sparse lead vs itch-book

| Input | Compiler | A | B | C | Median | Faster | Pass | Omit one per session |
|---|---|---:|---:|---:|---:|---:|:---:|---:|
| Dec · shuffled | GCC 14.2 | 0.91038× | 0.85945× | 0.85032× | 0.85945× | 23/24 | Yes | 0.853–0.866× |
| Dec · shuffled | Clang 19.1 | 0.73532× | 0.68500× | 0.72904× | 0.72904× | 23/24 | Yes | 0.696–0.747× |
| Aug · shuffled | GCC 14.2 | 0.86923× | 0.81499× | 0.90760× | 0.86923× | 21/24 | Yes | 0.864–0.875× |
| Aug · shuffled | Clang 19.1 | 0.74004× | 0.87901× | 0.74772× | 0.74772× | 23/24 | Yes | 0.725–0.772× |

### Dense preservation vs Shipped switch

| Input | Compiler | A | B | C | Median | Faster | Pass | Omit one per session |
|---|---|---:|---:|---:|---:|---:|:---:|---:|
| Dec · shuffled | GCC 14.2 | 0.96740× | 1.05126× | 0.95118× | 0.96740× | 14/24 | No | 0.957–0.977× |
| Dec · shuffled | Clang 19.1 | 0.82840× | 0.80637× | 0.81828× | 0.81828× | 22/24 | Yes | 0.813–0.827× |
| Dec · grouped | GCC 14.2 | 1.08461× | 0.98026× | 0.92933× | 0.98026× | 14/24 | No | 0.973–0.988× |
| Dec · grouped | Clang 19.1 | 0.66287× | 0.59848× | 0.65871× | 0.65871× | 24/24 | Yes | 0.636–0.679× |
| Aug · shuffled | GCC 14.2 | 1.02489× | 0.97570× | 1.05515× | 1.02489× | 8/24 | No | 1.004–1.046× |
| Aug · shuffled | Clang 19.1 | 0.85660× | 0.82958× | 0.83733× | 0.83733× | 22/24 | Yes | 0.828–0.846× |
| Aug · grouped | GCC 14.2 | 0.90966× | 0.89655× | 0.96466× | 0.90966× | 18/24 | Yes | 0.902–0.917× |
| Aug · grouped | Clang 19.1 | 0.64067× | 0.66424× | 0.61952× | 0.64067× | 24/24 | Yes | 0.640–0.641× |

### All selected vs Shipped switch

| Input | Compiler | A | B | C | Median | Faster | Pass | Omit one per session |
|---|---|---:|---:|---:|---:|---:|:---:|---:|
| 100% selected | GCC 14.2 | 1.03361× | 1.05021× | 0.97999× | 1.03361× | 10/24 | No | 1.012–1.056× |
| 100% selected | Clang 19.1 | 0.74447× | 0.80203× | 0.75395× | 0.75395× | 22/24 | Yes | 0.731–0.805× |

## Sparse matches

### GCC 14.2

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 8.885 | 2.751 | 3.019 | 2.468 | 3.013 | 2.419 | 2.467 | 2.367 |
| Dec · grouped | 4.242 | 2.679 | 3.155 | 2.317 | 2.916 | 2.327 | 2.331 | 2.290 |
| Aug · shuffled | 9.235 | 2.778 | 3.124 | 2.359 | 3.062 | 2.397 | 2.474 | 2.405 |
| Aug · grouped | 4.387 | 2.855 | 3.048 | 2.295 | 3.146 | 2.396 | 2.378 | 2.251 |
| Flat · shuffled | 11.541 | 2.704 | 3.011 | 2.390 | 2.974 | 2.475 | 2.504 | 2.417 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.264× | 0.859× | 0.769× | 0.935× | 0.784× | 0.967× | 0.946× |
| Dec · grouped | 0.529× | 0.821× | 0.702× | 0.976× | 0.785× | 0.995× | 0.960× |
| Aug · shuffled | 0.274× | 0.869× | 0.798× | 1.031× | 0.752× | 1.046× | 0.978× |
| Aug · grouped | 0.525× | 0.805× | 0.732× | 0.949× | 0.700× | 1.001× | 0.951× |
| Flat · shuffled | 0.207× | 0.895× | 0.807× | 1.007× | 0.804× | 0.987× | 0.977× |

### Clang 19.1

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 7.953 | 3.346 | 3.495 | 2.632 | 3.317 | 2.455 | 2.663 | 2.470 |
| Dec · grouped | 3.755 | 3.250 | 3.342 | 2.557 | 3.297 | 2.358 | 2.499 | 2.445 |
| Aug · shuffled | 7.945 | 3.191 | 3.461 | 2.777 | 3.416 | 2.624 | 2.647 | 2.462 |
| Aug · grouped | 3.628 | 3.334 | 3.455 | 2.472 | 3.449 | 2.437 | 2.636 | 2.355 |
| Flat · shuffled | 10.708 | 3.302 | 3.439 | 2.629 | 3.525 | 2.629 | 2.806 | 2.535 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.306× | 0.729× | 0.710× | 0.900× | 0.726× | 0.989× | 0.953× |
| Dec · grouped | 0.627× | 0.754× | 0.739× | 0.999× | 0.728× | 1.010× | 0.941× |
| Aug · shuffled | 0.309× | 0.748× | 0.730× | 0.938× | 0.751× | 0.958× | 0.950× |
| Aug · grouped | 0.663× | 0.723× | 0.692× | 0.994× | 0.709× | 0.953× | 0.946× |
| Flat · shuffled | 0.236× | 0.741× | 0.709× | 0.956× | 0.740× | 1.004× | 0.916× |

## Dense orders

### GCC 14.2

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 11.306 | 12.861 | 11.477 | 12.788 | 11.435 | 11.379 | 12.081 | 11.316 |
| Dec · grouped | 5.223 | 10.028 | 5.361 | 6.815 | 4.752 | 5.566 | 5.920 | 5.262 |
| Aug · shuffled | 11.266 | 12.961 | 11.265 | 12.878 | 11.517 | 11.938 | 11.668 | 11.376 |
| Aug · grouped | 5.706 | 9.852 | 5.483 | 6.998 | 4.856 | 5.763 | 5.699 | 5.202 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.967× | 0.896× | 0.970× | 0.844× | 0.973× | 1.025× | 0.954× |
| Dec · grouped | 0.980× | 0.545× | 0.962× | 0.767× | 1.079× | 0.943× | 0.894× |
| Aug · shuffled | 1.025× | 0.896× | 1.028× | 0.858× | 1.002× | 0.967× | 0.969× |
| Aug · grouped | 0.910× | 0.534× | 0.949× | 0.736× | 1.083× | 0.943× | 0.910× |

### Clang 19.1

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 12.572 | 12.291 | 12.289 | 14.633 | 10.215 | 12.240 | 13.670 | 10.500 |
| Dec · grouped | 7.986 | 6.556 | 7.287 | 8.617 | 4.929 | 7.382 | 8.787 | 5.090 |
| Aug · shuffled | 12.657 | 11.853 | 11.776 | 15.710 | 10.207 | 12.297 | 14.327 | 10.251 |
| Aug · grouped | 7.726 | 6.440 | 7.279 | 8.761 | 4.932 | 7.171 | 8.942 | 5.039 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dec · shuffled | 0.818× | 0.836× | 0.832× | 0.712× | 1.014× | 0.853× | 0.771× |
| Dec · grouped | 0.659× | 0.770× | 0.699× | 0.560× | 1.080× | 0.696× | 0.579× |
| Aug · shuffled | 0.837× | 0.879× | 0.837× | 0.695× | 1.043× | 0.838× | 0.760× |
| Aug · grouped | 0.641× | 0.784× | 0.686× | 0.567× | 1.052× | 0.678× | 0.585× |

## Selection sweep

### GCC 14.2

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% selected | 9.519 | 2.555 | 2.777 | 1.860 | 2.699 | 1.822 | 2.065 | 1.851 |
| 2.62% selected | 10.844 | 2.743 | 2.904 | 2.334 | 2.978 | 2.279 | 2.337 | 2.299 |
| 10% selected | 10.406 | 3.230 | 3.687 | 3.230 | 3.776 | 3.415 | 3.645 | 3.444 |
| 50% selected | 10.982 | 6.987 | 7.772 | 9.517 | 7.503 | 8.271 | 8.409 | 8.762 |
| 100% selected | 7.861 | 8.918 | 7.906 | 9.863 | 7.995 | 7.588 | 9.206 | 8.026 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% selected | 0.201× | 0.757× | 0.664× | 1.010× | 0.691× | 1.004× | 0.928× |
| 2.62% selected | 0.220× | 0.846× | 0.787× | 0.994× | 0.735× | 0.993× | 0.994× |
| 10% selected | 0.343× | 1.061× | 0.959× | 1.070× | 0.899× | 1.042× | 0.968× |
| 50% selected | 0.830× | 1.256× | 1.136× | 0.919× | 1.157× | 1.035× | 1.045× |
| 100% selected | 1.034× | 0.867× | 0.999× | 0.794× | 1.016× | 1.115× | 0.874× |

### Clang 19.1

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% selected | 8.439 | 3.014 | 3.365 | 2.026 | 3.128 | 2.111 | 2.056 | 1.904 |
| 2.62% selected | 8.741 | 3.247 | 3.425 | 2.438 | 3.424 | 2.459 | 2.491 | 2.469 |
| 10% selected | 9.556 | 3.812 | 4.346 | 3.683 | 4.089 | 3.499 | 3.959 | 3.523 |
| 50% selected | 11.957 | 7.892 | 9.467 | 11.091 | 8.121 | 9.579 | 10.648 | 9.016 |
| 100% selected | 12.440 | 6.818 | 11.505 | 13.192 | 9.410 | 10.280 | 12.043 | 9.505 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0% selected | 0.222× | 0.645× | 0.626× | 0.958× | 0.626× | 0.949× | 0.970× |
| 2.62% selected | 0.288× | 0.763× | 0.711× | 0.976× | 0.723× | 0.987× | 0.937× |
| 10% selected | 0.371× | 0.921× | 0.819× | 0.926× | 0.858× | 1.019× | 0.876× |
| 50% selected | 0.758× | 1.168× | 0.955× | 0.810× | 1.126× | 0.936× | 0.861× |
| 100% selected | 0.754× | 1.414× | 0.843× | 0.708× | 1.063× | 0.927× | 0.812× |

## Changing traffic

### GCC 14.2

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sparse → dense | 8.833 | 5.826 | 5.593 | 5.924 | 5.341 | 4.879 | 5.533 | 5.173 |
| Dense → sparse | 8.970 | 6.129 | 5.756 | 6.127 | 5.574 | 5.117 | 5.666 | 5.289 |
| 4,096 per phase | 8.987 | 5.833 | 5.517 | 6.071 | 5.449 | 5.130 | 5.758 | 4.919 |
| 64 per phase | 8.938 | 5.723 | 5.512 | 6.005 | 5.804 | 5.130 | 6.492 | 5.596 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sparse → dense | 0.564× | 0.881× | 0.938× | 0.841× | 0.928× | 1.007× | 0.905× |
| Dense → sparse | 0.586× | 0.869× | 0.912× | 0.866× | 0.923× | 1.025× | 0.888× |
| 4,096 per phase | 0.594× | 0.892× | 0.893× | 0.860× | 0.915× | 1.047× | 0.900× |
| 64 per phase | 0.578× | 0.938× | 0.939× | 0.892× | 0.910× | 1.003× | 0.807× |

### Clang 19.1

| Input | Shipped switch | itch-book | Size table | Sparse cursor | Table + SSSE3 | Run | Window | Run + SSSE3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sparse → dense | 10.388 | 4.942 | 7.721 | 8.215 | 6.528 | 6.176 | 7.120 | 5.702 |
| Dense → sparse | 11.013 | 5.059 | 7.622 | 8.382 | 5.881 | 6.231 | 7.286 | 5.453 |
| 4,096 per phase | 10.672 | 4.896 | 7.605 | 8.195 | 6.064 | 6.629 | 7.373 | 5.789 |
| 64 per phase | 10.960 | 5.582 | 7.479 | 8.320 | 6.532 | 6.645 | 8.138 | 6.103 |

| Run + SSSE3 relative to | Switch | itch-book | Table | Cursor | Table + SSSE3 | Run | Window |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sparse → dense | 0.537× | 1.171× | 0.787× | 0.691× | 0.912× | 0.917× | 0.839× |
| Dense → sparse | 0.532× | 1.094× | 0.764× | 0.651× | 0.930× | 0.872× | 0.774× |
| 4,096 per phase | 0.550× | 1.172× | 0.783× | 0.709× | 0.968× | 0.849× | 0.799× |
| 64 per phase | 0.565× | 1.159× | 0.822× | 0.736× | 0.929× | 0.915× | 0.756× |

## Decisions

Untimed GCC counters per pass, verified against a separate model. The two run variants agree. A probe can skip zero frames. Changes exclude the initial dense state. Mismatch counts frames whose window mode differs from the designed phase.

| Input | Run probes | Run skips | Window probes | Window skips | Sparse windows | Changes | Mismatch |
|---|---:|---:|---:|---:|---:|---:|---:|
| matches · Dec · shuffled | 26,783 | 994,311 | 31,286 | 1,020,834 | 3,922 / 3,923 | 1 | — |
| matches · Dec · grouped | 11,436 | 1,009,659 | 31,274 | 1,020,838 | 3,922 / 3,923 | 1 | — |
| matches · Aug · shuffled | 26,902 | 994,047 | 31,406 | 1,020,685 | 3,911 / 3,912 | 1 | — |
| matches · Aug · grouped | 10,976 | 1,009,978 | 31,402 | 1,020,694 | 3,911 / 3,912 | 1 | — |
| matches · Flat · shuffled | 26,730 | 994,364 | 31,341 | 1,020,828 | 3,995 / 3,996 | 1 | — |
| matches · 0% selected | 1 | 131,064 | 574 | 130,836 | 574 / 575 | 1 | — |
| matches · 2.62% selected | 3,342 | 124,291 | 3,988 | 127,408 | 574 / 575 | 1 | — |
| matches · 10% selected | 11,810 | 106,150 | 12,470 | 107,460 | 524 / 575 | 99 | — |
| matches · 50% selected | 32,841 | 32,691 | 0 | 0 | 0 / 575 | 0 | — |
| matches · 100% selected | 0 | 0 | 0 | 0 | 0 / 575 | 0 | — |
| matches · Sparse → dense | 3,376 | 62,160 | 2,128 | 63,600 | 287 / 575 | 2 | 384 |
| matches · Dense → sparse | 3,376 | 62,154 | 1,985 | 63,439 | 286 / 575 | 1 | 385 |
| matches · 4,096 per phase | 3,390 | 62,146 | 4,224 | 59,204 | 277 / 575 | 32 | 7,221 |
| matches · 64 per phase | 4,293 | 61,243 | 0 | 0 | 0 / 575 | 0 | 65,536 |
| orders · Dec · shuffled | 16,425 | 290 | 0 | 0 | 0 / 3,923 | 0 | — |
| orders · Dec · grouped | 7,188 | 9,528 | 0 | 0 | 0 / 3,923 | 0 | — |
| orders · Aug · shuffled | 13,269 | 177 | 0 | 0 | 0 / 3,912 | 0 | — |
| orders · Aug · grouped | 6,714 | 6,732 | 0 | 0 | 0 / 3,912 | 0 | — |

## Code size

Identifiable replay and block symbol bytes from GNU `nm`, counting identical address and length pairs once. Inlined wrappers, helpers and data can fall outside these symbols. The figures give only a partial view of executable size.

| Path | GCC matches | Clang matches | GCC orders | Clang orders |
|---|---:|---:|---:|---:|
| Shipped switch | 1077 | 1354 | 2507 | 3645 |
| itch-book | 576 | 483 | — | 315 |
| Size table | 845 | 1322 | 2331 | 3288 |
| Sparse cursor | 1178 | 1434 | 2563 | 3581 |
| Table + SSSE3 | 781 | 1215 | 2227 | 2537 |
| Run | 973 | 1426 | 2467 | 3430 |
| Window | 1854 | 2323 | 4650 | 7044 |
| Run + SSSE3 | 909 | 1365 | 2387 | 2688 |
