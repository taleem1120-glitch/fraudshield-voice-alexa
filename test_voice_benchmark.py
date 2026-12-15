"""Check measured and undefined rates on one-class transcript cohorts."""
import unittest

from evaluation.voice_benchmark import score


class VoiceBenchmarkTests(unittest.TestCase):
    def test_only_negatives_distinguishes_null_and_observed_zero(self):
        result = score(iter([(False, False), (False, True)]))
        self.assertEqual(result, dict(tp=0, fp=1, fn=0, tn=1, precision=0.0,
                                      recall=None, f1=0.0, fpr=0.5, fnr=None))

    def test_only_positives_report_null_false_positive_rate(self):
        result = score([(True, True), (True, False)])
        self.assertEqual(result["recall"], 0.5)
        self.assertEqual(result["fnr"], 0.5)
        self.assertIsNone(result["fpr"])

    def test_empty_cohort_reports_no_measured_rates(self):
        result = score([])
        self.assertTrue(all(result[key] == 0 for key in ("tp", "fp", "fn", "tn")))
        self.assertTrue(all(result[key] is None for key in ("precision", "recall", "f1", "fpr", "fnr")))
