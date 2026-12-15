#!/usr/bin/env python3
"""Invented DEMO dataset — fictional SME "Atlas IT Services", Agadir.

12 records of processing, 7 DSARs (incl. 2 overdue) and 8 tasks,
with deliberate problems to find. All names/people are invented and
labelled DEMO. Dates are relative to the seed date so the demo
always shows the same overdue/due-soon pattern.
"""
from datetime import date, timedelta

import db as dbmod
import dsar as dsarmod
import records as recmod
import tasks as taskmod


def _d(base, offset):
    return (base + timedelta(days=offset)).isoformat()


# name, system, purpose, categories, subjects, basis, retention, owner,
# location, storage, recipients, sensitivity, volume, encryption, access,
# oldest_offset, reviewed_offset
RECORDS = [
    ("DEMO Customer CRM", "CRM cloud", "Sales and support",
     "name, email, phone, purchase history", "customers", "contract", 1095,
     "Sales lead", "Cloud EU", "cloud", "CRM provider", "medium", 4200,
     "enabled", "strong", -400, -60),
    ("DEMO Employee HR files", "HR drive", "Employment contracts and payroll",
     "name, national ID, salary, bank details, health certificates",
     "employees", "legal_obligation", 1825, "HR", "Agadir HQ server",
     "internal", "Accountant", "critical", 48, "partial", "basic",
     -900, -400),
    ("DEMO Website contact form", "Website", "Reply to enquiries",
     "name, email, message", "visitors", "consent", 365, "Marketing",
     "Web host", "third_party", "Web host", "low", 800, "enabled", "basic",
     -500, -200),  # past retention
    ("DEMO CCTV recordings", "NVR", "Premises security",
     "video images, location tracking", "visitors, employees",
     "legitimate_interests", 30, "Office manager", "Agadir HQ NVR",
     "internal", "None", "high", 2000, "disabled", "basic", -45, -20),
    ("DEMO Newsletter list", "Mailing tool", "Marketing emails",
     "email, name", "subscribers", "consent", 730, "", "Mailing provider",
     "third_party", "Mailing provider", "low", 6500, "enabled", "basic",
     -300, None),
    ("DEMO Support tickets", "Helpdesk", "Customer support",
     "name, email, ticket text, attachments", "customers", "contract", 730,
     "Support lead", "Cloud EU", "cloud", "Helpdesk provider", "medium",
     3100, "enabled", "strong", -650, -90),
    ("DEMO Job applications", "Email inbox", "Recruitment",
     "CV, name, phone, education", "candidates", "consent", 180, "HR",
     "Shared mailbox", "cloud", "Hiring managers", "high", 350,
     "unknown", "basic", -260, -300),  # past retention
    ("DEMO Paper delivery notes", "Filing cabinet", "Proof of delivery",
     "name, address, signature", "customers", "contract", 1095, "",
     "Guelmim branch", "paper", "Delivery drivers", "medium", 1500,
     "disabled", "none", -800, None),
    ("DEMO Old marketing spreadsheet", "Laptop", "Old campaign (unknown)",
     "name, phone, email", "leads", "unknown", 730, "", "Old laptop",
     "internal", "Unknown", "high", 12000, "disabled", "none",
     -2000, None),  # worst record: no basis/owner, past retention
    ("DEMO Accounting invoices", "Accounting app", "Tax and accounting",
     "name, address, financial amounts", "customers, suppliers",
     "legal_obligation", 3650, "Accountant", "Cloud MA", "cloud",
     "Tax authority, accountant", "high", 900, "enabled", "strong",
     -1000, -30),
    ("DEMO Visitor sign-in book", "Reception desk", "Building access log",
     "name, company, visit time", "visitors", "legitimate_interests", 90,
     "Reception", "Agadir HQ", "paper", "None", "low", 600, "disabled",
     "basic", -70, -15),  # retention expiry due soon
    ("DEMO Archived 2019 survey", "Archive drive", "Old satisfaction survey",
     "email, opinions", "customers", "consent", 365, "Marketing",
     "Archive", "internal", "None", "low", 400, "enabled", "strong",
     -1500, -700),  # archived after seeding -> score 0
]

