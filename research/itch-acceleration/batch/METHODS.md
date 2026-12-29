# Two executions per vector

The [C++ probe](probe.cpp) starts with **contiguous 31-byte ITCH Order Executed payloads**. A recorder that has already separated events by type could supply this representation. Extracting and packing such a batch from mixed traffic would cost additional work, require storage and potentially delay the first event. The experiment excludes that work and cannot justify batching a live heterogeneous stream.

Each implementation checks that the input divides into whole records, the output has capacity and each record is an E. A failed call invalidates the whole output. The caller supplies disjoint storage. All four paths write the same 32-byte event for every record, with zero-extended stock locate, 48-bit timestamp, executed shares and match number in four native unsigned 64-bit slots. No fields are extracted in advance.

| Path | Work in the timed loop |
|---|---|
| Generated | Supply a fixed 31-byte span to FeedForge's generated matches decoder. Require an emitted E and materialize the event through its sink. Inlining can eliminate impossible lengths and tags. |
| Scalar | Read the fields directly with fixed-size copies and byte swaps. Assemble the timestamp from two bytes then four bytes. This is the specialized baseline. |
| SSSE3 | Shuffle bytes within each of two 128-bit loads for one record. |
| AVX2 | Place two records' heads in separate 128-bit halves, repeat for their tails, then shuffle both records at once. Permute the halves back to event order. Use the scalar path for an odd last record. |

The SIMD paths read byte ranges **0–15** and **15–30** inclusive, duplicating one byte without crossing the record end. A shuffle reverses each big-endian field and zero-fills the remaining bytes. The 31-byte stride changes alignment on every record. Wider registers buy parallel extraction at the cost of lane assembly and reordering. A one-record AVX2 call only takes its scalar tail.

The baseline translation unit targets ordinary x86-64. Function attributes enable SSSE3 and AVX2 locally. The runner requires CPU support for both before starting so a fallback can never masquerade as a vector result. A caller on a less capable system could select the self-contained scalar kernel. Running the suite requires Linux x86-64 with both instruction sets, GCC, Clang, sanitizer runtimes and GNU objdump.

## Checks and evidence

The [driver](experiment.py) builds optimized and ASan+UBSan executables with both compilers. All four binaries run all four kernels over 13 odd and even lengths at every input offset from 0 to 63. Each allocation ends with the last record. Cases include empty input, a truncated record, insufficient output capacity and wrong tags in the first, middle or last slot. Optimized disassembly is saved for all eight compiler/kernel combinations. Build and verification both require a 256-bit byte shuffle and a cross-lane permute in the paired implementation.

A deterministic SplitMix64 stream fills the 30 bytes after each E. The bytes cover the full field widths without imposing market semantics. A byte-at-a-time reader compares every output field before and after timing. The checked-in observer values pin a rotating digest of all four output fields in order. From this directory, `python3 experiment.py` independently regenerates and checks all eight stream prefixes. Run `python3 -m unittest -q` for the shorter offline tests.

## Reading the timings

Use eight interleaved rounds of compiler and size combinations. Each block runs one fresh process and reuses the same input and output for all four paths. Two independently relabeled four-row Williams designs balance positions and immediate predecessors. Each lane gets a checked warmup, then doubles repeat count until reaching 2 ms. Keep all three measured passes at this count. Each repetition includes the batch call, validation, full output stores, a success check and a compiler barrier exposing the output. Data generation, allocation and the reference scan stay outside the timer. Repeated access is warm by design. The largest case uses 31 MiB of input and 32 MiB of output.

The basic estimate is a process median divided by repetitions and records. Report the median and relative median absolute deviation across eight blocks. Compare paths via the exponentiated median log time ratio to scalar within the same blocks. Flag a block for a lane if any sample lasts 1 ms or less or if the three-sample range exceeds 20% of the median. Keep all flagged observations. Small batches are particularly sensitive to call overhead. These results describe throughput per record for ready-made batches, with no measurement of waiting time.
