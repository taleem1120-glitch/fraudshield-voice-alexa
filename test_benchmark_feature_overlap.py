"""Detect superficial variations the local transcript tokenizer ignores."""
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.benchmark_data import read_cases, verify_disjoint
from voice_intent import TRAINING


class FeatureOverlapTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def write(self, name, rows):
        path = self.root / name
        path.write_text(json.dumps(rows), encoding='utf8')
        return path

    def test_reject_arabic_diacritics_and_alef_variants_within_file(self):
        path = self.write('a.json', [['ar', True, 'أرسل رمز التحقق'], ['ar', False, 'اِرْسِلْ رَمْزَ التَّحَقُّقِ!']])
        with self.assertRaisesRegex(ValueError, '[Rr]epeated|overlap'):
            read_cases(path)

    def test_reject_token_equivalent_across_files(self):
        a = self.write('a.json', [['en', True, 'send password']])
        b = self.write('b.json', [['en', False, 'Send, password!']])
        with self.assertRaisesRegex(ValueError, 'overlap'):
            verify_disjoint([a, b], {})

    def test_read_cases_checks_declared_training_before_scoring(self):
        path = self.write('a.json', [['ar', True, 'طَلَبَ مِنِّي رَمْزَ التَّحَقُّقِ الْمُرْسَلَ مِنَ الْبَنْكِ.']])
        with self.assertRaisesRegex(ValueError, 'training'):
            read_cases(path, training=TRAINING)

    def test_training_punctuation_variant_rejected(self):
        path = self.write('a.json', [['en', True, 'Training, text!']])
        with self.assertRaisesRegex(ValueError, 'training'):
            verify_disjoint([path], {'general': ['training text']})

    def test_numeric_only_probes_are_not_treated_as_same_empty_token_list(self):
        path = self.write('a.json', [['en', True, '123'], ['en', False, '456']])
        self.assertEqual(len(read_cases(path, training={'x': ['789']})), 2)

    def test_nonidentical_word_sequences_remain_distinct(self):
        path = self.write('a.json', [['ar', True, 'طلب رمز التحقق'], ['ar', False, 'لم يطلب رمز التحقق']])
        self.assertEqual(len(read_cases(path, training={'x': ['رمز التحقق']})), 2)

    def test_benchmark_command_rejects_overlap_before_inference(self):
        import contextlib
        import io
        import runpy
        import sys
        import types
        from unittest.mock import Mock, patch

        path = self.write('overlap.json', [['en', True, 'Someone asked for the verification code from my bank!']])
        script = Path(__file__).resolve().parent / 'evaluation' / 'voice_benchmark.py'
        agentic = types.ModuleType('agentic')
        agentic.triage = Mock(side_effect=AssertionError('must not run triage'))
        relay = types.ModuleType('twilio_relay')
        relay.RelaySession = Mock(side_effect=AssertionError('must not start session'))
        with patch.dict(sys.modules, {'agentic': agentic, 'twilio_relay': relay}), \
                patch.object(sys, 'argv', [str(script), str(path)]), \
                patch.object(sys, 'path', list(sys.path)), contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as result:
                runpy.run_path(str(script), run_name='__main__')
        self.assertEqual(result.exception.code, 2)
        self.assertIn('training', err.getvalue())
        agentic.triage.assert_not_called()
        relay.RelaySession.assert_not_called()
