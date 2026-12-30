# Unseen consumers

Each consumer takes the address of replay to retain its definition. Count tracks events by type. Its second variant marks the sink operator `noinline`. Ticker tracks shares, gaps and largest matches per stock locate and type. The final case puts count and ticker in one translation unit.

- feedforgec 1.2.0
- g++ (Debian 14.2.0-19) 14.2.0
- Debian clang version 19.1.7 (3+b1)
- GNU nm (GNU Binutils for Debian) 2.44
- GNU size (GNU Binutils for Debian) 2.44

Compiled with `-std=c++23 -O3 -DNDEBUG -fno-lto -mssse3 -DITCH_MATCHES -DITCH_TIMED`.

| Tool | Consumer | Replay symbols | Visitor symbols | Sink symbols | Choice | Exact object | Text bytes |
|---|---|---:|---:|---:|---|---|---:|
| gcc | count | 1 | 0 | 0 / 0 / 0 | replay | yes | 914 / 914 / 914 |
| gcc | noinline count | 1 | 0 | 3 / 3 / 3 | replay | yes | 888 / 888 / 904 |
| gcc | ticker | 1 | 0 | 0 / 0 / 0 | replay | yes | 1779 / 1779 / 1746 |
| gcc | both | 2 | 0 | 0 / 0 / 0 | replay | yes | 2693 / 2693 / 2660 |
| clang | count | 1 | 0 | 0 / 0 / 0 | replay | yes | 986 / 986 / 1033 |
| clang | noinline count | 1 | 0 | 3 / 3 / 3 | replay | yes | 1648 / 1648 / 1648 |
| clang | ticker | 1 | 1 | 0 / 0 / 0 | inline | yes | 1826 / 1715 / 1715 |
| clang | both | 2 | 1 | 0 / 0 / 0 | replay | yes | 2812 / 2812 / 2748 |

Replay and visitor counts come from the ordinary object. Triples are ordinary / adaptive / forced. Exact means byte equality with the selected control, including non-code sections. Text sums `.text` and `.text.*` before linking.

Multiple replay definitions force fallback. The selector looks for a generated visitor symbol. A user callback can remain out of line even with a forced visitor. Symbol counts do not measure call frequency or speed.
