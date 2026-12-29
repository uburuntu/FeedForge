"""Correctness checks for the protocol's independent, untimed observer."""
import tomllib
import unittest
from pathlib import Path

from reference import match_trace, reference


FIXTURES = Path(__file__).resolve().parents[2] / "tests/fixtures/itch50"


def frame(payload):
    return len(payload).to_bytes(2, "big") + payload


def expected_words(rows):
    """Evaluate each lane separately with division and unsigned modular arithmetic."""
    lanes = []
    for i in range(4):
        value = 0
        for row in rows:
            for field in row[i::4]:
                carry, low = divmod(value * 8192, 2**64)
                value = (low + carry + field + 1) % 2**64
        lanes.append(value)
    return lanes


class ReferenceTest(unittest.TestCase):
    def test_empty_and_skipped(self):
        for data, frames in [(b"", 0), (frame(b"S" + bytes(11)), 1)]:
            for name in ("orders", "matches"):
                self.assertEqual(reference(data, name), dict(
                    frames=frames, bytes=len(data), events=0, words=[0, 0, 0, 0]))
            self.assertEqual(match_trace(data), b"")
        with self.assertRaises(ValueError):
            reference(b"", "other")

    def reject(self, data):
        for name in ("orders", "matches"):
            with self.assertRaises(ValueError):
                reference(data, name)
        with self.assertRaises(ValueError):
            match_trace(data)

    def test_bad_framing(self):
        valid = frame(b"D" + bytes(18))
        for tail in (b"\x00", b"\x00\x00", b"\x00\x00" + valid, valid[:-1],
                     frame(b"?"), frame(b"S" + bytes(10)), frame(b"E" + bytes(31))):
            with self.subTest(tail=tail):
                self.reject(valid + tail)

    def test_wide_fields_and_tracking(self):
        # P places the quantity and match at different offsets from E/C.
        payload = bytes.fromhex(
            "50 abcd ffff fedcba987654 ffffffffffffffff 42 deadbeef "
            "5445535420202020 81234567 9988776655443322")
        altered = payload[:3] + b"\x00\x00" + payload[5:]
        data = frame(payload) + frame(altered)
        header = [ord("P"), 0xabcd, 0xfedcba987654]
        broad = header + [2**64 - 1, ord("B"), 0xdeadbeef, 0x5445535420202020,
                          0x81234567, 0x9988776655443322]
        sparse = header + [0xdeadbeef, 0x9988776655443322]
        for name, row in (("orders", broad), ("matches", sparse)):
            self.assertEqual(reference(data, name), dict(
                frames=2, bytes=92, events=2, words=expected_words([row, row])))
        self.assertEqual(match_trace(data), 2 * bytes.fromhex(
            "50 abcd fedcba987654 deadbeef 9988776655443322"))

    @unittest.skipUnless(FIXTURES.is_dir(), "requires FeedForge fixture manifests")
    def test_reviewed_fixtures(self):
        # Use reviewed expected values, independent of the observer's format strings.
        records, orders, matches = [], [], []
        for path in sorted(FIXTURES.glob("*.toml")):
            item = tomllib.loads(path.read_text())
            payload = bytes.fromhex(item["raw_hex"])
            records.append(frame(payload))
            with self.subTest(path=path.name):
                self.reject(frame(payload[:-1]))
                self.reject(frame(payload + b"\x00"))
            fields = item["expected_fields"]
            tag = fields["message_type"]
            projection = item["expected_order_events"]
            if projection["result"] == "emit":
                values = [fields[name] for name in projection["fields"]]
                orders.append([ord(tag)] + [int.from_bytes(v.encode("ascii"), "big")
                                             if isinstance(v, str) else v for v in values])
            if tag in "ECP":
                qty = fields["shares" if tag == "P" else "executed_shares"]
                matches.append([ord(tag), fields["stock_locate"], fields["timestamp"],
                                qty, fields["match_number"]])
        data = b"".join(records)
        self.assertEqual((len(records), len(data), len(orders), len(matches)), (23, 740, 8, 3))
        for name, rows in (("orders", orders), ("matches", matches)):
            self.assertEqual(reference(data, name), dict(
                frames=23, bytes=740, events=len(rows), words=expected_words(rows)))
        self.assertEqual(match_trace(data), b"".join(
            word.to_bytes(size, "big") for row in matches
            for word, size in zip(row, (1, 2, 6, 4, 8), strict=True)))


if __name__ == "__main__":
    unittest.main()
