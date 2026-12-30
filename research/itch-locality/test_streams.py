"""Independent frame, key and phase checks on the synthetic locality streams."""
from hashlib import sha256
from pathlib import Path
import runpy
from struct import Struct
import unittest

import streams

PREVIOUS = runpy.run_path(str(Path(__file__).resolve().parent.parent / "itch-latency/tapes.py"))
HASHES = {
    "hot": "d7292dee5bf3966ba6c4bd183ec238c7a1184ea9f2a4cec1581044bd457949a1",
    "wide": "38e9f9b1d256d021fd4fef80a54fc3bec4966ed5cc88783546457893864d7e53",
    "rotate": "e4353301d260ed041fad227b3a89be407f19d144119b04548c64f798803d1fb7",
    "slow": "78cda3b64a4f42ca30e75c7d74ca4e62453c63c4fca435272993b065238131e8",
    "fast": "06203ce7aa00536e1a699969f94d3f56c66731e7ac2ebefd20f602bc7c8e537e",
    "skew": "ba2ba13cd0319509402b14c1a40417143f8e0c7232536b1ca628edf6d15924ab",
    "mixed": "bfe49b41d5764d62b3c3809968d2d01d8ef37116f09f921d83b70fa743eeaa44",
    "sparse": "7920734f7f2d695fd24948c4c9e0c25685633d56826fd6650ec5997ff337250b",
}


def recover(data, original):
    """Undo only selected locate fields using offsets decoded from the prior frames."""
    prefix = Struct(">HcH")
    restored = bytearray(data)
    keys = []
    pos = 0
    while pos < len(original):
        size, tag, _ = prefix.unpack_from(original, pos)
        if tag in (b"E", b"C", b"P"):
            keys.append(prefix.unpack_from(data, pos)[2])
            restored[pos + 3:pos + 5] = original[pos + 3:pos + 5]
        else:
            keys.append(None)
        pos += size + 2
    if pos != len(original) or restored != original:
        raise ValueError("Unexpected framing, skipped record or non-locate change")
    return keys


class Streams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = {}
        for name in HASHES:
            data = streams.make(name)
            if sha256(data).hexdigest() != HASHES[name]:
                raise ValueError(f"Changed locality stream {name}")
            rate = name if name in ("mixed", "sparse") else "dense"
            cls.keys[name] = recover(data, PREVIOUS["original"](rate))

    def test_controls_and_counts(self):
        self.assertEqual(streams.CASES, tuple(HASHES))
        for name in ("hot", "wide"):
            self.assertEqual(HASHES[name], PREVIOUS["REFS"]["dense-" + name]["sha256"])
        expected = (64, 56749, 1024, 41382, 41516, 37880, 25843, 1772)
        for name, rows in zip(HASHES, expected, strict=True):
            keys = self.keys[name]
            self.assertEqual(len(keys), 131072)
            self.assertEqual(len(set(keys) - {None}), rows)
            events = {"mixed": 65536, "sparse": 3434}.get(name, 131072)
            self.assertEqual(len(keys) - keys.count(None), events)
        self.assertEqual([x & 63 for x in self.keys["wide"]], self.keys["hot"])

    def test_labels(self):
        for name in ("hot", "wide", "rotate"):
            self.assertEqual(streams.labels(name), [name == "wide"] * 2048)
        for name, length in (("slow", 128), ("fast", 4), ("skew", 64), ("mixed", 128), ("sparse", 128)):
            cycle = [False] * length + [True] * length
            self.assertEqual(streams.labels(name), cycle * (1024 // length))
        for f in (streams.make, streams.labels):
            with self.assertRaises(ValueError):
                f("invalid")

    def test_rotating_and_fixed_sets(self):
        hot, rotating = self.keys["hot"], self.keys["rotate"]
        seen = set()
        for start in range(0, 131072, 8192):
            epoch = slice(start, start + 8192)
            # Each hot index always maps to exactly one scattered row in this epoch.
            mapping = set(zip(hot[epoch], rotating[epoch], strict=True))
            self.assertEqual(len(mapping), 64)
            palette = set(rotating[epoch])
            self.assertEqual(len(palette), 64)
            self.assertTrue(seen.isdisjoint(palette))
            self.assertGreater(max(palette) - min(palette), 60000)
            seen.update(palette)

        fixed = dict(zip(hot[:8192], rotating[:8192], strict=True))
        for name in ("slow", "fast", "mixed", "sparse"):
            labels = streams.labels(name)
            for i, key in enumerate(self.keys[name]):
                if key is not None:
                    expected = self.keys["wide"][i] if labels[i // 64] else fixed[hot[i]]
                    self.assertEqual(key, expected)

    def test_skew(self):
        draws = PREVIOUS["corpus"]["splitmix64"](0x534B4557)
        wide_draws = [0, 0]
        for i, key in enumerate(self.keys["skew"]):
            phase = (i // 4096) % 2
            choose_wide = next(draws) % 100 < (5, 80)[phase]
            wide_draws[phase] += choose_wide
            self.assertEqual(key, self.keys["wide" if choose_wide else "rotate"][i])
        self.assertEqual(wide_draws, [3259, 52422])


if __name__ == "__main__":
    unittest.main()
