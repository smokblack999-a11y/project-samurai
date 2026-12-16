from fastapi.testclient import TestClient
import bridge

client = TestClient(bridge.app)


def test_event_contract_accepts_valid_event():
    event = bridge.EventIn(
        type="task.created",
        payload={"task_id": "t1"},
        module="user_intent",
    )
    assert event.type == "task.created"
    assert event.payload == {"task_id": "t1"}


def test_event_contract_rejects_empty_type():
    response = client.post("/v1/events", json={"type": "", "payload": {}})
    assert response.status_code == 422


def test_publish_requires_configured_or_supplied_key(monkeypatch):
    monkeypatch.setattr(bridge, "HAMYLION_API_KEY", "")
    response = client.post(
        "/v1/events",
        json={"type": "task.created", "payload": {}, "idempotency_key": "t1"},
    )
    assert response.status_code == 500
    assert response.json()["detail"] == "HAMYLION_API_KEY is not configured"


def test_health_reports_bridge_service():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "samurai-core-bridge"


def test_publish_forwards_event_and_metadata_to_hamylion(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {"event_id": "evt_test", "status": "queued"}

    class FakeAsyncClient:
        def __init__(self, timeout):
            assert timeout == 10.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json, headers):
            calls.append((url, json, headers))
            return FakeResponse()

    monkeypatch.setattr(bridge, "HAMYLION_API_KEY", "test-secret")
    monkeypatch.setattr(bridge, "HAMYLION_URL", "http://hamylion:8000")
    monkeypatch.setattr(bridge.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/v1/events",
        json={
            "type": "task.created",
            "payload": {"task_id": "t1"},
            "idempotency_key": "stable-key",
            "module": "user_intent",
            "source": "android",
            "schema_version": "1.0",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"event_id": "evt_test", "status": "queued"}
    assert calls == [(
        "http://hamylion:8000/v1/events",
        {
            "type": "task.created",
            "payload": {
                "task_id": "t1",
                "_samurai": {
                    "module": "user_intent",
                    "source": "android",
                    "schema_version": "1.0",
                },
            },
            "idempotency_key": "stable-key",
        },
        {"X-API-Key": "test-secret"},
    )]
