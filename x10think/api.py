from __future__ import annotations

import hmac
import os
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core import health, safe_action
from ai import analyze

BASE = Path(__file__).resolve().parent
app = FastAPI(title="X10THINK Sentinel API", version="0.1.0")

class AnalyzeRequest(BaseModel):
    payload: dict

def require_api_token(x_x10think_token: str | None = Header(default=None)):
    expected = os.getenv("X10THINK_API_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="X10THINK API authentication is not configured")
    if not x_x10think_token or not hmac.compare_digest(x_x10think_token, expected):
        raise HTTPException(status_code=401, detail="Invalid X10THINK token")

@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(BASE / "dashboard.html")

@app.get("/status")
def status():
    h = health()
    return {"agent": "online", "version": "0.1.0", "health": h["score"]}

@app.get("/health")
def health_route():
    return health()

@app.post("/scan", dependencies=[Depends(require_api_token)])
def scan():
    h = health()
    return {"health": h, "ai": analyze(h)}

@app.post("/action", dependencies=[Depends(require_api_token)])
def action(name: str):
    return safe_action(name)

@app.post("/analyze", dependencies=[Depends(require_api_token)])
def analyze_route(req: AnalyzeRequest):
    return analyze(req.payload)
