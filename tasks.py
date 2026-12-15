#!/usr/bin/env python3
"""Privacy remediation tasks (optionally linked to a record or DSAR)."""
from datetime import date

import db as dbmod

STATUSES = ("open", "in_progress", "done", "cancelled")
PRIORITIES = ("low", "medium", "high", "critical")
OPEN_STATUSES = ("open", "in_progress")


def _today(today):
    return dbmod.parse_date(today) if today else date.today()


def add_task(conn, title, due_date, record_id=None, dsar_id=None, owner="",
             priority="medium", notes=""):
    title = (title or "").strip()
    if not title:
        raise ValueError("task title is required")
    if priority not in PRIORITIES:
        raise ValueError(f"priority must be one of: {', '.join(PRIORITIES)}")
    due = dbmod.parse_date(due_date)
    if due is None:
        raise ValueError("due_date is required (YYYY-MM-DD)")
    if record_id is not None and conn.execute(
            "SELECT 1 FROM records WHERE id=?", (record_id,)).fetchone() is None:
        raise ValueError("linked record not found")
    if dsar_id is not None and conn.execute(
            "SELECT 1 FROM dsars WHERE id=?", (dsar_id,)).fetchone() is None:
        raise ValueError("linked DSAR not found")
    cur = conn.execute(
        """INSERT INTO tasks (record_id, dsar_id, title, owner, due_date,
           priority, notes) VALUES (?,?,?,?,?,?,?)""",
        (record_id, dsar_id, title, owner, due.isoformat(), priority, notes))
    conn.commit()
    dbmod.audit(conn, "task_added", f"{title} due {due.isoformat()}")
    return cur.lastrowid


def get_task(conn, task_id):
    return conn.execute(
        """SELECT t.*, r.name AS record_name, d.reference AS dsar_reference
           FROM tasks t LEFT JOIN records r ON r.id=t.record_id
           LEFT JOIN dsars d ON d.id=t.dsar_id WHERE t.id=?""",
        (task_id,)).fetchone()


def annotate(task, today=None):
    today = _today(today)
    is_open = task["status"] in OPEN_STATUSES
    left = (dbmod.parse_date(task["due_date"]) - today).days if is_open else None
    return {"task": task, "days_left": left,
            "overdue": left is not None and left < 0,
            "due_soon": left is not None and 0 <= left <= 7}


def list_tasks(conn, status="", record_id=None, dsar_id=None, today=None):
    rows = conn.execute(
        """SELECT t.*, r.name AS record_name, d.reference AS dsar_reference
           FROM tasks t LEFT JOIN records r ON r.id=t.record_id
           LEFT JOIN dsars d ON d.id=t.dsar_id
           ORDER BY t.due_date, t.id""").fetchall()
    out = []
    for t in rows:
        if status and t["status"] != status:
            continue
        if record_id is not None and t["record_id"] != record_id:
            continue
        if dsar_id is not None and t["dsar_id"] != dsar_id:
            continue
        out.append(annotate(t, today))
    return out


def overdue_tasks(conn, today=None):
    return [a for a in list_tasks(conn, today=today) if a["overdue"]]


def set_status(conn, task_id, status, today=None):
    if status not in STATUSES:
        raise ValueError(f"status must be one of: {', '.join(STATUSES)}")
    task = get_task(conn, task_id)
    if task is None:
        raise ValueError("task not found")
    completed = _today(today).isoformat() if status == "done" else None
    conn.execute("UPDATE tasks SET status=?, completed_at=? WHERE id=?",
                 (status, completed, task_id))
    conn.commit()
    dbmod.audit(conn, "task_status", f"#{task_id} {task['title']} -> {status}")
    return status
