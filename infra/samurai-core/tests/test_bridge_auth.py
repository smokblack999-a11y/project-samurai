import unittest

from bridge import is_valid_bridge_key


class BridgeAuthenticationTests(unittest.TestCase):
    def test_accepts_matching_configured_key(self):
        self.assertTrue(is_valid_bridge_key("client-secret", "client-secret"))

    def test_rejects_missing_caller_key(self):
        self.assertFalse(is_valid_bridge_key(None, "client-secret"))
        self.assertFalse(is_valid_bridge_key("", "client-secret"))

    def test_rejects_missing_expected_key(self):
        self.assertFalse(is_valid_bridge_key("client-secret", ""))

    def test_rejects_mismatched_key(self):
        self.assertFalse(is_valid_bridge_key("attacker-key", "client-secret"))


if __name__ == "__main__":
    unittest.main()
