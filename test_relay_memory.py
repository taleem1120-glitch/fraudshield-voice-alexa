import os
from pathlib import Path
import tempfile
import unittest
from evaluation.relay_memory import private_memory, summarize


def row(rss, uss=None, count=100, errors=0):
    return {'requested_sessions': count, 'completed': count-errors, 'errors': errors,
            'server_after': {'rss_kib': rss, 'uss_kib': uss, 'fds': 11}}


class MemoryDiagnosticsTests(unittest.TestCase):
    def test_private_memory_units_and_sum(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / '42'; p.mkdir()
            (p / 'smaps_rollup').write_text('Pss: 120 kB\nPrivate_Clean: 12 kB\nPrivate_Dirty: 20 kB\nPrivate_Hugetlb: 4 kB\n')
            self.assertEqual(private_memory(42, root), {'pss_kib': 120, 'uss_kib': 36})
    def test_missing_is_not_zero(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(private_memory(42, root), {'pss_kib': None, 'uss_kib': None})
    def test_live_proc(self):
        if not Path('/proc/self/smaps_rollup').exists():
            self.skipTest('Linux smaps_rollup unavailable')
        self.assertGreater(private_memory(os.getpid())['uss_kib'], 0)
    def test_plateau_after_warmup(self):
        result = summarize([row(x, x//2) for x in [20, 40, 60, 60, 60, 60]])
        self.assertEqual(result['metrics']['rss_kib']['net_change'], 0)
        self.assertEqual(result['verdict'], 'diagnostic_only')
    def test_growth_is_reported_not_called_leak(self):
        result = summarize([row(x) for x in [10, 20, 30]], 0)
        self.assertEqual(result['metrics']['rss_kib']['median_change_per_batch'], 10)
        self.assertIsNone(result['metrics']['uss_kib'])
        self.assertEqual(result['verdict'], 'diagnostic_only')
    def test_reject_invalid_workloads(self):
        for rows in [[row(1)]*2, [row(1), row(2, count=50), row(3)],
                     [row(1), row(2, errors=1), row(3)]]:
            with self.assertRaises(ValueError):
                summarize(rows, 0)


if __name__ == '__main__':
    unittest.main()
