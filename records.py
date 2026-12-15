#!/usr/bin/env python3
"""Records of processing / personal-data inventory logic."""
import db as dbmod
import risk as riskmod

LAWFUL_BASES = ("consent", "contract", "legal_obligation",
                "legitimate_interests", "vital_interests", "public_task",
                "unknown")
SENSITIVITIES = ("low", "medium", "high", "critical")
STORAGE_TYPES = ("internal", "cloud", "third_party", "paper", "unknown")
ENCRYPTION = ("enabled", "partial", "disabled", "unknown")
ACCESS = ("strong", "basic", "none", "unknown")
STATUSES = ("active", "archived")


def _check(value, allowed, label):
    if value not in allowed:
        raise ValueError(f"{label} must be one of: {', '.join(allowed)}")
    return value


def add_record(conn, name, system="", purpose="", data_categories="",
               subject_types="", lawful_basis="unknown", retention_days=365,
               owner="", location="", storage_type="unknown", recipients="",
               sensitivity="medium", volume_estimate=0, encryption="unknown",
               access_control="unknown", oldest_data_date=None,
               last_reviewed=None, notes=""):
    name = (name or "").strip()
    if not name:
        raise ValueError("record name is required")
    _check(lawful_basis, LAWFUL_BASES, "lawful_basis")
    _check(sensitivity, SENSITIVITIES, "sensitivity")
    _check(storage_type, STORAGE_TYPES, "storage_type")
    _check(encryption, ENCRYPTION, "encryption")
    _check(access_control, ACCESS, "access_control")
    retention_days = int(retention_days)
    if retention_days <= 0:
        raise ValueError("retention_days must be positive")
    volume_estimate = int(volume_estimate or 0)
    if volume_estimate < 0:
        raise ValueError("volume_estimate cannot be negative")
    for label, value in (("oldest_data_date", oldest_data_date),
                         ("last_reviewed", last_reviewed)):
        if value:
            dbmod.parse_date(value)  # raises ValueError if malformed
    try:
        cur = conn.execute(
            """INSERT INTO records (name, system, purpose, data_categories,
               subject_types, lawful_basis, retention_days, owner, location,
               storage_type, recipients, sensitivity, volume_estimate,
               encryption, access_control, oldest_data_date, last_reviewed,
               notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (name, system, purpose, data_categories, subject_types,
             lawful_basis, retention_days, owner, location, storage_type,
             recipients, sensitivity, volume_estimate, encryption,
             access_control, oldest_data_date or None,
             last_reviewed or None, notes))
        conn.commit()
    except Exception as exc:
        if "UNIQUE" in str(exc):
            raise ValueError(f"a record named '{name}' already exists") from exc
        raise
    dbmod.audit(conn, "record_added", name)
    return cur.lastrowid


def get_record(conn, record_id):
    return conn.execute("SELECT * FROM records WHERE id=?",
                        (record_id,)).fetchone()


def get_by_name(conn, name):
    return conn.execute("SELECT * FROM records WHERE name=?",
                        (name,)).fetchone()


def list_records(conn, search="", sensitivity="", lawful_basis="",
                 status="", today=None):
    rows = conn.execute("SELECT * FROM records ORDER BY name").fetchall()
    out = []
    needle = (search or "").lower()
    for r in rows:
        if sensitivity and r["sensitivity"] != sensitivity:
            continue
        if lawful_basis and r["lawful_basis"] != lawful_basis:
            continue
        if status and r["status"] != status:
            continue
        if needle and needle not in " ".join(
                str(r[k] or "") for k in
                ("name", "system", "purpose", "data_categories", "owner",
                 "location", "subject_types")).lower():
            continue
        score, level, _ = riskmod.score_record(r, today)
        out.append({"record": r, "score": score, "level": level,
                    "retention": riskmod.retention_status(r, today)})
    out.sort(key=lambda x: -x["score"])
    return out


def set_status(conn, record_id, status):
    _check(status, STATUSES, "status")
    rec = get_record(conn, record_id)
    if rec is None:
        raise ValueError("record not found")
    conn.execute("UPDATE records SET status=? WHERE id=?", (status, record_id))
    conn.commit()
    dbmod.audit(conn, "record_status", f"{rec['name']} -> {status}")


def mark_reviewed(conn, record_id, today=None):
    from datetime import date
    rec = get_record(conn, record_id)
    if rec is None:
        raise ValueError("record not found")
    when = (dbmod.parse_date(today) if today else date.today()).isoformat()
    conn.execute("UPDATE records SET last_reviewed=? WHERE id=?",
                 (when, record_id))
    conn.commit()
    dbmod.audit(conn, "record_reviewed", f"{rec['name']} on {when}")
    return when
