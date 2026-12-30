# Follow-up design · remembering recurring keys

During the [primary experiment](PROTOCOL.md) the first session showed a problem on the four-call phases. Even when whole-stream p99 fell, some hot calls still took the buffered path. We chose this follow-up after inspecting those observations and before collecting the new timings. Keep the original decision intact.

## Separate two effects

1. **Five** changes the return rule. When staging, require two exact hits in five probes to switch to direct, stopping on a second hit or fourth miss. When direct, a hit on the first record still keeps the direct path. After a first miss, require two hits among the next fifteen to stay direct. This reduces the chance of an isolated wide key keeping the hot policy active.
2. **Retain** uses the same rules and adds a second 512-byte table. A hit in the recent table promotes the key. When staging, either table can supply a hit, with at most one vote per record. Direct decisions ignore the promoted table. All sampled keys still replace their recent slot. The promoted keys persist until another repeated key with the same index displaces them. Stale entries can therefore mislead the policy.

Both use the [same C++ template](retained.hpp). Inspecting more keys costs loads and branches. Comparing Five with Guard measures the combined threshold and early-exit changes. Comparing Retain with Five isolates the added table and associated instructions. Reducing the fraction of misrouted calls does not guarantee a lower p99.

## Collection and comparison

Repeat Direct, Hint 16, Stage and Guard alongside Five and Retain in a [new collection](recheck.py) on the six fully selected [streams](STREAMS.md). Compile one shared binary per compiler and mode with all six paths and the original three replay kernels. The two new selectors get their own state and [independent wire predictions](retained.py). The harness stores the name in `policy` and the shared dispatch family in `lane`. Control binaries have a new layout. Only compare matched trials inside this collection.

Use the same clock, warmup, affinity, compiler flags, oracle and histogram checks as the primary run. Use a fresh Williams square with six paths and six blocks in each of three sessions on guest CPUs 3, 4 and 1. This gives 18 matched pairs per comparison and 1,296 processes total.

**Primary follow-up question.** Can Retain keep fast hot p99 within 1.05× Direct, wide-phase p99 within 1.05× Hint 16 and whole-stream p99 within 1.05× Direct in all three Clang sessions? Report all ratios, including GCC. Repeat the same diagnostic on slow switches and skew. Also check fixed hot and rotating p99 against 1.05× Direct, and fixed wide against 0.95× Direct with at least 12/18 wins and 1.05× Hint 16 throughout. Inspect the simpler Five policy even if Retain fails. This is a targeted follow-up on reused tapes and the same VM. Independent replication needs new traffic and hardware.
