from __future__ import annotations

import os
from typing import Any

from policy import build_plan

SYSTEM = """You are X10THINK Sentinel. Analyze infrastructure telemetry only.
Return concise observations. Never invent measurements, override measured facts,
or propose destructive commands. Recommendations must be reversible and safe."""


def analyze(payload: dict[str, Any]) -> dict[str, Any]:
    telemetry = payload.get("telemetry", payload)
    if not isinstance(telemetry, dict):
        telemetry = {}
    plan = build_plan(telemetry)

    result: dict[str, Any] = {
        "enabled": False,
        "rule_based": True,
        "reason": "OPENAI_API_KEY is not configured.",
        "plan": plan,
    }

    if not os.getenv("OPENAI_API_KEY"):
        return result

    try:
        from openai import OpenAI

        response = OpenAI().responses.create(
            model=os.getenv("X10_OPENAI_MODEL", "gpt-5-mini"),
            instructions=SYSTEM,
            input=str({"telemetry": telemetry, "deterministic_plan": plan}),
        )
        result.update({
            "enabled": True,
            "reason": None,
            "analysis": response.output_text,
        })
    except Exception as exc:
        result["error"] = type(exc).__name__

    return result
