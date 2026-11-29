import json
import unittest

from rootstrike.tools.httpx import Httpx
from rootstrike.tools.nuclei import Nuclei


class DiscoveryAdapterTests(unittest.TestCase):
    def test_httpx_builds_scoped_json_probe_with_low_rate(self):
        argv = Httpx().build({"target": "example.com", "ports": "80,443"}, "/tools/httpx")
        self.assertEqual(argv[:5], ["/tools/httpx", "-u", "example.com", "-p", "80,443"])
        self.assertIn("-json", argv)
        self.assertIn("-rl", argv)
        self.assertIn("5", argv)
        with self.assertRaisesRegex(ValueError, "single valid"):
            Httpx().build({"target": "https://example.com/path", "ports": "443"}, "/tools/httpx")
        with self.assertRaisesRegex(ValueError, "ports"):
            Httpx().build({"target": "example.com", "ports": "443;whoami"}, "/tools/httpx")

    def test_httpx_parser_normalizes_json_lines(self):
        parsed = Httpx().parse(json.dumps({"url": "https://example.com/path?token=secret#fragment", "status_code": 200, "title": "Home", "tech": ["nginx"]}) + "\n")
        self.assertEqual(parsed["url_count"], 1)
        self.assertEqual(parsed["urls"][0]["url"], "https://example.com/path")
        self.assertEqual(parsed["urls"][0]["technologies"], ["nginx"])

    def test_nuclei_is_host_pinned_rate_limited_and_excludes_intrusive_tags(self):
        argv = Nuclei().build({"target": "https://example.com:443/", "approved_scope": "example.com"}, "/tools/nuclei")
        self.assertEqual(argv[:3], ["/tools/nuclei", "-u", "https://example.com:443/"])
        self.assertIn("-jsonl", argv)
        self.assertIn("-rate-limit", argv)
        self.assertIn("-omit-raw", argv)
        self.assertIn("dos,intrusive,fuzz", argv)
        with self.assertRaisesRegex(ValueError, "approved assessment host"):
            Nuclei().build({"target": "https://attacker.example/", "approved_scope": "example.com"}, "/tools/nuclei")
        with self.assertRaisesRegex(ValueError, "credentials"):
            Nuclei().build({"target": "https://user:pass@example.com/", "approved_scope": "example.com"}, "/tools/nuclei")
        with self.assertRaisesRegex(ValueError, "query parameters"):
            Nuclei().build({"target": "https://example.com/?token=secret", "approved_scope": "example.com"}, "/tools/nuclei")

    def test_nuclei_parser_marks_template_matches_as_candidates(self):
        line = json.dumps({"template-id": "example-exposure", "matched-at": "https://example.com/", "info": {"name": "Exposure", "severity": "medium"}})
        parsed = Nuclei().parse(line)
        self.assertEqual(parsed["finding_count"], 1)
        self.assertEqual(parsed["findings"][0]["severity"], "medium")
        self.assertIn("manual verification", parsed["classification"])

    def test_nuclei_parser_redacts_query_and_fragment(self):
        line = json.dumps({"template-id": "sample", "matched-at": "https://example.com/path?token=secret#fragment", "info": {"name": "Sample", "severity": "info"}})
        parsed = Nuclei().parse(line)
        self.assertEqual(parsed["findings"][0]["matched_at"], "https://example.com/path")


if __name__ == "__main__":
    unittest.main()
