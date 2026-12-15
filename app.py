#!/usr/bin/env python3
"""Flask web UI for the Data Privacy Management Platform — port 3131.

Pages: Dashboard · Records · Record detail · DSARs · Tasks · Reports.
Records only data you enter yourself. NOT legal advice.
"""
from datetime import date

from flask import (Flask, Response, abort, redirect, render_template,
                   request, url_for)

import db as dbmod
import demo_data
import dsar as dsarmod
import records as recmod
import reports as rep
import risk as riskmod
import tasks as taskmod

app = Flask(__name__)


def conn():
    return dbmod.get_db()


def today():
    return date.today().isoformat()


@app.route("/")
def dashboard():
    with conn() as c:
        stats = rep.dashboard_stats(c, today())
        audit = dbmod.recent_audit(c, 10)
        overdue = dsarmod.overdue_dsars(c, today())
    return render_template("dashboard.html", stats=stats, audit=audit,
                           overdue_dsars=overdue, today=today())


@app.route("/demo", methods=["POST"])
def load_demo():
    with conn() as c:
        demo_data.load_demo(c, today())
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------- records
@app.route("/records", methods=["GET", "POST"])
def record_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            f = request.form
            try:
                recmod.add_record(
                    c, f.get("name", ""), system=f.get("system", ""),
                    purpose=f.get("purpose", ""),
                    data_categories=f.get("data_categories", ""),
                    subject_types=f.get("subject_types", ""),
                    lawful_basis=f.get("lawful_basis", "unknown"),
                    retention_days=f.get("retention_days", 365) or 365,
                    owner=f.get("owner", ""), location=f.get("location", ""),
                    storage_type=f.get("storage_type", "unknown"),
                    recipients=f.get("recipients", ""),
                    sensitivity=f.get("sensitivity", "medium"),
                    volume_estimate=f.get("volume_estimate", 0) or 0,
                    encryption=f.get("encryption", "unknown"),
                    access_control=f.get("access_control", "unknown"),
                    oldest_data_date=f.get("oldest_data_date") or None,
                    last_reviewed=f.get("last_reviewed") or None)
                return redirect(url_for("record_list"))
            except (ValueError, TypeError) as exc:
                error = str(exc)
        items = recmod.list_records(
            c, search=request.args.get("q", ""),
            sensitivity=request.args.get("sensitivity", ""),
            lawful_basis=request.args.get("lawful_basis", ""),
            status=request.args.get("status", ""), today=today())
    return render_template("records.html", items=items, error=error,
                           bases=recmod.LAWFUL_BASES,
                           sensitivities=recmod.SENSITIVITIES,
                           storage_types=recmod.STORAGE_TYPES,
                           encryption=recmod.ENCRYPTION,
                           access=recmod.ACCESS, args=request.args)


@app.route("/records/<int:record_id>")
def record_detail(record_id):
    with conn() as c:
        record = recmod.get_record(c, record_id)
        if record is None:
            abort(404)
        score, level, breakdown = riskmod.score_record(record, today())
        retention = riskmod.retention_status(record, today())
        tasks = taskmod.list_tasks(c, record_id=record_id, today=today())
    return render_template("record_detail.html", record=record, score=score,
                           level=level, breakdown=breakdown,
                           retention=retention, tasks=tasks, today=today())


@app.route("/records/<int:record_id>/review", methods=["POST"])
def record_review(record_id):
    with conn() as c:
        try:
            recmod.mark_reviewed(c, record_id, today())
        except ValueError:
            abort(404)
    return redirect(url_for("record_detail", record_id=record_id))


@app.route("/records/<int:record_id>/status", methods=["POST"])
def record_status(record_id):
    with conn() as c:
        try:
            recmod.set_status(c, record_id, request.form.get("status", ""))
        except ValueError:
            abort(400)
    return redirect(url_for("record_detail", record_id=record_id))


