import json
from pathlib import Path
import tempfile
import unittest
from evaluation.benchmark_data import MAX_TRANSCRIPT, read_cases, verify_disjoint


class BenchmarkDataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_disjoint_balanced_examples(self):
        a = self.write("a.json", [["en", True, "First probe"], ["ar", False, "موعد غد"]])
        b = self.write("b.json", [["en", False, "Second probe"]])
        self.assertEqual(sum(verify_disjoint([a, b], {"general": ["Training text"]}).values()), 3)

    def test_duplicate_within_file_ignores_case_width_and_space(self):
        p = self.write("a.json", [["en", True, "Ｆoo bar"], ["ar", False, "foo   BAR"]])
        with self.assertRaisesRegex(ValueError, "repeated"):
            read_cases(p)

    def test_duplicate_across_files_even_with_different_label(self):
        a = self.write("a.json", [["en", True, "Same probe"]])
        b = self.write("b.json", [["ar", False, "same PROBE"]])
        with self.assertRaisesRegex(ValueError, "overlap"):
            verify_disjoint([a, b], {})

    def test_training_overlap(self):
        a = self.write("a.json", [["en", True, "Training text"]])
        with self.assertRaisesRegex(ValueError, "training"):
            verify_disjoint([a], {"general": ["training TEXT"]})

    def test_malformed_rows(self):
        for row in [[], ["en", 1, "probe"], ["all", True, "probe"], ["en", True, 4], [[], True, "probe"], ["en", True, " "], ["en", True, "x"*(MAX_TRANSCRIPT+1)]]:
            with self.subTest(row=str(row)[:50]), self.assertRaises(ValueError):
                read_cases(self.write("a.json", [row]))

    def test_empty_and_nonlist(self):
        for data in ([], {}, None):
            with self.subTest(data=data), self.assertRaises(ValueError):
                read_cases(self.write("a.json", data))

    def test_prompt_boundary(self):
        p = self.write("a.json", [["en", True, "x"*MAX_TRANSCRIPT]])
        self.assertEqual(len(read_cases(p)[0][2]), MAX_TRANSCRIPT)


if __name__ == "__main__":
    unittest.main()
