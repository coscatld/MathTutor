"""Metamorphic checks for the tutor's explanation verifier, not student scores."""
import unittest

from mathtutor.application.math_claims import certify, extract_statements
from mathtutor.application.verification_backend import InProcessVerificationBackend


class InequalityNotationTest(unittest.IsolatedAsyncioTestCase):
    async def test_correct_and_reversed_directions_across_notations(self):
        backend = InProcessVerificationBackend()
        ascii_ops = ("<=", ">=")
        for operators in (ascii_ops, ("≤", "≥"), (r"\le", r"\ge"), (r"\leq", r"\geq"),
                          (r"\leqslant", r"\geqslant")):
            for bound in (-5, -2, 0, 1, 2, 7):
                for index, op in enumerate(ascii_ops):
                    anchor = ("linear_inequality", f"2x {op} {2 * bound}")
                    for direction, symbol in enumerate(operators):
                        text = f"所以 $x {symbol} {bound}$。"
                        with self.subTest(anchor=anchor, text=text):
                            result = await certify(text, backend, anchor=anchor)
                            self.assertEqual(result.counts(), {
                                "verified": int(direction == index),
                                "refuted": int(direction != index),
                                "unchecked": 0,
                            })

    def test_control_word_boundaries(self):
        self.assertEqual(extract_statements(r"$x \lemon 2$"), [])
        self.assertEqual(extract_statements(r"$x \general 2$"), [])
        for op, expected in ((r"\leq", "<="), (r"\geq", ">=")):
            statements = extract_statements(r"$\left(x\right)" + op + "2$")
            self.assertEqual([item.text for item in statements], [f"(x){expected}2"])


if __name__ == "__main__":
    unittest.main()
