#!/usr/bin/env python3
"""CLI for the Data Privacy Management Platform. NOT legal advice.

Examples:
  python cli.py seed-demo
  python cli.py dashboard
  python cli.py list-records
  python cli.py list-dsars
  python cli.py overdue
  python cli.py report --out report.md
  python cli.py add-record "Customer CRM" --basis contract --retention 1095
  python cli.py add-dsar DSAR-001 --type deletion --received 2026-12-01
"""
import argparse
import sys
from datetime import date

import db as dbmod
import demo_data
import dsar as dsarmod
import records as recmod
import reports as rep
import tasks as taskmod


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=None, help="SQLite file path")
    parser.add_argument("--today", default=None,
                        help="pin today as YYYY-MM-DD (deterministic runs)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed-demo", help="load invented DEMO data")
    sub.add_parser("dashboard", help="summary numbers")
    sub.add_parser("summary", help="alias for dashboard")

    p = sub.add_parser("list-records", help="records by risk score")
    p.add_argument("--search", default="")
    p.add_argument("--sensitivity", default="")

    p = sub.add_parser("list-dsars", help="data subject requests")
    p.add_argument("--status", default="")

    sub.add_parser("overdue", help="overdue DSARs and tasks")

    p = sub.add_parser("report", help="Markdown or CSV report")
    p.add_argument("--out", default=None)
    p.add_argument("--format", choices=("md", "csv"), default="md")
    p.add_argument("--kind", choices=("records", "dsars", "tasks"),
                   default="records", help="CSV kind")

    p = sub.add_parser("add-record", help="add a record of processing")
    p.add_argument("name")
    p.add_argument("--system", default="")
    p.add_argument("--purpose", default="")
    p.add_argument("--categories", default="")
    p.add_argument("--subjects", default="")
    p.add_argument("--basis", default="unknown", choices=recmod.LAWFUL_BASES)
    p.add_argument("--retention", type=int, default=365)
    p.add_argument("--owner", default="")
    p.add_argument("--location", default="")
    p.add_argument("--storage", default="unknown",
                   choices=recmod.STORAGE_TYPES)
    p.add_argument("--sensitivity", default="medium",
                   choices=recmod.SENSITIVITIES)
    p.add_argument("--volume", type=int, default=0)
    p.add_argument("--encryption", default="unknown",
                   choices=recmod.ENCRYPTION)
    p.add_argument("--access", default="unknown", choices=recmod.ACCESS)
    p.add_argument("--oldest", default=None, help="oldest data date")
    p.add_argument("--reviewed", default=None, help="last reviewed date")

    p = sub.add_parser("add-dsar", help="add a data subject request")
    p.add_argument("reference")
    p.add_argument("--type", default="access", choices=dsarmod.REQUEST_TYPES)
    p.add_argument("--subject", default="")
    p.add_argument("--received", default=None)
    p.add_argument("--owner", default="")

    p = sub.add_parser("dsar-status", help="move a DSAR in its workflow")
    p.add_argument("dsar_id", type=int)
    p.add_argument("status", choices=dsarmod.STATUSES)

    p = sub.add_parser("add-task", help="add a remediation task")
    p.add_argument("title")
    p.add_argument("due_date")
    p.add_argument("--record", default=None, help="record name to link")
    p.add_argument("--owner", default="")
    p.add_argument("--priority", default="medium",
                   choices=taskmod.PRIORITIES)

    p = sub.add_parser("done-task", help="mark a task done")
    p.add_argument("task_id", type=int)

    args = parser.parse_args(argv)
    today = args.today or date.today().isoformat()
    try:
        dbmod.parse_date(today)
    except ValueError:
        print(f"error: --today must be YYYY-MM-DD, got {today!r}",
              file=sys.stderr)
        return 2

    conn = dbmod.get_db(args.db)
    try:
        return run(args, conn, today)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


