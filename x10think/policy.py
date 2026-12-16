from __future__ import annotations

from typing import Any


def build_plan(telemetry: dict[str, Any]) -> dict[str, Any]:
    """Deterministic, measurement-backed plan. Never executes remediation."""
    findings = telemetry.get("findings", [])
    if not isinstance(findings, list):
        findings = []

    normalized = []
    recommendations = []
    severity_rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}

    for item in findings:
        if not isinstance(item, dict):
            continue
        finding_id = str(item.get("id", "unknown"))[:96]
        severity = str(item.get("severity", "info")).lower()
        if severity not in severity_rank:
            severity = "info"
        message = str(item.get("message", "No description supplied."))[:500]
        normalized.append({
            "id": finding_id,
            "severity": severity,
            "message": message,
        })

        if finding_id == "disk-low":
            recommendations.append({
                "finding_id": finding_id,
                "priority": "high",
                "action": "Review disk usage and identify removable, non-critical files.",
                "execution": "manual_only",
                "destructive": False,
            })
        elif finding_id == "disk-warning":
            recommendations.append({
                "finding_id": finding_id,
                "priority": "medium",
                "action": "Review disk usage before capacity becomes critical.",
                "execution": "manual_only",
                "destructive": False,
            })
        elif finding_id == "load-high":
            recommendations.append({
                "finding_id": finding_id,
                "priority": "medium",
                "action": "Inspect process and workload metrics; do not terminate processes automatically.",
                "execution": "manual_only",
                "destructive": False,
            })
        else:
            recommendations.append({
                "finding_id": finding_id,
                "priority": severity,
                "action": "Collect more evidence before taking action.",
                "execution": "manual_only",
                "destructive": False,
            })

    score = telemetry.get("score")
    if isinstance(score, (int, float)):
        score = max(0, min(100, int(score)))
    else:
        score = None

    highest = max((severity_rank[x["severity"]] for x in normalized), default=0)
    if highest >= 4 or (score is not None and score < 50):
        overall = "critical"
    elif highest >= 3 or (score is not None and score < 70):
        overall = "high"
    elif highest >= 2 or (score is not None and score < 85):
        overall = "medium"
    else:
        overall = "low"

    return {
        "engine": "X10THINK deterministic policy",
        "mode": "observe_and_plan",
        "score": score,
        "severity": overall,
        "findings": normalized,
        "recommendations": recommendations,
        "execution": "disabled",
        "requires_human_approval": True,
        "measurements_invented": False,
    }
