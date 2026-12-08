"""
Dashboard routes: login, lead management, page serving.
Uses HMAC-signed tokens — no JWT libs, no cookies, survives Render restarts.
"""
import hmac
import hashlib
import os
import time
from collections import defaultdict
from dotenv import load_dotenv
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from client_config import CLINIC_ID, CLIENT_NAME
from leads_db import get_leads, update_lead_status, delete_lead
from security import get_client_ip

load_dotenv()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
DASHBOARD_SECRET = os.getenv("DASHBOARD_SECRET", "")

router = APIRouter()

TOKEN_TTL = 8 * 60 * 60  # 8 hours

# --- Login brute-force protection ---
_login_attempts: dict[str, list[float]] = defaultdict(list)
_MAX_LOGIN_ATTEMPTS = 5
_LOGIN_WINDOW = 900  # 15 minutes


def _check_login_rate(ip: str) -> bool:
    now = time.time()
    _login_attempts[ip] = [t for t in _login_attempts[ip] if now - t < _LOGIN_WINDOW]
    return len(_login_attempts[ip]) < _MAX_LOGIN_ATTEMPTS


_WEAK_PASSWORDS = {"", "password", "admin", "your_chosen_dashboard_password", "changeme"}
if ADMIN_PASSWORD.lower() in _WEAK_PASSWORDS:
    print("⚠️  WARNING: ADMIN_PASSWORD is weak or a placeholder. Change it in .env immediately!")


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
def login(req: LoginRequest, request: Request):
    ip = get_client_ip(request)
    if ip not in ("127.0.0.1", "::1", "localhost", "testclient"):
        if not _check_login_rate(ip):
            raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")
        _login_attempts[ip].append(time.time())
    if not ADMIN_PASSWORD or not req.password or req.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid password")
    _login_attempts[ip].clear()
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