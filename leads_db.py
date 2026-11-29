"""
Neon PostgreSQL storage for leads.
Fail-safe: any DB error returns None/False and logs. Never raises.
"""
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def _get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL not set")
    return psycopg2.connect(DATABASE_URL, connect_timeout=5)


def init_db():
    """Create the leads table and indexes. Idempotent. Returns True/False."""
    try:
        with _get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS leads (
                        id SERIAL PRIMARY KEY,
                        clinic_id TEXT NOT NULL,
                        first_name TEXT NOT NULL,
                        contact TEXT NOT NULL,
                        contact_type TEXT NOT NULL,
                        treatment TEXT,
                        notes TEXT,
                        status TEXT NOT NULL DEFAULT 'New',
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );
                """)
                # Idempotent upgrade for existing deployments (no data loss).
                cur.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS notes TEXT;")
                cur.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS consent_given BOOLEAN NOT NULL DEFAULT FALSE;")
                cur.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS consent_at TIMESTAMPTZ;")
                cur.execute("ALTER TABLE leads ADD COLUMN IF NOT EXISTS consent_version TEXT;")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_leads_clinic_id ON leads(clinic_id);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_leads_created_at ON leads(created_at);")
            conn.commit()
        print("✅ Leads DB initialised")
        return True
    except Exception as e:
        print(f"⚠️ Leads DB init failed: {e}")
        return False


def insert_lead(
    clinic_id,
    first_name,
    contact,
    contact_type,
    treatment,
    notes=None,
    consent_given=False,
    consent_at=None,
    consent_version=None,
):
    """Insert a lead. Returns dict(id, created_at) on success, None on failure."""
    try:
        with _get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    INSERT INTO leads (
                        clinic_id, first_name, contact, contact_type, treatment, notes,
                        consent_given, consent_at, consent_version
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id, created_at
                """, (
                    clinic_id, first_name, contact, contact_type, treatment, notes,
                    consent_given, consent_at, consent_version,
                ))
                row = cur.fetchone()
            conn.commit()
        return dict(row) if row else None
    except Exception as e:
        print(f"❌ Insert lead failed: {e}")
        return None


def get_leads(clinic_id):
    """Return list of leads for a clinic, newest first. Empty list on failure."""
    try:
        with _get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT id, first_name, contact, contact_type, treatment, notes,
                           consent_given, consent_at, consent_version, status, created_at
                    FROM leads
                    WHERE clinic_id = %s
                    ORDER BY created_at DESC
                """, (clinic_id,))
                rows = cur.fetchall()
        return [{
            "id": r["id"],
            "first_name": r["first_name"],
            "contact": r["contact"],
            "contact_type": r["contact_type"],
            "treatment": r["treatment"],
            "notes": r["notes"],
            "consent_given": bool(r.get("consent_given")),
            "consent_at": r["consent_at"].isoformat() if r["consent_at"] else None,
            "consent_version": r.get("consent_version"),
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        } for r in rows]
    except Exception as e:
        print(f"❌ Get leads failed: {e}")
        return []


def update_lead_status(clinic_id, lead_id, status):
    """Update a lead's status. Returns True if a row was updated."""
    if status not in ("New", "Contacted", "Booked"):
        return False
    try:
        with _get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE leads SET status = %s WHERE id = %s AND clinic_id = %s",
                    (status, lead_id, clinic_id)
                )
                affected = cur.rowcount
            conn.commit()
        return affected > 0
    except Exception as e:
        print(f"❌ Update lead failed: {e}")
        return False


def delete_lead(clinic_id, lead_id):
    """Delete a lead (clinic-scoped). Returns True if a row was deleted."""
    try:
        with _get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM leads WHERE id = %s AND clinic_id = %s",
                    (lead_id, clinic_id)
                )
                affected = cur.rowcount
            conn.commit()
        return affected > 0
    except Exception as e:
        print(f"❌ Delete lead failed: {e}")
        return False


def cleanup_old_leads(days=90):
    """Delete leads older than N days (GDPR). Returns number deleted."""
    try:
        with _get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM leads WHERE created_at < NOW() - (%s * INTERVAL '1 day')",
                    (int(days),)
                )
                deleted = cur.rowcount
            conn.commit()
        if deleted:
            print(f"🧹 Cleaned up {deleted} leads older than {days} days")
        return deleted
    except Exception as e:
        print(f"❌ Cleanup failed: {e}")
        return 0