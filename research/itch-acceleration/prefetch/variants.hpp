#pragma once
#include "../../itch-performance/footprint/scan.hpp"

#define PREFETCH_VARIANTS(F, base)                                                                 \
  F(base, addr16, 16, -1)                                                                          \
  F(base, t0_1, 1, 3)                                                                              \
  F(base, t0_4, 4, 3)                                                                              \
  F(base, t0_16, 16, 3)                                                                            \
  F(base, t0_32, 32, 3)                                                                            \
  F(base, t0_64, 64, 3)                                                                            \
  F(base, nta_16, 16, 0)

#define DECLARE_SCAN(base, suffix, distance, locality) Scan base##_##suffix;
PREFETCH_VARIANTS(DECLARE_SCAN, scan_switch)
PREFETCH_VARIANTS(DECLARE_SCAN, scan_table)
#undef DECLARE_SCAN
