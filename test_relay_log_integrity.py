"""Adversarial input and actual CLI checks for local measurement evidence."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation import relay_memory as memory, relay_soak_gate as soak
from test_relay_memory import row
from test_relay_soak_gate import rows

ROOT = Path(__file__).resolve().parent


class MeasurementIntegrityTests(unittest.TestCase):
    def test_invalid_pid_rejected_before_path_access(self):
        for pid in (True, 0, -1, 2**31, '../42', None):
            with self.subTest(pid=pid), self.assertRaises(ValueError):
                memory.private_memory(pid)

    def test_invalid_or_duplicate_proc_values_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / '42'; path.mkdir()
            for raw in ('Pss: -1 kB\n', 'Pss: 1 kB\nPss: 2 kB\n', 'Pss: 1 MB\n', 'Pss: +1 kB\n'):
                (path / 'smaps_rollup').write_text(raw)
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    memory.private_memory(42, folder)

    def test_invalid_workload_types_and_counts(self):
        for changes in ({'errors': False}, {'requested_sessions': 0, 'completed': 0},
                        {'requested_sessions': 1.5, 'completed': 1.5}, {'completed': True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                memory.summarize([row(10) | changes]*3, 0)
        for data, warmup in (([row(10)]*4, True), ([None]*3, 0), ({}, 0)):
            with self.assertRaises(ValueError):
                memory.summarize(data, warmup)

    def test_invalid_measurements_never_become_retention_statistics(self):
        for value in (-1, True, 1.5, '10', float('inf')):
            data = [row(10), row(10), row(10)]
            data[1]['server_after']['uss_kib'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                memory.summarize(data, 0)
        data = [row(10)]*3
        data[0] = data[0] | {'server_after': None}
        with self.assertRaises(ValueError):
            memory.summarize(data, 0)

    def test_missing_measurement_is_not_zero(self):
        data = [row(10, 1), row(11, None), row(12, 3)]
        self.assertIsNone(memory.summarize(data, 0)['metrics']['uss_kib'])

    def test_soak_rejects_bad_envelope_and_elapsed_without_crashing(self):
        for data in (None, {}, 'invalid'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                soak.assess(data, 100, 3600, 3600)
        for elapsed in (True, float('nan'), float('inf'), -1, '3600', 10**1000):
            with self.subTest(elapsed_type=type(elapsed)), self.assertRaises(ValueError):
                soak.assess(rows(), 100, elapsed, 3600)

    def test_actual_clis_refuse_ambiguous_json_and_accept_valid_logs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'batches.jsonl'
            data = rows()
            for batch in data:
                batch['server_after']['rss_kib'] = 24000
            raw = '\n'.join(json.dumps(batch) for batch in data) + '\n'
            commands = [[sys.executable, str(ROOT/'evaluation'/'relay_memory.py'), str(path)],
                        [sys.executable, str(ROOT/'evaluation'/'relay_soak_gate.py'), str(path),
                         '--sessions', '100', '--elapsed-seconds', '3600', '--minimum-seconds', '3600']]
            path.write_text(raw)
            for command in commands:
                result = subprocess.run(command, capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIsInstance(json.loads(result.stdout), dict)
            for invalid in (raw.replace('"errors": 0', '"errors": 1, "errors": 0', 1),
                            raw.replace('"uss_kib": 22000', '"uss_kib": NaN', 1),
                            raw.replace('"uss_kib": 22000', '"uss_kib": 1e999', 1)):
                path.write_text(invalid)
                for command in commands:
                    result = subprocess.run(command, capture_output=True, text=True, timeout=5)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, '')

    def test_bounded_jsonl_reader(self):
        from evaluation import relay_log
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.jsonl'
            path.write_bytes(b'{"a":1}\n\n{"a":2}\n')
            self.assertEqual(relay_log.read_rows(path), [{'a':1}, {'a':2}])
            for limits in ({'MAX_LOG_BYTES': 8}, {'MAX_LINE_BYTES': 7}, {'MAX_ROWS': 1}):
                with patch.multiple(relay_log, **limits), self.assertRaisesRegex(ValueError, 'limit exceeded'):
                    relay_log.read_rows(path)
            for raw in (b'[]\n', b'{"a":"\xff"}\n', b'{"a":Infinity}\n', b'{"a":1e999}\n', b'{"a":1,"a":2}\n'):
                path.write_bytes(raw)
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    relay_log.read_rows(path)

    def test_proc_read_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / '42'; path.mkdir()
            (path/'smaps_rollup').write_text('x'*1025)
            with patch.object(memory, 'MAX_SMAPS_CHARS', 1024), self.assertRaisesRegex(ValueError, 'limit exceeded'):
                memory.private_memory(42, folder)

    def test_soak_elapsed_source_is_not_independently_verified(self):
        result = soak.assess(rows(), 100, 3600, 3600)
        self.assertTrue(result['passed'])
        self.assertEqual(result['elapsed_time_source'], 'caller_supplied')
        self.assertFalse(result['independent_measurements_verified'])

    def test_incomplete_warmup_is_also_rejected(self):
        data = [row(10)]*4
        data[0] = data[0] | {'errors': 1}
        with self.assertRaises(ValueError):
            memory.summarize(data, 1)
