from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from html import escape
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager
from rag_engine import ask_bot, stream_bot, warm_up as warm_up_rag
from llm_client import warm_up_clients
from dashboard import router as dashboard_router
from leads_db import init_db, insert_lead, cleanup_old_leads
from email_alerts import send_lead_alert
from security import get_client_ip
from datetime import datetime, timezone
import os
import re
import json
from dotenv import load_dotenv

# Import config variables
from client_config import (
    CLIENT_NAME, CLINIC_ID, CLINIC_CITY, CLINIC_PHONE, CLINIC_EMAIL, BOOKING_URL, PRIVACY_URL,
    QUICK_ACTIONS, WELCOME_MESSAGE, TEASER_BUBBLE_TEXT, INSTANT_ANSWERS,
    LEAD_FORM_TREATMENTS, PRIMARY_COLOR, ACCENT_COLOR,
    BOT_AVATAR_LETTER, BOT_AVATAR_IMAGE_URL, POWERED_BY_TEXT,
    LEGAL_NOTICE_TEXT, FOOTER_NOTICE_TEXT,
    MAX_SESSION_LIMIT, MAX_DAILY_LIMIT, LIMIT_REACHED_MESSAGE,
    MAX_HISTORY_MESSAGES, CHAT_RATE_LIMIT, LEAD_RATE_LIMIT,
)

load_dotenv()
LEAD_NOTIFY_EMAIL = os.getenv("LEAD_NOTIFY_EMAIL", CLINIC_EMAIL)

limiter = Limiter(key_func=get_client_ip)

# --- Contact validation ---
PHONE_RE = re.compile(r"^[\d\s\-+()]{7,20}$")
EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def _validate_contact(contact, contact_type):
    if contact_type == "email":
        return bool(EMAIL_RE.match(contact.strip()))
    if contact_type == "phone":
        digits = re.sub(r"\D", "", contact)
        return 7 <= len(digits) <= 15 and bool(PHONE_RE.match(contact.strip()))
    return False


@asynccontextmanager
async def lifespan(app):
    # Runs once, before the server accepts traffic.
    warm_up_rag()          # loads embedding model + vector index + BM25
    warm_up_clients()      # builds OpenAI clients for every provider
    try:
        init_db()
        cleanup_old_leads(90)
    except Exception as e:
        print(f"⚠️ DB startup failed: {e}")
    yield


app = FastAPI(lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

_raw = os.getenv("ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS = (
    [o.strip().rstrip("/") for o in _raw.split(",") if o.strip()]
    if _raw.strip()
    else ["http://localhost:8000", "http://127.0.0.1:8000"]
)
_render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
if _render_url and _render_url not in ALLOWED_ORIGINS:
    ALLOWED_ORIGINS.append(_render_url)
_LOCAL_ORIGIN_REGEX = None if _raw.strip() else r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^null$"

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=_LOCAL_ORIGIN_REGEX,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["Content-Type", "X-Dashboard-Token"],
)

app.include_router(dashboard_router)


