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


def test_health_reports_integrated_services():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "samurai-core-bridge"
    assert body["x10think_url"] == bridge.X10THINK_URL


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


def test_diagnostic_pipeline_runs_x10think_and_publishes_both_events(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200
        text = ""

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    class FakeAsyncClient:
        def __init__(self, timeout):
            assert timeout == 15.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url):
            calls.append(("GET", url))
            return FakeResponse({
                "score": 95,
                "snapshot": {"disk_free_pct": 42.0, "load_1m": 0.2},
                "findings": [],
            })

        async def post(self, url, json, headers=None):
            calls.append(("POST", url, json, headers))
            if url.endswith("/analyze"):
                return FakeResponse({"enabled": False, "reason": "OPENAI_API_KEY is not configured."})
            return FakeResponse({
                "event_id": "evt_source" if json["type"] == "task.created" else "evt_diagnostic",
                "status": "queued",
            })

    monkeypatch.setattr(bridge, "HAMYLION_API_KEY", "test-secret")
    monkeypatch.setattr(bridge, "HAMYLION_URL", "http://hamylion:8000")
    monkeypatch.setattr(bridge, "X10THINK_URL", "http://x10think:7010")
    monkeypatch.setattr(bridge.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/v1/events/diagnose",
        json={
            "type": "task.created",
            "payload": {"task_id": "t1"},
            "idempotency_key": "stable-key",
            "module": "user_intent",
            "source": "android",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_event"]["event_id"] == "evt_source"
    assert body["diagnostic_event"]["event_id"] == "evt_diagnostic"
    assert body["diagnostics"]["engine"] == "X10THINK Sentinel"
    assert body["diagnostics"]["telemetry"]["score"] == 95
    assert body["diagnostics"]["execution"] == "disabled"
    assert calls[0] == ("GET", "http://x10think:7010/health")
    assert calls[1][0:2] == ("POST", "http://x10think:7010/analyze")
    assert calls[2][1] == "http://hamylion:8000/v1/events"
    assert calls[3][1] == "http://hamylion:8000/v1/events"
    assert calls[3][2]["type"] == "x10think.diagnostic.completed"
    assert calls[3][2]["payload"]["source_event_id"] == "evt_source"
    assert calls[3][2]["idempotency_key"].startswith("x10diag-")


def test_diagnostic_pipeline_reports_unavailable_x10think(monkeypatch):
    class FakeAsyncClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url):
            raise bridge.httpx.ConnectError("offline")

    monkeypatch.setattr(bridge, "HAMYLION_API_KEY", "test-secret")
    monkeypatch.setattr(bridge.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/v1/events/diagnose",
        json={"type": "task.created", "payload": {}, "idempotency_key": "offline"},
    )
    assert response.status_code == 503
    assert "dependency unavailable" in response.json()["detail"]
