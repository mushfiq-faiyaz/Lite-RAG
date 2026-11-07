"""
Dashboard routes: login, lead management, page serving.
Uses HMAC-signed tokens — no JWT libs, no cookies, survives Render restarts.
"""
import hmac
import hashlib
import time
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from client_config import CLINIC_ID, CLIENT_NAME, ADMIN_PASSWORD, DASHBOARD_SECRET
from leads_db import get_leads, update_lead_status, delete_lead

router = APIRouter()

TOKEN_TTL = 8 * 60 * 60  # 8 hours


def _make_token():
    ts = str(int(time.time()))
    payload = f"{CLINIC_ID}|{ts}"
    sig = hmac.new(DASHBOARD_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def _verify_token(token):
    try:
        parts = token.split("|")
        if len(parts) != 3:
            return False
        cid, ts_str, sig = parts
        if cid != CLINIC_ID:
            return False
        ts = int(ts_str)
        if time.time() - ts > TOKEN_TTL:
            return False
        expected = hmac.new(
            DASHBOARD_SECRET.encode(),
            f"{cid}|{ts_str}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(sig, expected)
    except Exception:
        return False


def _require_auth(x_dashboard_token):
    if not x_dashboard_token or not _verify_token(x_dashboard_token):
        raise HTTPException(status_code=401, detail="Unauthorized")


class LoginRequest(BaseModel):
    password: str


class StatusUpdate(BaseModel):
    status: str


@router.post("/dashboard/login")
def login(req: LoginRequest):
    if not ADMIN_PASSWORD or not req.password or req.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid password")
    return {"token": _make_token(), "client_name": CLIENT_NAME}


@router.get("/dashboard/leads")
def list_leads(x_dashboard_token: str = Header(None)):
    _require_auth(x_dashboard_token)
    return {"leads": get_leads(CLINIC_ID)}


@router.post("/dashboard/leads/{lead_id}/status")
def set_status(lead_id: int, req: StatusUpdate, x_dashboard_token: str = Header(None)):
    _require_auth(x_dashboard_token)
    if req.status not in ("New", "Contacted", "Booked"):
        raise HTTPException(status_code=400, detail="Invalid status")
    if not update_lead_status(CLINIC_ID, lead_id, req.status):
        raise HTTPException(status_code=404, detail="Lead not found")
    return {"success": True}


@router.delete("/dashboard/leads/{lead_id}")
def remove_lead(lead_id: int, x_dashboard_token: str = Header(None)):
    _require_auth(x_dashboard_token)
    if not delete_lead(CLINIC_ID, lead_id):
        raise HTTPException(status_code=404, detail="Lead not found")
    return {"success": True}


@router.get("/dashboard")
@router.get("/dashboard.html")
def serve_dashboard():
    return FileResponse("dashboard.html")