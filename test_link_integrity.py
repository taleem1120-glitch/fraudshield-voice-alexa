import unittest
from engine import inspect_links, triage


class LinkIntegrityTests(unittest.TestCase):
    def test_bad_ipv6_brackets_and_nfkc_delimiters_do_not_abort(self):
        for url in ('http://[broken', 'http://[bad]', 'https://example.com：443/path'):
            with self.subTest(url=url):
                result = triage(url)
                self.assertEqual(result['links_detected'], [url])
                self.assertIn('Malformed URL; destination cannot be determined reliably', result['signals'])

    def test_scheme_is_case_insensitive(self):
        for url in ('HTTP://bit.ly/a', 'HtTp://bit.ly/a'):
            with self.subTest(url=url):
                self.assertEqual(inspect_links(url)['score'], 30)
        self.assertEqual(inspect_links('HTTPS://tinyurl.com/a')['score'], 22)

    def test_invalid_ports_and_empty_host_are_reported(self):
        for url in ('https://example.com:abc', 'https://example.com:99999', 'https://@/'):
            with self.subTest(url=url):
                result = inspect_links(url)
                self.assertEqual(result['links'], [url])
                self.assertIn('Malformed URL; destination cannot be determined reliably', result['signals'])

    def test_bad_url_does_not_suppress_other_links_or_message_signals(self):
        result = triage('Urgent: send OTP to https://bit.ly/a or http://[broken')
        self.assertEqual(result['risk_level'], 'High')
        self.assertEqual(result['links_detected'], ['https://bit.ly/a', 'http://[broken'])
        self.assertIn('Shortened link hides destination', result['signals'])
        self.assertIn('Requests a security or verification code', result['signals'])
        self.assertIn('Malformed URL; destination cannot be determined reliably', result['signals'])

    def test_valid_ipv6_and_existing_bare_domains(self):
        self.assertEqual(inspect_links('http://[::1]:8080/a')['score'], 8)
        self.assertEqual(inspect_links('bit.ly/a')['score'], 22)
        self.assertEqual(inspect_links('https://example.com:443/a')['signals'], [])

    def test_normal_message_and_no_safety_claim(self):
        result = triage('Our meeting is tomorrow morning.')
        self.assertEqual(result['risk_level'], 'Low')
        self.assertIn('does not establish safety', result['signals'][0])


if __name__ == '__main__':
    unittest.main()
