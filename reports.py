#!/usr/bin/env python3
"""Dashboard metrics + Markdown / CSV reports."""
import csv
import io
from collections import Counter
from datetime import date

import db as dbmod
import dsar as dsarmod
import records as recmod
import risk as riskmod
import tasks as taskmod


def _today(today):
    return dbmod.parse_date(today) if today else date.today()


def dashboard_stats(conn, today=None):
    today = _today(today)
    all_records = conn.execute("SELECT * FROM records").fetchall()
    active = [r for r in all_records if r["status"] == "active"]
    scored = [(r, *riskmod.score_record(r, today)[:2]) for r in active]
    levels = Counter(level for _, _, level in scored)
    retention = Counter(riskmod.retention_status(r, today)["state"]
                        for r in active)
    dsars = dsarmod.list_dsars(conn, today=today)
    open_dsars = [a for a in dsars if dsarmod.is_open(a["dsar"])]
    overdue_dsars = [a for a in dsars if a["overdue"]]
    task_list = taskmod.list_tasks(conn, today=today)
    open_tasks = [a for a in task_list
                  if a["task"]["status"] in taskmod.OPEN_STATUSES]
    overdue_tasks = [a for a in task_list if a["overdue"]]
    org_score, org_level = riskmod.org_risk(
        all_records, len(overdue_dsars), len(overdue_tasks), today)
    avg = round(sum(s for _, s, _ in scored) / len(scored), 1) if scored else 0
    return {
        "today": today.isoformat(),
        "total_records": len(all_records),
        "active_records": len(active),
        "archived_records": len(all_records) - len(active),
        "avg_score": avg,
        "org_score": org_score,
        "org_level": org_level,
        "levels": {k: levels.get(k, 0)
                   for k in ("critical", "high", "medium", "low")},
        "high_risk": sum(1 for _, s, _ in scored if s >= 60),
        "no_lawful_basis": sum(1 for r in active
                               if r["lawful_basis"] == "unknown"),
        "no_owner": sum(1 for r in active if not (r["owner"] or "").strip()),
        "unencrypted": sum(1 for r in active
                           if r["encryption"] in ("disabled", "unknown")),
        "past_retention": retention.get("past_retention", 0),
        "retention_due_soon": retention.get("due_soon", 0),
        "retention_unknown": retention.get("unknown", 0),
        "by_lawful_basis": dict(Counter(r["lawful_basis"] for r in active)),
        "by_sensitivity": dict(Counter(r["sensitivity"] for r in active)),
        "by_storage": dict(Counter(r["storage_type"] for r in active)),
        "total_dsars": len(dsars),
        "open_dsars": len(open_dsars),
        "overdue_dsars": len(overdue_dsars),
        "dsars_due_soon": sum(1 for a in dsars if a["due_soon"]),
        "completed_dsars": sum(1 for a in dsars
                               if a["dsar"]["status"] == "completed"),
        "total_tasks": len(task_list),
        "open_tasks": len(open_tasks),
        "overdue_tasks": len(overdue_tasks),
        "top_risks": sorted(scored, key=lambda x: -x[1])[:5],
    }


