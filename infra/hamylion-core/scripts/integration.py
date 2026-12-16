#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
import uuid

import websockets

API = os.getenv("HAMYLION_URL", "http://127.0.0.1:8000").rstrip("/")
BRIDGE = os.getenv("SAMURAI_BRIDGE_URL", "http://127.0.0.1:8010").rstrip("/")
KEY = os.getenv("HAMYLION_API_KEY", "")


def http(base: str, path: str, method: str = "GET", payload: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"X-API-Key": KEY, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise RuntimeError(f"{method} {base}{path}: HTTP {exc.code}: {detail}") from exc


def wait_for_bridge() -> None:
    deadline = time.monotonic() + 75
    last_error = None
    while time.monotonic() < deadline:
        try:
            status, body = http(BRIDGE, "/health")
            if status == 200 and body.get("status") == "ok":
                return
        except Exception as exc:
            last_error = exc
        time.sleep(2)
    raise RuntimeError(f"Bridge did not become healthy: {last_error}")


async def wait_for_delivery(ws, expected_ids: set[str]) -> None:
    received = set()
    deadline = time.monotonic() + 25
    while received != expected_ids and time.monotonic() < deadline:
        raw = await asyncio.wait_for(ws.recv(), timeout=max(1, deadline - time.monotonic()))
        event = json.loads(raw)
        event_id = event.get("event_id")
        if event_id in expected_ids:
            await ws.send(json.dumps({"type": "ack", "event_id": event_id, "delivery_attempt_id": event.get("delivery_attempt_id")}))
            received.add(event_id)
    if received != expected_ids:
        raise AssertionError(f"Missing WebSocket deliveries: {sorted(expected_ids - received)}")


async def wait_until_delivered(event_ids: set[str]) -> None:
    deadline = time.monotonic() + 15
    pending = set(event_ids)
    while pending and time.monotonic() < deadline:
        for event_id in tuple(pending):
            _, body = await asyncio.to_thread(http, API, f"/v1/events/{event_id}")
            if body.get("status") == "delivered":
                pending.remove(event_id)
        if pending:
            await asyncio.sleep(0.5)
    if pending:
        raise AssertionError(f"ACKs were not persisted for: {sorted(pending)}")


async def main() -> None:
    if not KEY:
        raise RuntimeError("HAMYLION_API_KEY is required")
    wait_for_bridge()
    _, token_body = http(API, "/v1/ws-token", "POST", {})
    token = token_body["token"]
    ws_url = API.replace("http://", "ws://").replace("https://", "wss://")
    ws_url += f"/v1/ws?project_id=default-project&token={token}"

    async with websockets.connect(ws_url, open_timeout=10) as ws:
        source_key = "compose-e2e-" + uuid.uuid4().hex
        _, source = await asyncio.to_thread(http, API, "/v1/events", "POST", {
            "type": "samurai.compose.e2e",
            "payload": {"probe": "worker-to-websocket"},
            "idempotency_key": source_key,
        })
        await wait_for_delivery(ws, {source["event_id"]})
        await wait_until_delivered({source["event_id"]})
        print("PASS  PostgreSQL -> outbox -> Redis Streams -> worker -> Redis Pub/Sub -> WebSocket -> ACK")

        diagnostic_key = "compose-diagnostic-" + uuid.uuid4().hex
        _, result = await asyncio.to_thread(http, BRIDGE, "/v1/events/diagnose", "POST", {
            "type": "samurai.diagnostic.e2e",
            "payload": {"probe": "x10think-diagnostic"},
            "idempotency_key": diagnostic_key,
            "module": "release_verification",
            "source": "compose-integration",
        })
        analysis = result["diagnostics"]["analysis"]
        assert analysis["rule_based"] is True, analysis
        assert analysis["plan"]["execution"] == "disabled", analysis
        assert analysis["plan"]["requires_human_approval"] is True, analysis
        ids = {
            result["source_event"]["event_id"],
            result["diagnostic_event"]["event_id"],
        }
        await wait_for_delivery(ws, ids)
        await wait_until_delivered(ids)
        print("PASS  Bridge -> X10THINK deterministic diagnosis -> HAMYLION events -> WebSocket ACK")
        print("VERIFIED: end-to-end Compose integration passed.")


if __name__ == "__main__":
    asyncio.run(main())
