#!/usr/bin/env python3
"""Data subject requests (DSAR): access/deletion/correction/etc.

Default response deadline is 30 days from receipt (a common legal
deadline — check your own jurisdiction; this is not legal advice).
"""
from datetime import date, timedelta

import db as dbmod

REQUEST_TYPES = ("access", "deletion", "correction", "portability",
                 "objection", "restriction")
STATUSES = ("received", "awaiting_verification", "in_progress",
            "completed", "rejected")
OPEN_STATUSES = ("received", "awaiting_verification", "in_progress")
# Allowed status workflow transitions.
TRANSITIONS = {
    "received": {"awaiting_verification", "in_progress", "rejected"},
    "awaiting_verification": {"in_progress", "rejected"},
    "in_progress": {"awaiting_verification", "completed", "rejected"},
    "completed": set(),
    "rejected": set(),
}
DEFAULT_DEADLINE_DAYS = 30


def _today(today):
    return dbmod.parse_date(today) if today else date.today()


def due_date_for(received_date, deadline_days=DEFAULT_DEADLINE_DAYS):
    received = dbmod.parse_date(received_date)
    if received is None:
        raise ValueError("received_date is required")
    return (received + timedelta(days=int(deadline_days))).isoformat()


def add_dsar(conn, reference, request_type="access", subject_name="",
             received_date=None, owner="", notes="",
             deadline_days=DEFAULT_DEADLINE_DAYS):
    reference = (reference or "").strip()
    if not reference:
        raise ValueError("DSAR reference is required")
    if request_type not in REQUEST_TYPES:
        raise ValueError(
            f"request_type must be one of: {', '.join(REQUEST_TYPES)}")
    received = dbmod.parse_date(received_date) or date.today()
    due = due_date_for(received, deadline_days)
    try:
        cur = conn.execute(
            """INSERT INTO dsars (reference, request_type, subject_name,
               received_date, due_date, owner, notes) VALUES (?,?,?,?,?,?,?)""",
            (reference, request_type, subject_name, received.isoformat(),
             due, owner, notes))
        conn.commit()
    except Exception as exc:
        if "UNIQUE" in str(exc):
            raise ValueError(
                f"a DSAR with reference '{reference}' already exists") from exc
        raise
    dbmod.audit(conn, "dsar_added", f"{reference} ({request_type}) due {due}")
    return cur.lastrowid


def get_dsar(conn, dsar_id):
    return conn.execute("SELECT * FROM dsars WHERE id=?", (dsar_id,)).fetchone()


def is_open(dsar):
    return dsar["status"] in OPEN_STATUSES


def days_left(dsar, today=None):
    """Days until due date (negative = overdue). None if closed."""
    if not is_open(dsar):
        return None
    return (dbmod.parse_date(dsar["due_date"]) - _today(today)).days


def is_overdue(dsar, today=None):
    left = days_left(dsar, today)
    return left is not None and left < 0


def annotate(dsar, today=None):
    left = days_left(dsar, today)
    return {"dsar": dsar, "days_left": left,
            "overdue": left is not None and left < 0,
            "due_soon": left is not None and 0 <= left <= 7}


def list_dsars(conn, status="", request_type="", today=None):
    rows = conn.execute(
        "SELECT * FROM dsars ORDER BY due_date, reference").fetchall()
    out = []
    for d in rows:
        if status and d["status"] != status:
            continue
        if request_type and d["request_type"] != request_type:
            continue
        out.append(annotate(d, today))
    return out


def overdue_dsars(conn, today=None):
    return [a for a in list_dsars(conn, today=today) if a["overdue"]]


def set_status(conn, dsar_id, new_status, today=None):
    if new_status not in STATUSES:
        raise ValueError(f"status must be one of: {', '.join(STATUSES)}")
    dsar = get_dsar(conn, dsar_id)
    if dsar is None:
        raise ValueError("DSAR not found")
    if new_status == dsar["status"]:
        return dsar["status"]
    if new_status not in TRANSITIONS[dsar["status"]]:
        raise ValueError(
            f"cannot move DSAR from '{dsar['status']}' to '{new_status}'")
    completed = (_today(today).isoformat()
                 if new_status in ("completed", "rejected") else None)
    conn.execute(
        "UPDATE dsars SET status=?, completed_date=? WHERE id=?",
        (new_status, completed, dsar_id))
    conn.commit()
    dbmod.audit(conn, "dsar_status",
                f"{dsar['reference']} {dsar['status']} -> {new_status}")
    return new_status
