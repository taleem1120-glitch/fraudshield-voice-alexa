"""Benchmark response handling; relay calls are mocked, not live Twilio."""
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


class BenchmarkResponseTests(unittest.TestCase):
    def run_benchmark(self, answer, *, pending=None, speech='stop', expected=False):
        script = Path(__file__).resolve().parent / 'evaluation' / 'voice_benchmark.py'
        agentic = types.ModuleType('agentic')
        agentic.triage = Mock(return_value={'agent_route': 'general_message', 'risk_level': 'Low'})
        relay = types.ModuleType('twilio_relay')
        session = Mock()
        session.pending = pending
        session.handle.side_effect = [None, answer]
        relay.RelaySession = Mock(return_value=session)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cases.json'
            path.write_text(json.dumps([['en', expected, speech]]), encoding='utf8')
            with patch.dict(sys.modules, {'agentic': agentic, 'twilio_relay': relay}), \
                    patch.object(sys, 'argv', [str(script), str(path)]), \
                    patch.object(sys, 'path', list(sys.path)), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                runpy.run_path(str(script), run_name='__main__')
            return json.loads(out.getvalue().splitlines()[-1])['candidate']

    def test_end_event_is_a_nonalert_without_crashing(self):
        result = self.run_benchmark({'type': 'end', 'handoffData': '{}'})
        self.assertEqual(result['tn'], 1)
        self.assertEqual(result['fp'], 0)

    def test_regular_warning_and_pending_followup_are_alerts(self):
        result = self.run_benchmark('This request has warning signs. Verify it.', speech='suspicious prompt', expected=True)
        self.assertEqual(result['tp'], 1)
        result = self.run_benchmark('Do not share the code', pending={'agent_route': 'credential_request'}, speech='suspicious prompt', expected=True)
        self.assertEqual(result['tp'], 1)

    def test_unexpected_response_fails_instead_of_counting_as_benign(self):
        for answer in (None, {'type': 'unknown'}, 42, {'type': 'end', 'handoffData': 'unexpected'}):
            with self.subTest(answer=answer), self.assertRaises(SystemExit) as result:
                self.run_benchmark(answer)
            self.assertEqual(result.exception.code, 2)
