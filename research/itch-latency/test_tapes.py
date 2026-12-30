"""Check locality pairing independently of the code that rewrites the tapes."""
from hashlib import sha256
import unittest

import tapes


def frames(data):
    pos = 0
    while pos < len(data):
        end = pos + 2 + int.from_bytes(data[pos:pos + 2], "big")
        if end <= pos + 2 or end > len(data):
            raise ValueError("Bad frame boundary")
        yield data[pos:end]
        pos = end


class Tapes(unittest.TestCase):
    def test_streams_are_paired(self):
        self.assertEqual(set(tapes.REFS), {f"{case}-{locality}" for case in tapes.CASES
                                          for locality in tapes.LOCALITIES})
        dense = tapes.generate("dense", "wide")
        for case, expected in (("dense", 131072), ("mixed", 65536), ("sparse", 3434)):
            source = tapes.original(case)
            hot = tapes.generate(case, "hot")
            wide = tapes.generate(case, "wide")
            self.assertEqual((len(source), len(hot), len(wide)), (4718592,) * 3)
            events = count = 0
            keys = set()
            for old, h, w, anchor in zip(frames(source), frames(hot),
                                         frames(wide), frames(dense), strict=True):
                count += 1
                if old[2] in b"ECP":
                    events += 1
                    key = int.from_bytes(w[3:5], "big")
                    keys.add(key)
                    self.assertEqual(w[3:5], anchor[3:5])
                    self.assertEqual(int.from_bytes(h[3:5], "big"), key & 63)
                    self.assertEqual(old[:3] + old[5:], h[:3] + h[5:])
                    self.assertEqual(old[:3] + old[5:], w[:3] + w[5:])
                else:
                    self.assertEqual(h, old)
                    self.assertEqual(w, old)
            self.assertEqual((count, events), (131072, expected))
            self.assertEqual(len(keys), tapes.REFS[case+"-wide"]["touched"])
            self.assertEqual({k & 63 for k in keys}, set(range(64)))
            for loc, tape in (("hot", hot), ("wide", wide)):
                ref = tapes.REFS[f"{case}-{loc}"]
                self.assertEqual(ref["sha256"], sha256(tape).hexdigest())
                self.assertEqual(ref["original_sha256"], sha256(source).hexdigest())

    def test_repeat_and_reject_unknown(self):
        self.assertEqual(tapes.generate("mixed", "hot"), tapes.generate("mixed", "hot"))
        for args in (("other", "hot"), ("dense", "other")):
            with self.assertRaises(ValueError):
                tapes.generate(*args)


if __name__ == "__main__":
    unittest.main()
