"""Static site classification and Callgrind evidence checks without running a benchmark."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_code import _role, _summary
from simulate import parse_profile


class InspectionTest(unittest.TestCase):
    def test_jump_and_call_operands(self):
        code = {0: (2, "jne 0x8"), 2: (2, "jmp 0x9"), 4: (3, "notrack jmp *%rax"),
                7: (2, "call *%rbx"), 9: (5, "call 0x20"), 14: (1, "ret")}
        report = _summary(0, 15, code, range(0))
        for key in ("conditional_jumps", "direct_jumps", "indirect_jumps", "direct_calls",
                    "indirect_calls", "returns"):
            self.assertEqual(report[key], 1)
        self.assertEqual(report["indirect_sites"], ["0x4", "0x7"])
        with self.assertRaises(ValueError):
            _summary(0, 10, code, range(0))

    def test_symbol_categories(self):
        self.assertEqual(_role("measurement::run(int, char**)::$_2::operator()()"), "enclosing")
        self.assertEqual(_role("prepare(Trace&)::{lambda()#2}::operator()()"), "enclosing")
        self.assertEqual(_role("test::replay_binary_file<Receiver>(...)"), "replay")
        self.assertEqual(_role("test::decode_one<Receiver>(...)"), "decoder")

    def test_callgrind_implicit_trailing_zeros(self):
        profile = """positions: line
events: Ir I1mr Bc Bcm Bi Bim
summary: 42 1 6 2
cfn=study::replay_binary_file<Receiver>(...)
calls=3 0
0 42 1 6 2
totals: 42 1 6 2
"""
        self.assertEqual(parse_profile(profile), dict(Ir=42, I1mr=1, Bc=6, Bcm=2, Bi=0, Bim=0))
        for old, new in (("calls=3", "calls=2"), (" Bi Bim", ""), ("totals: 42", "totals: 43"),
                         ("0 42 1", "0 41 1"), ("totals:", "missing:")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse_profile(profile.replace(old, new))


if __name__ == "__main__":
    unittest.main()
