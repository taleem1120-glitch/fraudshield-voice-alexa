import concurrent.futures
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from trial_budget import TrialBudget


class TrialBudgetTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "trial.sqlite3"

    def open(self, limit=2, key="fixture"):
        budget = TrialBudget(self.path, limit, key, connections=1, lease_seconds=20)
        self.addCleanup(budget.db.close)
        return budget

    def test_replay_and_quota_survive_reopening(self):
        original = self.open()
        lease = original.reserve()
        original.admit(lease, "CA" + "a" * 32)
        original.release(lease)
        reopened = self.open()
        lease = reopened.reserve()
        with self.assertRaises(ValueError):
            reopened.admit(lease, "CA" + "A" * 32)
        reopened.admit(lease, "CA" + "b" * 32)
        reopened.release(lease)
        self.assertIsNone(original.reserve())

    def test_restart_reclaims_expired_lease_but_consumed_call_remains(self):
        original = self.open()
        with patch("trial_budget.time", return_value=100):
            lease = original.reserve()
            original.admit(lease, "CA" + "a" * 32)
            self.assertIsNone(self.open().reserve())
        with patch("trial_budget.time", return_value=121):
            reopened = self.open()
            self.assertIsNotNone(reopened.reserve())
            with self.assertRaises(ValueError):
                original.admit(lease, "CA" + "b" * 32)
            self.assertEqual(reopened.count_calls(), 1)

    def test_parallel_connections_share_one_slot(self):
        self.open()

        def reserve():
            budget = TrialBudget(self.path, 2, "fixture", 1, 20)
            try:
                return budget.reserve()
            finally:
                budget.db.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(sum(result is not None for result in pool.map(lambda _: reserve(), range(6))), 1)

    def test_credential_rotation_cannot_reuse_existing_ledger(self):
        self.open()
        with self.assertRaisesRegex(ValueError, "credential mismatch"):
            self.open(key="new")

    def test_reopening_cannot_silently_raise_the_call_limit(self):
        self.open(limit=1)
        with self.assertRaisesRegex(ValueError, "call limit mismatch"):
            self.open(limit=2)
