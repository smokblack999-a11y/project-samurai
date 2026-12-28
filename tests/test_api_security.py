import unittest
from unittest.mock import patch

from src.api import app
from src.config import Config


class ApiSecurityTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()
        self.patches = [
            patch.object(Config, "API_KEY", "test-api-secret"),
            patch.object(Config, "PANEL_PASSWORD", "test-panel-password"),
            patch.object(Config, "SESSION_SECRET_KEY", "test-session-secret"),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        app.config["SECRET_KEY"] = "test-session-secret"

    def _login(self):
        response = self.client.get("/panel/login")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as sess:
            csrf = sess["panel_csrf_token"]
        response = self.client.post(
            "/panel/login",
            data={"csrf_token": csrf, "password": "test-panel-password"},
        )
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertTrue(sess.get("panel_authenticated"))
            return sess["panel_csrf_token"]

    def test_data_api_rejects_missing_and_wrong_key(self):
        for method, path in [
            ("get", "/data"),
            ("post", "/data"),
            ("get", "/data/1"),
            ("put", "/data/1"),
            ("delete", "/data/1"),
        ]:
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path)
                self.assertEqual(response.status_code, 401)
        response = self.client.get("/data", headers={"X-API-Key": "wrong"})
        self.assertEqual(response.status_code, 401)

    def test_data_route_accepts_configured_api_key(self):
        with patch("src.api.ensure_storage_file"), patch(
            "src.api.load_storage", return_value={"items": []}
        ):
            response = self.client.get(
                "/data", headers={"X-API-Key": "test-api-secret"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"items": []})

    def test_info_endpoint_requires_api_key(self):
        denied = self.client.get("/info")
        self.assertEqual(denied.status_code, 401)
        with patch("src.api.load_storage", return_value={"items": []}):
            allowed = self.client.get(
                "/info", headers={"X-API-Key": "test-api-secret"}
            )
        self.assertEqual(allowed.status_code, 200)

    def test_data_api_fails_closed_without_configured_key(self):
        with patch.object(Config, "API_KEY", ""):
            response = self.client.get("/data")
        self.assertEqual(response.status_code, 503)

    def test_panel_redirects_anonymous_browser_to_login(self):
        response = self.client.get("/panel", headers={"Accept": "text/html"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/panel/login", response.headers["Location"])

    def test_panel_login_rejects_missing_csrf(self):
        response = self.client.post(
            "/panel/login", data={"password": "test-panel-password"}
        )
        self.assertEqual(response.status_code, 400)

    def test_panel_login_rejects_wrong_password(self):
        self.client.get("/panel/login")
        with self.client.session_transaction() as sess:
            csrf = sess["panel_csrf_token"]
        response = self.client.post(
            "/panel/login", data={"csrf_token": csrf, "password": "wrong"}
        )
        self.assertEqual(response.status_code, 401)

    def test_panel_login_and_csrf_protected_mutation(self):
        csrf = self._login()
        with patch("src.api.add_item") as add_item:
            denied = self.client.post(
                "/panel/add", data={"name": "x", "type": "y"}
            )
            self.assertEqual(denied.status_code, 400)
            accepted = self.client.post(
                "/panel/add",
                data={"csrf_token": csrf, "name": "x", "type": "y"},
            )
        self.assertEqual(accepted.status_code, 302)
        add_item.assert_called_once()

    def test_panel_logout_clears_session(self):
        csrf = self._login()
        response = self.client.post("/panel/logout", data={"csrf_token": csrf})
        self.assertEqual(response.status_code, 302)
        response = self.client.get("/panel", headers={"Accept": "text/html"})
        self.assertEqual(response.status_code, 302)

    def test_panel_fails_closed_without_password_or_session_secret(self):
        with patch.object(Config, "PANEL_PASSWORD", ""):
            response = self.client.get("/panel/login")
        self.assertEqual(response.status_code, 503)
        with patch.object(Config, "SESSION_SECRET_KEY", ""):
            response = self.client.get("/panel/login")
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
