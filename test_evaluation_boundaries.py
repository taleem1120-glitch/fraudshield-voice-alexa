"""Complete remaining reachable paths in the local evaluation utilities."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation import benchmark_data, relay_log, relay_memory, relay_soak_gate
from test_relay_soak_gate import rows
import test_voice_generalization_gate as gate


class EvaluationBoundaryTests(unittest.TestCase):
    def test_actual_benchmark_data_cli(self):
        result = subprocess.run([sys.executable, str(Path(benchmark_data.__file__))],
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['cases'], 68)

    def test_benchmark_data_cli_failure_and_byte_limit(self):
        with patch.object(benchmark_data, 'FILES', ('nonexistent_fixture.json',)), \
                patch.object(sys, 'path', list(sys.path)), self.assertRaisesRegex(SystemExit, 'Benchmark input gate failed'):
            benchmark_data.main()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'large.json'
            path.write_bytes(b'x'*11)
            with patch.object(benchmark_data, 'MAX_BYTES', 10), self.assertRaisesRegex(ValueError, 'byte limit'):
                benchmark_data.read_cases(path)

    def test_finite_nonmeasurement_float_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'log.jsonl'
            path.write_text('{"elapsed": 0.25}\n')
            self.assertEqual(relay_log.read_rows(path), [{'elapsed': .25}])

    def test_partial_proc_fields_do_not_invent_private_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'42'; path.mkdir()
            (path/'smaps_rollup').write_text('Pss: 120 kB\nPrivate_Clean: 12 kB\n')
            self.assertEqual(relay_memory.private_memory(42, folder), {'pss_kib':120, 'uss_kib':None})

    def test_soak_invalid_policy_and_missing_server_measurements(self):
        for policy in ({'warmup': True}, {'tail_batches': 1}, {'max_growth_kib': -1}, {'max_tail_span_kib': -1}):
            with self.subTest(policy=policy), self.assertRaisesRegex(ValueError, 'invalid acceptance policy'):
                relay_soak_gate.assess(rows(), 100, 3600, 3600, **policy)
        data = rows(); data[0]['server_after'] = None
        with self.assertRaisesRegex(ValueError, 'missing server measurements'):
            relay_soak_gate.assess(data, 100, 3600, 3600)

    def test_explicit_error_limit_rejection(self):
        helper = gate.GeneralizationGateTests()
        code, reports, _, calls = helper.benchmark([['en', False, 'risk synthetic label']], ['--max-false-positives', '0'])
        self.assertIn('false positives', str(code))
        self.assertEqual(reports[-1]['candidate']['fp'], 1)
        self.assertEqual(calls, 1)
