#!/usr/bin/env python3
"""SQLite store for the Data Privacy Management Platform.

Tables: records (records of processing / data inventory), dsars
(data subject requests), tasks (remediation), audit_log.

This tool only records privacy-management data you enter yourself.
It never collects, scans or connects to any external system, and it
is NOT legal advice.
"""
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(BASE_DIR, "privacy.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    system TEXT NOT NULL DEFAULT '',
    purpose TEXT NOT NULL DEFAULT '',
    data_categories TEXT NOT NULL DEFAULT '',
    subject_types TEXT NOT NULL DEFAULT '',
    lawful_basis TEXT NOT NULL DEFAULT 'unknown'
        CHECK (lawful_basis IN ('consent','contract','legal_obligation',
               'legitimate_interests','vital_interests','public_task','unknown')),
    retention_days INTEGER NOT NULL DEFAULT 365 CHECK (retention_days > 0),
    owner TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    storage_type TEXT NOT NULL DEFAULT 'unknown'
        CHECK (storage_type IN ('internal','cloud','third_party','paper','unknown')),
    recipients TEXT NOT NULL DEFAULT '',
    sensitivity TEXT NOT NULL DEFAULT 'medium'
        CHECK (sensitivity IN ('low','medium','high','critical')),
    volume_estimate INTEGER NOT NULL DEFAULT 0 CHECK (volume_estimate >= 0),
    encryption TEXT NOT NULL DEFAULT 'unknown'
        CHECK (encryption IN ('enabled','partial','disabled','unknown')),
    access_control TEXT NOT NULL DEFAULT 'unknown'
        CHECK (access_control IN ('strong','basic','none','unknown')),
    oldest_data_date TEXT,
    last_reviewed TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','archived')),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (date('now'))
);
CREATE TABLE IF NOT EXISTS dsars (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference TEXT NOT NULL UNIQUE,
    request_type TEXT NOT NULL DEFAULT 'access'
        CHECK (request_type IN ('access','deletion','correction',
               'portability','objection','restriction')),
    subject_name TEXT NOT NULL DEFAULT '',
    received_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'received'
        CHECK (status IN ('received','awaiting_verification','in_progress',
               'completed','rejected')),
    owner TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    completed_date TEXT,
    created_at TEXT NOT NULL DEFAULT (date('now'))
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER REFERENCES records(id),
    dsar_id INTEGER REFERENCES dsars(id),
    title TEXT NOT NULL,
    owner TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open','in_progress','done','cancelled')),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK (priority IN ('low','medium','high','critical')),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (date('now')),
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def get_db(path=None):
    conn = sqlite3.connect(path or DEFAULT_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()


def audit(conn, action, detail="", actor=""):
    conn.execute(
        "INSERT INTO audit_log (action, detail, actor) VALUES (?,?,?)",
        (action, detail, actor))
    conn.commit()


def recent_audit(conn, limit=10):
    return conn.execute(
        "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def parse_date(value):
    """Parse YYYY-MM-DD -> datetime.date, or None for empty. Raises ValueError."""
    from datetime import date
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())