@app.route("/records/<int:record_id>/tasks", methods=["POST"])
def record_add_task(record_id):
    with conn() as c:
        if recmod.get_record(c, record_id) is None:
            abort(404)
        try:
            taskmod.add_task(c, request.form.get("title", ""),
                             request.form.get("due_date", ""),
                             record_id=record_id,
                             owner=request.form.get("owner", ""),
                             priority=request.form.get("priority", "medium"))
        except ValueError:
            abort(400)
    return redirect(url_for("record_detail", record_id=record_id))


# ------------------------------------------------------------------ DSARs
@app.route("/dsars", methods=["GET", "POST"])
def dsar_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            f = request.form
            try:
                dsarmod.add_dsar(
                    c, f.get("reference", ""),
                    request_type=f.get("request_type", "access"),
                    subject_name=f.get("subject_name", ""),
                    received_date=f.get("received_date") or today(),
                    owner=f.get("owner", ""))
                return redirect(url_for("dsar_list"))
            except ValueError as exc:
                error = str(exc)
        items = dsarmod.list_dsars(
            c, status=request.args.get("status", ""),
            request_type=request.args.get("request_type", ""), today=today())
    return render_template("dsars.html", items=items, error=error,
                           types=dsarmod.REQUEST_TYPES,
                           statuses=dsarmod.STATUSES,
                           transitions={k: sorted(v) for k, v
                                        in dsarmod.TRANSITIONS.items()},
                           today=today(), args=request.args)


@app.route("/dsars/<int:dsar_id>/status", methods=["POST"])
def dsar_status(dsar_id):
    with conn() as c:
        try:
            dsarmod.set_status(c, dsar_id, request.form.get("status", ""),
                               today())
        except ValueError:
            abort(400)
    return redirect(url_for("dsar_list"))


# ------------------------------------------------------------------ tasks
@app.route("/tasks", methods=["GET", "POST"])
def task_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            f = request.form
            try:
                taskmod.add_task(
                    c, f.get("title", ""), f.get("due_date", ""),
                    record_id=int(f["record_id"]) if f.get("record_id") else None,
                    owner=f.get("owner", ""),
                    priority=f.get("priority", "medium"))
                return redirect(url_for("task_list"))
            except (ValueError, TypeError) as exc:
                error = str(exc)
        items = taskmod.list_tasks(c, status=request.args.get("status", ""),
                                   today=today())
        records = c.execute(
            "SELECT id, name FROM records ORDER BY name").fetchall()
    return render_template("tasks.html", items=items, error=error,
                           records=records, statuses=taskmod.STATUSES,
                           priorities=taskmod.PRIORITIES, args=request.args)


@app.route("/tasks/<int:task_id>/done", methods=["POST"])
def task_done(task_id):
    with conn() as c:
        try:
            taskmod.set_status(c, task_id, "done", today())
        except ValueError:
            abort(404)
    return redirect(request.referrer or url_for("task_list"))


@app.route("/tasks/<int:task_id>/status", methods=["POST"])
def task_status(task_id):
    with conn() as c:
        try:
            taskmod.set_status(c, task_id, request.form.get("status", ""),
                               today())
        except ValueError:
            abort(400)
    return redirect(url_for("task_list"))


# ---------------------------------------------------------------- reports
@app.route("/reports")
def reports_page():
    with conn() as c:
        stats = rep.dashboard_stats(c, today())
        audit = dbmod.recent_audit(c, 25)
    return render_template("reports.html", stats=stats, audit=audit)


@app.route("/reports/report.md")
def report_md():
    with conn() as c:
        body = rep.markdown_report(c, today())
    return Response(body, mimetype="text/markdown", headers={
        "Content-Disposition": "attachment; filename=privacy-report.md"})


@app.route("/reports/<kind>.csv")
def report_csv(kind):
    builders = {"records": rep.records_csv, "dsars": rep.dsars_csv,
                "tasks": rep.tasks_csv}
    if kind not in builders:
        abort(404)
    with conn() as c:
        body = builders[kind](c, today())
    return Response(body, mimetype="text/csv", headers={
        "Content-Disposition": f"attachment; filename={kind}.csv"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=3131)
