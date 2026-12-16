from fastapi.testclient import TestClient
from api import app

client = TestClient(app)


def test_status_endpoint():
    response = client.get('/status')
    assert response.status_code == 200
    body = response.json()
    assert body['agent'] == 'online'
    assert 0 <= body['health'] <= 100


def test_dashboard_endpoint():
    response = client.get('/')
    assert response.status_code == 200
    assert 'X10THINK' in response.text


def test_health_endpoint_returns_measured_snapshot():
    response = client.get('/health')
    assert response.status_code == 200
    body = response.json()
    assert 0 <= body['score'] <= 100
    assert isinstance(body['snapshot'], dict)
    assert isinstance(body['findings'], list)


def test_analyze_returns_deterministic_plan_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    response = client.post("/analyze", json={
        "payload": {
            "telemetry": {
                "score": 55,
                "findings": [{
                    "id": "disk-low",
                    "severity": "high",
                    "message": "Less than 10% disk space remains.",
                }],
            },
            "event": {"type": "host.warning"},
        }
    })
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is False
    assert body["rule_based"] is True
    assert body["plan"]["severity"] == "high"
    assert body["plan"]["execution"] == "disabled"
    assert body["plan"]["recommendations"][0]["execution"] == "manual_only"


def test_unknown_findings_never_enable_execution(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    response = client.post("/analyze", json={
        "payload": {"telemetry": {"findings": [{
            "id": "unknown-condition",
            "severity": "critical",
            "message": "untrusted event text",
        }]}}
    })
    assert response.status_code == 200
    plan = response.json()["plan"]
    assert plan["severity"] == "critical"
    assert plan["execution"] == "disabled"
    assert plan["requires_human_approval"] is True
