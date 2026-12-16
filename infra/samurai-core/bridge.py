from __future__ import annotations

import hashlib
import json
import os
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

HAMYLION_URL = os.getenv("HAMYLION_URL", "http://localhost:8000").rstrip("/")
HAMYLION_API_KEY = os.getenv("HAMYLION_API_KEY", "")
X10THINK_URL = os.getenv("X10THINK_URL", "http://localhost:7010").rstrip("/")
X10THINK_API_TOKEN = os.getenv("X10THINK_API_TOKEN", HAMYLION_API_KEY)

app = FastAPI(title="SAMURAI Core Bridge", version="1.1.0")


class EventIn(BaseModel):
    type: str = Field(min_length=1, max_length=128)
    payload: dict[str, Any]
    idempotency_key: str | None = Field(default=None, max_length=255)
    module: str | None = Field(default=None, max_length=64)
    source: str | None = Field(default=None, max_length=64)
    schema_version: str = "1.0"


def _event_body(event: EventIn, idem: str) -> dict[str, Any]:
    payload = dict(event.payload)
    payload["_samurai"] = {
        "module": event.module,
        "source": event.source,
        "schema_version": event.schema_version,
    }
    return {"type": event.type, "payload": payload, "idempotency_key": idem}


def _idempotency_key(event: EventIn) -> str:
    if event.idempotency_key:
        return event.idempotency_key
    canonical = json.dumps(
        event.model_dump(exclude={"idempotency_key"}),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return "samurai-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _publish(client: httpx.AsyncClient, body: dict[str, Any], key: str) -> dict[str, Any]:
    response = await client.post(
        f"{HAMYLION_URL}/v1/events",
        json=body,
        headers={"X-API-Key": key},
    )
    if response.status_code >= 400:
        raise HTTPException(502, f"HAMYLION rejected event ({response.status_code}): {response.text[:500]}")
    return response.json()


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "service": "samurai-core-bridge",
        "status": "ok",
        "hamylion_url": HAMYLION_URL,
        "x10think_url": X10THINK_URL,
    }


@app.post("/v1/events")
async def publish(event: EventIn, x_api_key: str | None = Header(default=None)):
    key = x_api_key or HAMYLION_API_KEY
    if not key:
        raise HTTPException(500, "HAMYLION_API_KEY is not configured")

    idem = _idempotency_key(event)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await _publish(client, _event_body(event, idem), key)
    except httpx.RequestError as exc:
        raise HTTPException(503, f"HAMYLION is unavailable: {type(exc).__name__}") from exc


@app.post("/v1/events/diagnose")
async def publish_and_diagnose(event: EventIn, x_api_key: str | None = Header(default=None)):
    """Run X10THINK diagnostics, then durably enqueue the source and result events."""
    key = x_api_key or HAMYLION_API_KEY
    if not key:
        raise HTTPException(500, "HAMYLION_API_KEY is not configured")
    if not X10THINK_API_TOKEN:
        raise HTTPException(503, "X10THINK_API_TOKEN is not configured")

    idem = _idempotency_key(event)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            telemetry_response = await client.get(f"{X10THINK_URL}/health")
            if telemetry_response.status_code >= 400:
                raise HTTPException(503, "X10THINK telemetry endpoint is unhealthy")
            telemetry = telemetry_response.json()

            analysis_response = await client.post(
                f"{X10THINK_URL}/analyze",
                json={"payload": {"event": event.model_dump(), "telemetry": telemetry}},
                headers={"X-X10THINK-Token": X10THINK_API_TOKEN},
            )
            if analysis_response.status_code >= 400:
                raise HTTPException(503, "X10THINK analysis endpoint failed")
            analysis = analysis_response.json()

            source_result = await _publish(client, _event_body(event, idem), key)
            diagnostic_idem = "x10diag-" + hashlib.sha256(idem.encode("utf-8")).hexdigest()
            diagnostic_event = {
                "type": "x10think.diagnostic.completed",
                "payload": {
                    "source_event_id": source_result.get("event_id"),
                    "source_event_type": event.type,
                    "source_idempotency_key": idem,
                    "telemetry": telemetry,
                    "analysis": analysis,
                    "execution": "not_requested",
                },
                "idempotency_key": diagnostic_idem,
            }
            diagnostic_result = await _publish(client, diagnostic_event, key)
            return {
                "source_event": source_result,
                "diagnostic_event": diagnostic_result,
                "diagnostics": {
                    "engine": "X10THINK Sentinel",
                    "telemetry": telemetry,
                    "analysis": analysis,
                    "execution": "disabled",
                },
            }
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        raise HTTPException(503, f"Diagnostic pipeline dependency unavailable: {type(exc).__name__}") from exc
    except ValueError as exc:
        raise HTTPException(502, "Diagnostic pipeline returned invalid JSON") from exc