# reference, type, subject, received_offset, owner
DSARS = [
    ("DEMO-DSAR-001", "access", "DEMO Person A", -45, "HR"),       # overdue
    ("DEMO-DSAR-002", "deletion", "DEMO Person B", -38, "Support"),  # overdue
    ("DEMO-DSAR-003", "correction", "DEMO Person C", -10, "Sales"),
    ("DEMO-DSAR-004", "access", "DEMO Person D", -25, "HR"),       # due soon
    ("DEMO-DSAR-005", "deletion", "DEMO Person E", -60, "Support"),  # completed
    ("DEMO-DSAR-006", "portability", "DEMO Person F", -5, "IT"),
    ("DEMO-DSAR-007", "objection", "DEMO Person G", -3, "Marketing"),
]

# title, record_name or None, owner, due_offset, priority
TASKS = [
    ("Delete past-retention contact-form enquiries",
     "DEMO Website contact form", "Marketing", -6, "high"),       # overdue
    ("Decide lawful basis or delete old marketing spreadsheet",
     "DEMO Old marketing spreadsheet", "Owner", -2, "critical"),   # overdue
    ("Encrypt HR drive and restrict access", "DEMO Employee HR files",
     "IT", 12, "high"),
    ("Shorten CCTV auto-delete to retention period",
     "DEMO CCTV recordings", "Office manager", 5, "medium"),
    ("Assign an owner to the newsletter list", "DEMO Newsletter list",
     "Marketing", 9, "medium"),
    ("Answer overdue DSAR DEMO-DSAR-001", None, "HR", 2, "critical"),
    ("Review all records not reviewed in 6+ months", None, "Owner", 20,
     "medium"),
    ("Lock paper delivery notes cabinet", "DEMO Paper delivery notes",
     "Guelmim branch", -1, "high"),                                # overdue
]


def load_demo(conn, today=None):
    """Seed DEMO data. Idempotent: returns counts, skips if present."""
    base = dbmod.parse_date(today) if today else date.today()
    if recmod.get_by_name(conn, RECORDS[0][0]) is not None:
        return {"records": 0, "dsars": 0, "tasks": 0, "already_loaded": True}
    ids = {}
    for (name, system, purpose, cats, subjects, basis, retention, owner,
         location, storage, recipients, sensitivity, volume, encryption,
         access, oldest_off, reviewed_off) in RECORDS:
        ids[name] = recmod.add_record(
            conn, name, system=system, purpose=purpose, data_categories=cats,
            subject_types=subjects, lawful_basis=basis,
            retention_days=retention, owner=owner, location=location,
            storage_type=storage, recipients=recipients,
            sensitivity=sensitivity, volume_estimate=volume,
            encryption=encryption, access_control=access,
            oldest_data_date=_d(base, oldest_off),
            last_reviewed=_d(base, reviewed_off) if reviewed_off is not None
            else None,
            notes="DEMO data — invented.")
    recmod.set_status(conn, ids["DEMO Archived 2019 survey"], "archived")

    dsar_ids = {}
    for reference, rtype, subject, received_off, owner in DSARS:
        dsar_ids[reference] = dsarmod.add_dsar(
            conn, reference, request_type=rtype, subject_name=subject,
            received_date=_d(base, received_off), owner=owner,
            notes="DEMO data — invented person.")
    # Workflow states: 001 in progress (overdue), 002 awaiting verification
    # (overdue), 004 in progress (due soon), 005 completed.
    dsarmod.set_status(conn, dsar_ids["DEMO-DSAR-001"], "in_progress", base)
    dsarmod.set_status(conn, dsar_ids["DEMO-DSAR-002"],
                       "awaiting_verification", base)
    dsarmod.set_status(conn, dsar_ids["DEMO-DSAR-004"], "in_progress", base)
    dsarmod.set_status(conn, dsar_ids["DEMO-DSAR-005"], "in_progress", base)
    dsarmod.set_status(conn, dsar_ids["DEMO-DSAR-005"], "completed",
                       _d(base, -40))

    for title, record_name, owner, due_off, priority in TASKS:
        taskmod.add_task(
            conn, title, _d(base, due_off),
            record_id=ids.get(record_name) if record_name else None,
            dsar_id=(dsar_ids["DEMO-DSAR-001"]
                     if "DEMO-DSAR-001" in title else None),
            owner=owner, priority=priority, notes="DEMO data — invented.")
    dbmod.audit(conn, "demo_loaded",
                f"{len(RECORDS)} records, {len(DSARS)} DSARs, {len(TASKS)} tasks")
    return {"records": len(RECORDS), "dsars": len(DSARS),
            "tasks": len(TASKS), "already_loaded": False}