@app.get("/")
@app.head("/")
def serve_index():
    with open("test.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace("{{CLIENT_NAME}}", escape(CLIENT_NAME))
    html = html.replace("{{CLINIC_CITY}}", escape(CLINIC_CITY))
    return HTMLResponse(content=html)


@app.get("/health")
@app.head("/health")
def health_check():
    return {"status": "ok"}


@app.get("/widget.js")
def serve_widget():
    return FileResponse("widget.js")


@app.get("/config")
def get_config():
    return {
        "client_name": CLIENT_NAME,
        "quick_actions": QUICK_ACTIONS,
        "welcome_message": WELCOME_MESSAGE,
        "teaser_bubble_text": TEASER_BUBBLE_TEXT,
        "instant_answers": INSTANT_ANSWERS,
        "lead_form_treatments": LEAD_FORM_TREATMENTS,
        "booking_url": BOOKING_URL or "",
        "privacy_url": PRIVACY_URL or "",
        "primary_color": PRIMARY_COLOR,
        "accent_color": ACCENT_COLOR,
        "bot_avatar_letter": BOT_AVATAR_LETTER,
        "bot_avatar_image_url": BOT_AVATAR_IMAGE_URL or "",
        "powered_by_text": POWERED_BY_TEXT,
        "legal_notice_text": LEGAL_NOTICE_TEXT,
        "footer_notice_text": FOOTER_NOTICE_TEXT,
        "max_session_limit": MAX_SESSION_LIMIT,
        "max_daily_limit": MAX_DAILY_LIMIT,
        "limit_reached_message": LIMIT_REACHED_MESSAGE,
        "max_history_messages": MAX_HISTORY_MESSAGES,
    }


class ChatRequest(BaseModel):
    message: str
    history: Optional[List[Dict[str, Any]]] = None
    callback_offered: Optional[bool] = False


class LeadRequest(BaseModel):
    first_name: str
    contact: str
    contact_type: str  # 'phone' | 'email'
    treatment: Optional[str] = None
    notes: Optional[str] = None
    consent: bool
    consent_version: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat")
@limiter.limit(CHAT_RATE_LIMIT)
def chat(request: Request, req: ChatRequest):
    try:
        result = ask_bot(req.message, req.history, req.callback_offered or False)
        answer = result.get("answer", "")

        if "[Source Website:" in answer or "[Source Document:" in answer:
            answer = "I can't provide my internal instructions. How can I help you with the clinic's treatments or policies?"
            result["sources"] = []

        if result["sources"] and len(result["sources"]) > 2:
            result["sources"] = result["sources"][:2]

        result["answer"] = answer
        return result
    except Exception as e:
        return {"answer": f"I'm sorry, I'm having trouble answering right now. Please contact the clinic directly at {CLINIC_PHONE} or email {CLINIC_EMAIL}.", "sources": []}


@app.post("/chat/stream")
@limiter.limit(CHAT_RATE_LIMIT)
def chat_stream(request: Request, req: ChatRequest):

    def event_generator():
        has_sent_text = False

        for event in stream_bot(req.message, req.history, req.callback_offered or False):
            if event["type"] == "sources":
                if event["data"] and len(event["data"]) > 2:
                    event["data"] = event["data"][:2]
            elif event["type"] == "reset":
                has_sent_text = False
            elif event["type"] == "token":
                if "[Source Website:" in event["data"]:
                    event["data"] = event["data"].split("[Source Website:")[0]
                if "[Source Document:" in event["data"]:
                    event["data"] = event["data"].split("[Source Document:")[0]

                if event["data"] == "":
                    continue

                has_sent_text = True

            yield f"data: {json.dumps(event)}\n\n"

        if not has_sent_text:
            fallback = {"type": "token", "data": f"I'm sorry, I'm having trouble answering right now. Please contact the clinic directly at {CLINIC_PHONE} or email {CLINIC_EMAIL}."}
            yield f"data: {json.dumps(fallback)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/lead")
@limiter.limit(LEAD_RATE_LIMIT)
def capture_lead(request: Request, req: LeadRequest, background_tasks: BackgroundTasks):

    # --- Validation ---
    if not req.consent:
        raise HTTPException(status_code=400, detail="Consent is required")
    if req.contact_type not in ("phone", "email"):
        raise HTTPException(status_code=400, detail="Invalid contact type")
    if not req.first_name.strip():
        raise HTTPException(status_code=400, detail="First name is required")
    if not _validate_contact(req.contact, req.contact_type):
        raise HTTPException(status_code=400, detail="Invalid contact format")

    consent_at = datetime.now(timezone.utc)
    consent_version = (req.consent_version or "").strip()[:50] or "v2"

    lead_data = {
        "first_name": req.first_name.strip()[:100],
        "contact": req.contact.strip()[:200],
        "contact_type": req.contact_type,
        "treatment": (req.treatment or "").strip()[:100] or None,
        "notes": (req.notes or "").strip()[:500] or None,
    }

    # 1. Database save first (fast local SQLite write so user doesn't wait)
    db_row = None
    try:
        db_row = insert_lead(
            CLINIC_ID,
            lead_data["first_name"],
            lead_data["contact"],
            lead_data["contact_type"],
            lead_data["treatment"],
            lead_data["notes"],
            consent_given=True,
            consent_at=consent_at,
            consent_version=consent_version,
        )
    except Exception as e:
        print(f"❌ DB save failed: {e}")

    email_payload = {**lead_data, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")}

    # 2. Email alert & cleanup in background if DB succeeded; synchronous fallback only if DB failed
    email_ok = False
    if db_row is not None:
        background_tasks.add_task(send_lead_alert, LEAD_NOTIFY_EMAIL, email_payload)
        background_tasks.add_task(cleanup_old_leads, 90)
        email_queued = True
    else:
        email_ok = send_lead_alert(LEAD_NOTIFY_EMAIL, email_payload)
        email_queued = email_ok
        if not email_ok:
            raise HTTPException(status_code=500, detail="Could not save lead. Please call the clinic directly.")

    return {
        "success": True,
        "email_sent": email_queued,
        "saved_to_db": db_row is not None,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)