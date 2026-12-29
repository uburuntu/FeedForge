# What can one timer bracket resolve?

The [probe](probe.cpp) measures a single call to the generated `decode_one` on a preframed ITCH payload, including validation, dispatch and the consumer's field mix. The stream is resident in memory before testing. Reading BinaryFILE length prefixes, I/O, arrival spacing, queueing and downstream trading work are outside this interval. Replaying serially cannot capture backlog when real arrivals continue during a stall.

## Matched workload

Use the [fixed 2.62% selection sweep](../../itch-comparison/dispatch/inputs.py). The two inputs contain the same records within each 128-frame block. Grouping sorts each block by tag, changing adjacency and potentially alignment. Each pass visits 131,072 records, of which 3,434 emit E, C or P. Both generators decode the same four fields. The consumer folds stock locate, timestamp, quantity, match number and tag into one word with decode status. A register constraint makes that value observable before the closing timestamp. A rolling digest outside the bracket checks every pass against a Python reader of the wire bytes.

The [schedule](experiment.py) interleaves the two orders and two compilers in eight rounds. Each round has an adjacent pair of fresh processes for switch and table per compiler and input. The pair order reverses every round. Both processes in a pair use the same rotation of the following scans after one warmup of each.

- **Decode** timestamps each call and stores the interval after the second clock read.
- **Empty** uses the same payload descriptors, register constraints and sample stores, omitting decoding. This gives a reference distribution for timer and loop effects. Code layout and register allocation can differ.
- **Unbracketed** decodes with the same consumer and digest and times only the full pass. Compare whole-pass costs to see how instrumentation changes throughput.

Every process runs four passes of each scan. There are 524,288 instrumented calls per process, including 13,736 selected messages, and just as many empty brackets. The full run spans 64 processes. Histogram construction and selected/skipped classification happen after all scans. The evidence includes all observed tick values and frequencies, including zeros and extremes. It preserves per-process distributions but loses time order within a process.

## Clock and inference

On Linux x86-64 each boundary executes `RDTSCP` followed by `LFENCE`, with compiler memory barriers. Interpretation assumes a guest where the fence orders subsequent execution. A changed `TSC_AUX` or backwards tick aborts the run. A constant virtual CPU ID cannot rule out movement between host cores, interrupts or hypervisor pauses. The counter measures elapsed ticks at its own frequency. Processor core cycles require a separate measurement.

For display, divide each process's ticks by its median ticks/ns from six comparisons to `CLOCK_MONOTONIC_RAW`, three before and three after the scans, each across a 5 ms sleep. The kernel clock may use the same TSC. Calibration establishes scale and checks drift, without proving accuracy or fine time resolution. The greatest common divisor of observed interval lengths describes their empirical grid.

For each population, take nearest-rank quantiles within each process, then the median across eight processes. The maximum is the worst observation across all eight. Compare paired block ranks in raw ticks to avoid creating winners from conversion noise. A selected-only p99.9 rests on roughly 14 observations per process. The repetitions share records and machine conditions, so treating every sample as an independent trial would overstate precision.

**Keep the empty distribution visible.** Subtracting a percentile of empty brackets from the same percentile of decode brackets cannot recover a percentile of uninstrumented decoder cost. Fences change overlap and the recording stream changes memory traffic. Where the signals occupy the same few bins, report that resolution limit. Large outliers also need independent scheduling or hardware evidence for attribution.
