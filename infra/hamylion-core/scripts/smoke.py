#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid

BASE = os.getenv("HAMYLION_URL", "http://127.0.0.1:8000").rstrip("/")
API_KEY = os.getenv("HAMYLION_API_KEY", "")


def request(path: str, method: str = "GET", payload: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"X-API-Key": API_KEY, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            raw = response.read()
            content_type = response.headers.get("Content-Type", "")
            if not raw:
                body = {}
            elif "json" in content_type:
                body = json.loads(raw)
            else:
                body = raw.decode(errors="replace")
            return response.status, body
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise RuntimeError(f"{method} {path}: HTTP {exc.code}: {detail}") from exc


def main() -> int:
    if not API_KEY:
        print("BLOCKED: set HAMYLION_API_KEY in the environment.")
        return 2

    print(f"Target: {BASE}")
    status, health = request("/health")
    assert status == 200 and health.get("status") == "ok", health
    print("PASS  API health")

    status, metrics = request("/metrics")
    assert status == 200 and "hamylion_http_requests_total" in metrics
    print("PASS  Prometheus metrics")

    event = {
        "type": "samurai.release.smoke",
        "payload": {"probe": "smoke-test", "created_at": int(time.time())},
        "idempotency_key": "samurai-smoke-" + uuid.uuid4().hex,
    }
    _, first = request("/v1/events", "POST", event)
    _, replay = request("/v1/events", "POST", event)
    assert first.get("event_id") == replay.get("event_id"), (first, replay)
    assert replay.get("replayed") is True, replay
    print("PASS  event creation and idempotent replay")

    event_id = first["event_id"]
    _, detail = request("/v1/events/" + event_id)
    assert detail.get("event_id") == event_id
    print("PASS  event status lookup")

    _, token = request("/v1/ws-token", "POST", {})
    assert token.get("token") and token.get("expires_in") == 60
    print("PASS  short-lived WebSocket token")

    print("VERIFIED: HAMYLION API smoke checks passed.")
    print(f"Test event retained for audit: {event_id}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        raise SystemExit(1)
