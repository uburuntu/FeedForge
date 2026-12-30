# Clang callback profiles

[Study](README.md) · [Raw profiles and disassembly](profiles.zip) · [Collector](profile_loops.py)

Callgrind (valgrind-3.24.0) followed three passes over the same 131,072 fully
selected frames per binary. Collection checked the observer words and, for
Activity, the final table digest. Verification matches all twelve binary
hashes to the timing build and reconciles individual instruction costs with
the totals across all three replay calls.

Instructions and conditional branches are per frame. The miss column counts
**simulated conditional misses per 1,000 frames**. All twelve runs recorded
zero indirect branches. Calls count executed call instructions across all
393,216 frames, cross-checked against the recorded call edges.
The last column lists the two branches with the most simulated conditional
misses, with raw counts. Each `.asm` file includes the outer symbol and
any executed instructions in callees. Bytes cover only the outer symbol.

| Observer | Path | Bytes | Calls | Instructions | Conditional | Misses | Branch sites |
|---|---|---:|---:|---:|---:|---:|---|
| Uniform | v1.1 | 1,285 | 0 | 69.00 | 5.00 | 0.05 | `0x40ee` (4), `0x40b1` (3) |
| Uniform | itch-book | 483 | 0 | 74.83 | 8.00 | 388.13 | `0x3dd6` (76,994), `0x3dc6` (75,615) |
| Uniform | Inline | 1,285 | 0 | 64.00 | 5.00 | 0.08 | `0x40ae` (5), `0x3e6e` (5) |
| Uniform | Reorder | 1,285 | 0 | 64.00 | 5.00 | 0.08 | `0x40ae` (5), `0x3e6e` (5) |
| Varied | v1.1 | 1,562 | 393,195 | 87.67 | 7.33 | 566.54 | `0x43b7` (157,235), `0x43bc` (65,529) |
| Varied | itch-book | 315 | 393,216 | 77.67 | 8.50 | 388.71 | `0x3e5c` (77,083), `0x3e53` (75,759) |
| Varied | Inline | 1,651 | 0 | 59.00 | 6.33 | 566.72 | `0x41ae` (157,233), `0x41b7` (65,584) |
| Varied | Reorder | 1,660 | 0 | 60.50 | 6.83 | 389.03 | `0x41ae` (77,335), `0x41a5` (75,615) |
| Activity | v1.1 | 1,642 | 393,195 | 105.50 | 7.33 | 566.55 | `0x4585` (157,233), `0x458a` (65,527) |
| Activity | itch-book | 315 | 393,216 | 90.83 | 8.50 | 388.72 | `0x3fcc` (77,084), `0x3fc3` (75,759) |
| Activity | Inline | 1,776 | 0 | 71.00 | 6.33 | 566.69 | `0x43ac` (157,233), `0x43b5` (65,584) |
| Activity | Reorder | 1,775 | 0 | 72.50 | 6.83 | 389.03 | `0x43b6` (77,334), `0x43ad` (75,615) |

The predictor is a simulator model. It cannot measure hardware misses,
the cost of one call, or the cycles saved by a different branch order.
Simulator timings never enter the native results.