def markdown_report(conn, today=None):
    today = _today(today)
    s = dashboard_stats(conn, today)
    lines = [
        "# Data Privacy Management Report",
        "",
        f"Generated: {today.isoformat()}",
        "",
        "> ⚠️ Not legal advice. This report summarises data you entered "
        "yourself; it does not certify compliance with any law.",
        "",
        "## Organisation summary",
        "",
        f"- Records of processing: {s['active_records']} active "
        f"({s['archived_records']} archived)",
        f"- Organisation privacy risk score: **{s['org_score']}/100 "
        f"({s['org_level']})** (average record score {s['avg_score']})",
        f"- High-risk records (score ≥ 60): {s['high_risk']}",
        f"- Past retention: {s['past_retention']} · retention expiry "
        f"within 30 days: {s['retention_due_soon']} · retention "
        f"uncheckable: {s['retention_unknown']}",
        f"- No lawful basis recorded: {s['no_lawful_basis']} · no owner: "
        f"{s['no_owner']} · encryption disabled/unknown: {s['unencrypted']}",
        f"- DSARs: {s['open_dsars']} open, **{s['overdue_dsars']} overdue**, "
        f"{s['completed_dsars']} completed",
        f"- Remediation tasks: {s['open_tasks']} open, "
        f"**{s['overdue_tasks']} overdue**",
        "",
        "## Records of processing (by risk score)",
        "",
        "| Record | System | Lawful basis | Retention (days) | Retention state | Score | Level | Owner |",
        "|---|---|---|---:|---|---:|---|---|",
    ]
    for item in recmod.list_records(conn, today=today):
        r = item["record"]
        lines.append(
            f"| {r['name']} | {r['system']} | {r['lawful_basis']} | "
            f"{r['retention_days']} | {item['retention']['state']} | "
            f"{item['score']} | {item['level']} | {r['owner'] or '—'} |")
    lines += ["", "## Data subject requests", "",
              "| Reference | Type | Received | Due | Status | Days left |",
              "|---|---|---|---|---|---:|"]
    for a in dsarmod.list_dsars(conn, today=today):
        d = a["dsar"]
        left = "—" if a["days_left"] is None else str(a["days_left"])
        flag = " ⚠️ OVERDUE" if a["overdue"] else ""
        lines.append(f"| {d['reference']} | {d['request_type']} | "
                     f"{d['received_date']} | {d['due_date']} | "
                     f"{d['status']}{flag} | {left} |")
    lines += ["", "## Remediation tasks", "",
              "| Task | Linked record | Owner | Due | Priority | Status |",
              "|---|---|---|---|---|---|"]
    for a in taskmod.list_tasks(conn, today=today):
        t = a["task"]
        flag = " ⚠️ OVERDUE" if a["overdue"] else ""
        lines.append(f"| {t['title']} | {t['record_name'] or '—'} | "
                     f"{t['owner'] or '—'} | {t['due_date']} | "
                     f"{t['priority']} | {t['status']}{flag} |")
    lines += ["", "BY: KADIM Mohamed", ""]
    return "\n".join(lines)


def _csv(rows, header):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def records_csv(conn, today=None):
    rows = []
    for item in recmod.list_records(conn, today=today):
        r = item["record"]
        rows.append([r["name"], r["system"], r["purpose"],
                     r["data_categories"], r["subject_types"],
                     r["lawful_basis"], r["retention_days"],
                     item["retention"]["state"],
                     item["retention"]["expiry"] or "", r["owner"],
                     r["location"], r["storage_type"], r["recipients"],
                     r["sensitivity"], r["volume_estimate"], r["encryption"],
                     r["access_control"], r["oldest_data_date"] or "",
                     r["last_reviewed"] or "", r["status"],
                     item["score"], item["level"]])
    return _csv(rows, ["name", "system", "purpose", "data_categories",
                       "subject_types", "lawful_basis", "retention_days",
                       "retention_state", "retention_expiry", "owner",
                       "location", "storage_type", "recipients",
                       "sensitivity", "volume_estimate", "encryption",
                       "access_control", "oldest_data_date", "last_reviewed",
                       "status", "risk_score", "risk_level"])


def dsars_csv(conn, today=None):
    rows = []
    for a in dsarmod.list_dsars(conn, today=today):
        d = a["dsar"]
        rows.append([d["reference"], d["request_type"], d["subject_name"],
                     d["received_date"], d["due_date"], d["status"],
                     "" if a["days_left"] is None else a["days_left"],
                     "yes" if a["overdue"] else "no", d["owner"],
                     d["completed_date"] or ""])
    return _csv(rows, ["reference", "request_type", "subject_name",
                       "received_date", "due_date", "status", "days_left",
                       "overdue", "owner", "completed_date"])


def tasks_csv(conn, today=None):
    rows = []
    for a in taskmod.list_tasks(conn, today=today):
        t = a["task"]
        rows.append([t["id"], t["title"], t["record_name"] or "",
                     t["dsar_reference"] or "", t["owner"], t["due_date"],
                     t["priority"], t["status"],
                     "yes" if a["overdue"] else "no",
                     t["completed_at"] or ""])
    return _csv(rows, ["id", "title", "record", "dsar", "owner", "due_date",
                       "priority", "status", "overdue", "completed_at"])
