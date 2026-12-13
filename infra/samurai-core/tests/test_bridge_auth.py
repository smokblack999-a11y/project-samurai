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


class FakeResponse:
    status_code = 200
    text = ""

    def json(self):
        return {"accepted": True, "event_id": "evt-test"}


class FakeAsyncClient:
    last_call = None

    def __init__(self, timeout):
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, *, json, headers):
        FakeAsyncClient.last_call = {"url": url, "json": json, "headers": headers}
        return FakeResponse()


class BridgeEventContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_forwards_engine_event_with_server_side_hamylion_key(self):
        import bridge
        from unittest.mock import patch

        event = bridge.EventIn(
            type="perception.observation",
            payload={"task_id": "task-1", "observation": {"state_fingerprint": "abc"}},
            idempotency_key="stable-event-key",
            module="screen_vision",
            source="samurai-autonomous-engine",
        )
        with (
            patch.object(bridge, "SAMURAI_BRIDGE_API_KEY", "caller-key"),
            patch.object(bridge, "HAMYLION_API_KEY", "hamylion-server-key"),
            patch.object(bridge, "HAMYLION_URL", "https://hamylion.example"),
            patch.object(bridge.httpx, "AsyncClient", FakeAsyncClient),
        ):
            result = await bridge.publish(event, x_api_key="caller-key")

        self.assertEqual(result, {"accepted": True, "event_id": "evt-test"})
        self.assertEqual(FakeAsyncClient.last_call["url"], "https://hamylion.example/v1/events")
        self.assertEqual(FakeAsyncClient.last_call["headers"], {"X-API-Key": "hamylion-server-key"})
        self.assertEqual(FakeAsyncClient.last_call["json"]["type"], "perception.observation")
        self.assertEqual(FakeAsyncClient.last_call["json"]["idempotency_key"], "stable-event-key")
        self.assertEqual(
            FakeAsyncClient.last_call["json"]["payload"]["_samurai"],
            {"module": "screen_vision", "source": "samurai-autonomous-engine", "schema_version": "1.0"},
        )



if __name__ == "__main__":
    unittest.main()
