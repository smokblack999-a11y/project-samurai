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
