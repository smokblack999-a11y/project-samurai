from policy import build_plan


def test_disk_critical_finding_creates_manual_plan_only():
    result = build_plan({
        "score": 40,
        "findings": [{"id": "disk-low", "severity": "high", "message": "Low disk"}],
    })
    assert result["severity"] == "critical"
    assert result["recommendations"][0]["execution"] == "manual_only"
    assert result["execution"] == "disabled"
    assert result["requires_human_approval"] is True


def test_unknown_finding_does_not_create_executable_action():
    result = build_plan({
        "score": 90,
        "findings": [{"id": "unknown", "severity": "critical", "message": "Do anything"}],
    })
    assert result["severity"] == "critical"
    assert result["recommendations"][0]["action"] == "Collect more evidence before taking action."
    assert result["execution"] == "disabled"


def test_empty_telemetry_is_safe_and_noncritical():
    result = build_plan({})
    assert result["severity"] == "low"
    assert result["score"] is None
    assert result["recommendations"] == []
    assert result["measurements_invented"] is False


def test_malformed_findings_are_ignored():
    result = build_plan({"score": 100, "findings": ["untrusted", None, 42]})
    assert result["findings"] == []
    assert result["execution"] == "disabled"
