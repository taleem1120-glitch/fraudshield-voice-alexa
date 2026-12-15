import unittest
from evaluation.relay_soak_gate import assess


def rows():
    return [dict(requested_sessions=100, concurrent_sessions=100, completed=100,
                 errors=0, server_after=dict(uss_kib=22000, fds=11)) for _ in range(110)]


class SoakGateTests(unittest.TestCase):
    def test_plateau(self):
        self.assertTrue(assess(rows(), 100, 3600, 3600)['passed'])

    def test_peak_growth_even_if_recovered(self):
        data = rows(); data[12]['server_after']['uss_kib'] += 9000
        self.assertIn('post_warmup_peak_growth', assess(data,100,3600,3600)['failures'])

    def test_tail_variation(self):
        data = rows(); data[-2]['server_after']['uss_kib'] += 1025
        self.assertIn('tail_memory_span', assess(data,100,3600,3600)['failures'])

    def test_descriptor_variation(self):
        data = rows(); data[-1]['server_after']['fds'] = 12
        self.assertIn('post_warmup_fd_variation', assess(data,100,3600,3600)['failures'])

    def test_failed_session(self):
        data = rows(); data[0]['errors'] = 1
        with self.assertRaises(ValueError): assess(data,100,3600,3600)

    def test_short_duration(self):
        with self.assertRaises(ValueError): assess(rows(),100,3599,3600)

    def test_short_log(self):
        with self.assertRaises(ValueError): assess(rows()[:-1],100,3600,3600)

    def test_missing_measurement(self):
        data = rows(); data[-1]['server_after']['uss_kib'] = None
        with self.assertRaises(ValueError): assess(data,100,3600,3600)

    def test_profiled_data(self):
        data = rows(); data[0]['python_profile'] = {}
        with self.assertRaises(ValueError): assess(data,100,3600,3600)

    def test_boolean_not_integer(self):
        data = rows(); data[-1]['errors'] = False
        with self.assertRaises(ValueError): assess(data,100,3600,3600)
