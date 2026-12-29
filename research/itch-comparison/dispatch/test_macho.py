"""Host-independent tests of thin arm64 section extraction and evidence capture."""
import hashlib
from pathlib import Path
from struct import pack_into
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import macho


BASE = 0x100000000
CODE = bytes.fromhex("000000b4 00001fd6 c0035fd6 c0035fd6")
NAME = "__ZN5study18replay_binary_fileI8ReceiverEE"
SYMBOLS = f"{BASE:016x} T {NAME}\n{BASE+12:016x} t _next\n"
ASM = """a.out:
(__TEXT,__text) section
0000000100000000  cbz x0, 0x100000008
0000000100000004  d61f0000  br x0
0000000100000008  c0 03 5f d6  ret
000000010000000c  ret
"""


def executable():
    image = bytearray(256 + len(CODE))
    pack_into("<8I", image, 0, 0xfeedfacf, 0x0100000c, 0, 2, 1, 152, 0, 0)
    pack_into("<II16sQQQQiiII", image, 32, 0x19, 152, b"__TEXT", BASE - 256,
              len(image), 0, len(image), 7, 5, 1, 0)
    pack_into("<16s16sQQIIIIIIII", image, 104, b"__text", b"__TEXT", BASE, len(CODE),
              256, 2, 0, 0, 0x80000400, 0, 0, 0)
    image[256:] = CODE
    return image


class MachOTest(unittest.TestCase):
    def test_file_metadata_excluded(self):
        image = executable()
        self.assertEqual(macho._text(image), (BASE, CODE))
        image[25] ^= 1
        self.assertEqual(macho._text(image + b"signature"), (BASE, CODE))

    def test_malformed_sections(self):
        for off, value in ((0, 0xcafebabe), (4, 0x01000007), (12, 1), (16, 2), (20, 144),
                           (36, 0), (36, 2048), (96, 2), (104, 0), (144, 65536), (152, 4),
                           (168, 1)):
            with self.subTest(off=off, value=value), self.assertRaises(ValueError):
                image = executable()
                pack_into("<I", image, off, value)
                macho._text(image)
        for length in (0, 31, 141, 271):
            with self.assertRaises(ValueError):
                macho._text(executable()[:length])

    def test_missing_or_ambiguous_replay(self):
        for nm in (SYMBOLS.replace(NAME, "_main"), SYMBOLS.replace("_next", NAME)):
            self.assertIsNone(macho._replay(BASE, CODE, nm, ASM))
        self.assertIsNone(macho._replay(BASE, CODE, SYMBOLS, "partial"))

    @patch("macho.subprocess.check_output")
    def test_capture(self, run):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "apple-orders-switch"
            path.write_bytes(executable())
            out = Path(folder) / "reports"
            replies = {"lipo": "arm64\n", "otool": ASM, "size": "__text 16\n", "nm": SYMBOLS}
            run.side_effect = lambda cmd, **kw: replies[cmd[3]]
            info = macho.capture(path, out)
            self.assertNotIn(folder, str(info))
            self.assertEqual(info["text_sha256"], hashlib.sha256(CODE).hexdigest())
            self.assertEqual(info["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(info["replay"]["span_bytes"], 12)
            self.assertEqual(info["replay"]["indirect_jumps"], 1)
            self.assertEqual(info["replay"]["conditional_jumps"], 1)
            self.assertEqual(len(info["reports"]), 4)
            for name, digest in info["reports"].items():
                self.assertEqual(digest, hashlib.sha256((out / name).read_bytes()).hexdigest())
            replies["nm"] = "/Users/private/build"
            with self.assertRaises(ValueError):
                macho.capture(path, out)
            replies["lipo"] = "arm64 x86_64"
            with self.assertRaises(ValueError):
                macho.capture(path, out)


if __name__ == "__main__":
    unittest.main()
