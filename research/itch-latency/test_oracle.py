"""Independent checks on synthetic, marker-free match streams."""
import unittest

from oracle import expected


def frame(tag, locate, ns, shares, match):
    length = {"E": 31, "C": 36, "P": 44}[tag]
    header = tag.encode() + locate.to_bytes(2, "big") + b"xx" + ns.to_bytes(6, "big")
    qty = shares.to_bytes(4, "big")
    trade_id = match.to_bytes(8, "big")
    if tag == "P":
        body = b"abcdefghB" + qty + b"STOCK   1234" + trade_id
    else:
        body = b"abcdefgh" + qty + trade_id + (b"N1234" if tag == "C" else b"")
    return length.to_bytes(2, "big") + header + body


def sparse_digest(rows):
    # Jump over empty locates with modular exponentiation. Only hand-written
    # expected rows enter this calculation, in ascending locate order.
    base, modulus = 1099511628211, 1 << 64
    digest = 14695981039346656037
    start = 0
    for locate, row in sorted(rows.items()):
        digest = digest * pow(base, 8 * (locate - start), modulus) % modulus
        for word in row:
            digest = ((digest ^ word) * base) % modulus
        start = locate + 1
    return digest * pow(base, 8 * (65536 - start), modulus) % modulus


class ActivityTests(unittest.TestCase):
    def test_skips(self):
        skip = b"\x00\x24A" + bytes(35)
        for data in (b"", skip + skip):
            self.assertEqual(expected(data, 13),
                             dict(events=0, words=[0] * 4, digest=sparse_digest({}), touched=0))

    def test_full_width_fields_and_repeats(self):
        ns, qty, match = (1 << 48) - 1, (1 << 32) - 1, (1 << 64) - 1
        records = (frame("C", 65535, 12, 5, 19) + frame("P", 0, ns, qty, match)
                   + frame("E", 65535, 7, 6, 20) + frame("E", 65535, 4, 7, 21))
        once, repeated = expected(records, 1), expected(records, 3)
        self.assertEqual(repeated["words"], once["words"])
        for passes, result in [(1, once), (3, repeated)]:
            self.assertEqual((result["events"], result["touched"]), (4, 2))
            self.assertEqual(result["digest"], sparse_digest({
                0: [0, 0, 0, 0, passes, passes * qty, ns, match],
                65535: [2 * passes, 13 * passes, passes, 5 * passes, 0, 0, 4, 21]}))

    def test_last_seen_and_sequence(self):
        a, b = frame("C", 1, 3, 4, 5), frame("E", 1, 6, 7, 8)
        # Last update differs despite equal totals.
        self.assertNotEqual(expected(a + b, 1)["digest"], expected(b + a, 1)["digest"])
        # With the last update fixed, only the ordered observer notices this permutation.
        left, right = expected(a + b + a, 1), expected(b + a + a, 1)
        self.assertEqual(left["digest"], right["digest"])
        self.assertNotEqual(left["words"], right["words"])

    def test_bad_inputs(self):
        for count in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                expected(b"", count)
        for data in (b"\x00", b"\x00\x00", frame("E", 1, 2, 3, 4)[:-1]):
            with self.assertRaises(ValueError):
                expected(data, 1)


if __name__ == "__main__":
    unittest.main()
