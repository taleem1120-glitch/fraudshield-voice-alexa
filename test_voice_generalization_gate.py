"""Independent subgroup evidence gates; authored fixtures are not field validation."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch


class GeneralizationGateTests(unittest.TestCase):
    def benchmark(self, examples, extra):
        script = Path(__file__).resolve().parent / 'evaluation' / 'voice_benchmark.py'
        agentic = types.ModuleType('agentic')
        agentic.triage = Mock(return_value={'agent_route': 'general_message', 'risk_level': 'Low'})
        relay = types.ModuleType('twilio_relay')

        class SyntheticSession:
            pending = None
            def handle(self, event):
                if event['type'] == 'setup':
                    return 'intro'
                return 'This request has warning signs' if event['voicePrompt'].startswith('risk ') else 'safe fixture'

        relay.RelaySession = Mock(side_effect=SyntheticSession)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cases.json'
            path.write_text(json.dumps(examples), encoding='utf8')
            with patch.dict(sys.modules, {'agentic': agentic, 'twilio_relay': relay}), \
                    patch.object(sys, 'argv', [str(script), str(path), *extra]), \
                    patch.object(sys, 'path', list(sys.path)), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                try:
                    runpy.run_path(str(script), run_name='__main__')
                except SystemExit as exc:
                    code = exc.code
                else:
                    code = 0
                reports = [json.loads(line) for line in out.getvalue().splitlines()]
                return code, reports, err.getvalue(), agentic.triage.call_count

    @staticmethod
    def examples(language, count):
        # Distinct alphabetic words are required by the normalized-token overlap gate.
        def token(i):
            return chr(97+i//26) + chr(97+i%26)
        return [[language, label, f'{"risk" if label else "ordinary"} {language} {token(i)}']
                for label in (True, False) for i in range(count)]

    def test_pooled_success_cannot_hide_insufficient_subgroup(self):
        code, reports, _, calls = self.benchmark(self.examples('en', 100) + self.examples('iraqi', 1), ['--generalization-gate'])
        pooled = reports[-1]['candidate']['wilson_95']
        self.assertGreaterEqual(pooled['recall'][0], .95)
        self.assertLessEqual(pooled['fpr'][1], .05)
        self.assertIn('iraqi', str(code))
        self.assertEqual(calls, 202)

    def test_both_groups_with_sufficient_perfect_cases_pass(self):
        code, reports, _, _ = self.benchmark(self.examples('en', 100) + self.examples('iraqi', 100), ['--generalization-gate'])
        self.assertEqual(code, 0)
        self.assertEqual(reports[-1]['candidate']['tp'], 200)

    def test_negative_error_limits_rejected_before_scoring(self):
        for flag in ('--max-false-positives', '--max-false-negatives'):
            code, reports, stderr, calls = self.benchmark(self.examples('en', 1), [flag, '-1'])
            self.assertEqual(code, 2)
            self.assertEqual(reports, [])
            self.assertEqual(calls, 0)
            self.assertIn('nonnegative', stderr)

    def test_missing_class_fails_subgroup_generalization_gate(self):
        examples = self.examples('en', 100) + [['iraqi', True, 'risk iraqi single']]
        code, reports, _, _ = self.benchmark(examples, ['--generalization-gate'])
        self.assertIn('iraqi', str(code))
        self.assertIn('false-positive', str(code))
        self.assertIsNone(next(x for x in reports if x['subset']=='iraqi')['candidate']['fpr'])
