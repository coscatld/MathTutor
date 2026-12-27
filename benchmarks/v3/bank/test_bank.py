"""Full release reproducibility and fail-closed checks, without running a model."""

import json
import random
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from .__main__ import inspect
from .audit import audit, validate_row
from .build import LABELS, REPORT, SIZE, assemble, serialize
from .checks import reduce_rows, solve
from .generate import draw
from .templates import TEMPLATES


class BankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = assemble()

    def test_release_reproducibility(self):
        manifest = audit(self.rows)
        self.assertEqual(manifest, json.loads(REPORT.read_text(encoding="utf-8")))
        self.assertEqual(manifest["reverified"], 4608)
        self.assertEqual(len(self.rows["dev"]), 3456)
        self.assertEqual(len(self.rows["test"]), 1152)

    def test_family_and_difficulty_stratification(self):
        def families(split, domain, level):
            return {
                r["family"]
                for r in self.rows[split]
                if r["domain"] == domain and r["difficulty"] == level
            }

        for domain in ("high_school", "calculus", "linear_algebra", "statistics"):
            for level in (1, 2, 3):
                dev = families("dev", domain, level)
                test = families("test", domain, level)
                self.assertEqual((len(dev), len(test), len(dev & test)), (3, 1, 0))

    def test_separate_seed_unfiltered_questions(self):
        # Exercise even draws that would be filtered by the distractor selector.
        for key, (_, template) in TEMPLATES.items():
            generator = random.Random("audit-full-range-" + key)
            verified = 0
            for _ in range(150):
                sample = draw(key, generator)
                if not sample:
                    continue
                args, value, _, _ = sample
                self.assertEqual(solve(key, template.format(*args)), Fraction(value), key)
                verified += 1
            self.assertGreater(verified, SIZE // 2, key)

    def test_wrong_key_is_not_a_valid_solution(self):
        for row in self.rows["dev"][:8]:
            changed = dict(row, answer=LABELS[(LABELS.index(row["answer"]) + 1) % 4])
            with self.assertRaisesRegex(ValueError, "incorrect key"):
                validate_row(changed, "dev")

    def test_text_and_split_tampering(self):
        row = self.rows["dev"][0]
        for changed in [
            dict(row, question=row["question"] + "?"),
            dict(row, explanation="无"),
            dict(row, family="unknown"),
            dict(row, verification="ok"),
            dict(row, difficulty=0),
            dict(row, domain="other"),
            dict(row, split="test"),
        ]:
            with self.assertRaises(ValueError):
                validate_row(changed, "dev")
        with self.assertRaises(ValueError):
            validate_row(row, "test")

    def test_equivalent_choices_fail(self):
        row = self.rows["dev"][0]
        options = list(row["choices"])
        x = Fraction(options[0])
        options[1] = f"{2 * x.numerator}/{2 * x.denominator}"
        with self.assertRaisesRegex(ValueError, "equivalent"):
            validate_row(dict(row, choices=options), "dev")

    def test_invalid_stems(self):
        for key, params in [
            ("c01", (3, 2, 7, 3)),
            ("c07", (1, 2, 4, 7, 1, 2)),
            ("h11", (4, 99, 1)),
            ("h04", (5, 10)),
            ("s12", (9, 8)),
        ]:
            with self.assertRaises(ValueError):
                solve(key, TEMPLATES[key][1].format(*params))
        with self.assertRaisesRegex(ValueError, "malformed"):
            solve("h02", "unexpected wording")

    def test_rational_elimination(self):
        det, solution = reduce_rows(((0, 2), (3, 4)), (3, 8))
        self.assertEqual(det, -6)
        self.assertEqual(solution, [Fraction(2, 3), Fraction(3, 2)])
        self.assertEqual(reduce_rows(((1, 1), (2, 2)))[0], 0)
        with self.assertRaises(ValueError):
            reduce_rows(((1, 1), (2, 2)), (1, 2))

    def test_serialized_tampering(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            folder = Path(tmp)
            for split, rows in self.rows.items():
                path = folder / f"{split}.jsonl"
                path.write_bytes(serialize(rows).encode("utf-8"))
            self.assertEqual(inspect(folder)["total"], 4608)
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            with self.assertRaisesRegex(ValueError, "canonical"):
                inspect(folder)


if __name__ == "__main__":
    unittest.main()
