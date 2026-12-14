import unittest
from unittest.mock import patch

from src.api import app
from src.config import Config


class ApiSecurityTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()
        self.key_patch = patch.object(Config, "API_KEY", "test-only-secret")
        self.key_patch.start()
        self.addCleanup(self.key_patch.stop)

    def test_data_and_panel_routes_reject_missing_key(self):
        requests = [
            ("get", "/data"),
            ("post", "/data"),
            ("get", "/data/1"),
            ("put", "/data/1"),
            ("delete", "/data/1"),
            ("get", "/panel"),
            ("post", "/panel/add"),
            ("post", "/panel/edit/1"),
            ("post", "/panel/delete/1"),
        ]
        for method, path in requests:
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path)
                self.assertEqual(response.status_code, 401)

    def test_data_routes_reject_wrong_key(self):
        response = self.client.get("/data", headers={"X-API-Key": "wrong"})
        self.assertEqual(response.status_code, 401)

    def test_data_route_accepts_configured_key(self):
        with patch("src.api.ensure_storage_file"), patch(
            "src.api.load_storage", return_value={"items": []}
        ):
            response = self.client.get(
                "/data", headers={"X-API-Key": "test-only-secret"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"items": []})

    def test_protected_routes_fail_closed_without_configured_key(self):
        with patch.object(Config, "API_KEY", ""):
            response = self.client.get("/data")
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
