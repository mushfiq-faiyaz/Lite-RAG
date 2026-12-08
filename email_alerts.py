"""
Resend HTTP API email sender (works on Render — uses port 443, not SMTP).
Returns True/False. Never raises.
"""
import os
from html import escape
import httpx
from dotenv import load_dotenv
from client_config import PRIMARY_COLOR, ACCENT_COLOR

load_dotenv()

RESEND_API_KEY = os.getenv("RESEND_API_KEY")
RESEND_URL = "https://api.resend.com/emails"
FROM_ADDRESS = os.getenv("RESEND_FROM_ADDRESS", "onboarding@resend.dev")
FROM_NAME = os.getenv("RESEND_FROM_NAME", "AI Assistant")


def send_lead_alert(clinic_email, lead_data):
    """
    Send lead alert email to the clinic.
    Returns True on success, False on any failure. Never raises.
    """
    if not RESEND_API_KEY:
        print("❌ RESEND_API_KEY not set")
        return False

    name = escape(lead_data.get("first_name", "Unknown"))
    treatment = escape(lead_data.get("treatment") or "Not specified")
    contact = escape(lead_data.get("contact", ""))
    contact_type = escape(lead_data.get("contact_type", ""))
    created = escape(lead_data.get("created_at", ""))
    notes_raw = (lead_data.get("notes") or "").strip()
    notes = escape(notes_raw).replace("\n", "<br>") if notes_raw else ""

    subject = f"🦷 New Lead: {name} — {treatment}"

    notes_row = f"""
          <tr>
            <td style="padding:10px 0;color:#888;vertical-align:top;"><strong>Notes</strong></td>
            <td style="padding:10px 0;color:#111;">{notes}</td>
          </tr>
    """ if notes else ""

    html = f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;max-width:560px;margin:0 auto;padding:0;background:#f4f4f4;">
      <div style="background:{PRIMARY_COLOR};padding:24px 20px;text-align:center;border-radius:12px 12px 0 0;">
        <h2 style="color:{ACCENT_COLOR};margin:0;font-size:20px;font-weight:700;letter-spacing:0.3px;">New Patient Lead</h2>
        <p style="color:#888;margin:6px 0 0;font-size:12px;">Captured via your AI assistant</p>
      </div>
      <div style="background:#ffffff;padding:24px 20px;border-radius:0 0 12px 12px;border:1px solid #eaeaea;border-top:none;">
        <table style="width:100%;border-collapse:collapse;font-size:14px;color:#333;">
          <tr>
            <td style="padding:10px 0;color:#888;width:110px;vertical-align:top;"><strong>Name</strong></td>
            <td style="padding:10px 0;color:#111;font-weight:600;">{name}</td>
          </tr>
          <tr>
            <td style="padding:10px 0;color:#888;vertical-align:top;"><strong>Contact</strong></td>
            <td style="padding:10px 0;color:#111;">{contact} <span style="color:#888;font-size:12px;">({contact_type})</span></td>
          </tr>
          <tr>
            <td style="padding:10px 0;color:#888;vertical-align:top;"><strong>Treatment</strong></td>
            <td style="padding:10px 0;color:#111;">{treatment}</td>
          </tr>{notes_row}
          <tr>
            <td style="padding:10px 0;color:#888;vertical-align:top;"><strong>Received</strong></td>
            <td style="padding:10px 0;color:#111;">{created}</td>
          </tr>
        </table>
        <div style="margin-top:24px;padding-top:16px;border-top:1px solid #eee;font-size:11px;color:#aaa;text-align:center;">
          Log in to your dashboard to manage this lead.
        </div>
      </div>
    </div>
    """

    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(
                RESEND_URL,
                headers={
                    "Authorization": f"Bearer {RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": f"{FROM_NAME} <{FROM_ADDRESS}>",
                    "to": [clinic_email],
                    "subject": subject,
                    "html": html,
                },
            )
        if r.status_code in (200, 201):
            print(f"✅ Lead email sent to {clinic_email}")
            return True
        print(f"❌ Resend failed: {r.status_code} {r.text[:200]}")
        return False
    except Exception as e:
        print(f"❌ Email send exception: {e}")
        return False