#!/usr/bin/env python3
"""Privacy risk scoring per record of processing (0-100) + org score.

Deterministic: every function accepts a reference date (`today`).
This is a prioritisation aid only — NOT legal advice and NOT a
compliance certification.
"""
from datetime import date, timedelta

import db as dbmod

SENSITIVITY_POINTS = {"low": 5, "medium": 15, "high": 30, "critical": 45}
ENCRYPTION_POINTS = {"enabled": 0, "partial": 6, "unknown": 8, "disabled": 12}
ACCESS_POINTS = {"strong": 0, "basic": 6, "unknown": 8, "none": 12}
STORAGE_POINTS = {"internal": 0, "cloud": 4, "paper": 6, "third_party": 8,
                  "unknown": 8}
SPECIAL_CATEGORIES = ("health", "biometric", "genetic", "religion",
                      "political", "ethnic", "sexual", "criminal",
                      "children", "location tracking", "financial")


def _today(today):
    return dbmod.parse_date(today) if today else date.today()


def retention_expiry(record):
    """Date the oldest data passes its retention period, or None."""
    oldest = dbmod.parse_date(record["oldest_data_date"])
    if oldest is None:
        return None
    return oldest + timedelta(days=int(record["retention_days"]))


def retention_status(record, today=None):
    """Return dict: state ok|due_soon|past_retention|unknown, expiry,
    days_overdue (past only), days_left (ok/due_soon only)."""
    today = _today(today)
    expiry = retention_expiry(record)
    if expiry is None:
        return {"state": "unknown", "expiry": None,
                "days_overdue": 0, "days_left": None}
    delta = (expiry - today).days
    if delta < 0:
        return {"state": "past_retention", "expiry": expiry.isoformat(),
                "days_overdue": -delta, "days_left": 0}
    state = "due_soon" if delta <= 30 else "ok"
    return {"state": state, "expiry": expiry.isoformat(),
            "days_overdue": 0, "days_left": delta}


def score_record(record, today=None):
    """Return (score 0-100, level, [(factor, points), ...] breakdown)."""
    today = _today(today)
    if record["status"] == "archived":
        return 0, "low", [("Archived record", 0)]
    parts = []

    def add(label, points):
        if points:
            parts.append((label, points))

    base = SENSITIVITY_POINTS.get(record["sensitivity"], 25)
    parts.append((f"Sensitivity: {record['sensitivity']}", base))
    if record["lawful_basis"] == "unknown":
        add("No lawful basis recorded", 15)
    cats = (record["data_categories"] or "").lower()
    hits = [c for c in SPECIAL_CATEGORIES if c in cats]
    if hits:
        add(f"Sensitive categories ({', '.join(hits[:3])})", 10)
    add(f"Encryption: {record['encryption']}",
        ENCRYPTION_POINTS.get(record["encryption"], 8))
    add(f"Access control: {record['access_control']}",
        ACCESS_POINTS.get(record["access_control"], 8))
    add(f"Storage: {record['storage_type']}",
        STORAGE_POINTS.get(record["storage_type"], 8))
    if not (record["owner"] or "").strip():
        add("No owner assigned", 8)
    if int(record["volume_estimate"] or 0) >= 10000:
        add("Large volume (10,000+ people)", 8)
    elif int(record["volume_estimate"] or 0) >= 1000:
        add("Volume 1,000+ people", 4)
    retention_days = int(record["retention_days"])
    if retention_days > 1825:
        add("Very long retention (>5 years)", 10)
    elif retention_days > 730:
        add("Long retention (>2 years)", 5)
    ret = retention_status(record, today)
    if ret["state"] == "past_retention":
        add(f"Past retention by {ret['days_overdue']} days", 20)
    elif ret["state"] == "due_soon":
        add("Retention expiry within 30 days", 8)
    elif ret["state"] == "unknown":
        add("Oldest-data date unknown (retention uncheckable)", 5)
    reviewed = dbmod.parse_date(record["last_reviewed"])
    if reviewed is None:
        add("Never reviewed", 8)
    else:
        age = (today - reviewed).days
        if age > 365:
            add("Not reviewed in over a year", 10)
        elif age > 180:
            add("Not reviewed in over 6 months", 5)
    score = min(100, sum(p for _, p in parts))
    return score, risk_level(score), parts


def risk_level(score):
    if score >= 80:
        return "critical"
    if score >= 60:
        return "high"
    if score >= 35:
        return "medium"
    return "low"


def org_risk(records, overdue_dsars=0, overdue_tasks=0, today=None):
    """Organisation score: average active-record score plus capped
    penalties for overdue DSARs (+5 each, max 15) and overdue tasks
    (+2 each, max 10). Returns (score, level)."""
    active = [r for r in records if r["status"] == "active"]
    if not active:
        return 0, "low"
    avg = sum(score_record(r, today)[0] for r in active) / len(active)
    score = min(100, round(avg + min(15, 5 * overdue_dsars)
                           + min(10, 2 * overdue_tasks)))
    return score, risk_level(score)