def run(args, conn, today):
    cmd = args.command
    if cmd == "seed-demo":
        result = demo_data.load_demo(conn, today)
        if result["already_loaded"]:
            print("DEMO data already loaded — nothing added.")
        else:
            print(f"DEMO loaded: {result['records']} records, "
                  f"{result['dsars']} DSARs, {result['tasks']} tasks "
                  f"(all invented).")
    elif cmd in ("dashboard", "summary"):
        s = rep.dashboard_stats(conn, today)
        print(f"Records: {s['active_records']} active "
              f"({s['archived_records']} archived)")
        print(f"Organisation privacy risk: {s['org_score']}/100 "
              f"({s['org_level']}), average record {s['avg_score']}")
        print(f"High-risk records: {s['high_risk']} · past retention: "
              f"{s['past_retention']} · no lawful basis: "
              f"{s['no_lawful_basis']}")
        print(f"DSARs: {s['open_dsars']} open, {s['overdue_dsars']} overdue")
        print(f"Tasks: {s['open_tasks']} open, {s['overdue_tasks']} overdue")
    elif cmd == "list-records":
        for item in recmod.list_records(conn, search=args.search,
                                        sensitivity=args.sensitivity,
                                        today=today):
            r = item["record"]
            print(f"[{item['score']:3d} {item['level']:8s}] {r['name']} "
                  f"({r['lawful_basis']}, retention "
                  f"{item['retention']['state']}, owner "
                  f"{r['owner'] or '—'})")
    elif cmd == "list-dsars":
        for a in dsarmod.list_dsars(conn, status=args.status, today=today):
            d = a["dsar"]
            left = "—" if a["days_left"] is None else f"{a['days_left']}d left"
            flag = " OVERDUE" if a["overdue"] else ""
            print(f"{d['reference']} {d['request_type']:12s} "
                  f"due {d['due_date']} {d['status']:22s} {left}{flag}")
    elif cmd == "overdue":
        dsars = dsarmod.overdue_dsars(conn, today)
        tasks = taskmod.overdue_tasks(conn, today)
        print(f"Overdue DSARs: {len(dsars)}")
        for a in dsars:
            print(f"  {a['dsar']['reference']} due {a['dsar']['due_date']} "
                  f"({-a['days_left']} days overdue)")
        print(f"Overdue tasks: {len(tasks)}")
        for a in tasks:
            print(f"  #{a['task']['id']} {a['task']['title']} "
                  f"due {a['task']['due_date']}")
    elif cmd == "report":
        if args.format == "csv":
            body = {"records": rep.records_csv, "dsars": rep.dsars_csv,
                    "tasks": rep.tasks_csv}[args.kind](conn, today)
        else:
            body = rep.markdown_report(conn, today)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(body)
            print(f"Wrote {args.out} ({len(body)} bytes)")
        else:
            print(body)
    elif cmd == "add-record":
        rid = recmod.add_record(
            conn, args.name, system=args.system, purpose=args.purpose,
            data_categories=args.categories, subject_types=args.subjects,
            lawful_basis=args.basis, retention_days=args.retention,
            owner=args.owner, location=args.location,
            storage_type=args.storage, sensitivity=args.sensitivity,
            volume_estimate=args.volume, encryption=args.encryption,
            access_control=args.access, oldest_data_date=args.oldest,
            last_reviewed=args.reviewed)
        print(f"Record added: #{rid} {args.name}")
    elif cmd == "add-dsar":
        did = dsarmod.add_dsar(conn, args.reference, request_type=args.type,
                               subject_name=args.subject,
                               received_date=args.received or today,
                               owner=args.owner)
        dsar = dsarmod.get_dsar(conn, did)
        print(f"DSAR added: #{did} {args.reference} due {dsar['due_date']}")
    elif cmd == "dsar-status":
        print(f"DSAR #{args.dsar_id} -> "
              f"{dsarmod.set_status(conn, args.dsar_id, args.status, today)}")
    elif cmd == "add-task":
        record_id = None
        if args.record:
            record = recmod.get_by_name(conn, args.record)
            if record is None:
                raise ValueError(f"record '{args.record}' not found")
            record_id = record["id"]
        tid = taskmod.add_task(conn, args.title, args.due_date,
                               record_id=record_id, owner=args.owner,
                               priority=args.priority)
        print(f"Task added: #{tid} {args.title}")
    elif cmd == "done-task":
        taskmod.set_status(conn, args.task_id, "done", today)
        print(f"Task #{args.task_id} done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
