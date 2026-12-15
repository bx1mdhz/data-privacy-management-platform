"""Flask routes (test_client) and CLI tests."""
import pytest

import app as appmod
import cli
import db as dbmod


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / "web.db")
    monkeypatch.setattr(dbmod, "DEFAULT_DB", db_path)
    appmod.app.config["TESTING"] = True
    with appmod.app.test_client() as c:
        yield c


def test_dashboard_empty_then_demo(client):
    page = client.get("/")
    assert page.status_code == 200
    assert b"Not legal advice" in page.data
    assert b"No data yet" in page.data
    assert client.post("/demo").status_code == 302
    page = client.get("/")
    assert b"DEMO Old marketing spreadsheet" in page.data
    assert b"Overdue data subject requests" in page.data


def test_records_page_and_add_record(client):
    client.post("/demo")
    page = client.get("/records")
    assert page.status_code == 200 and b"DEMO Customer CRM" in page.data
    resp = client.post("/records", data={
        "name": "New register", "lawful_basis": "consent",
        "retention_days": "180", "sensitivity": "medium"})
    assert resp.status_code == 302
    assert b"New register" in client.get("/records").data
    # duplicate name shows an error, not a crash
    resp = client.post("/records", data={"name": "New register"})
    assert resp.status_code == 200 and b"already exists" in resp.data


def test_record_detail_review_archive_task(client):
    client.post("/demo")
    page = client.get("/records/1")
    assert page.status_code == 200 and b"Why this score?" in page.data
    assert client.post("/records/1/review").status_code == 302
    assert client.post("/records/1/status",
                       data={"status": "archived"}).status_code == 302
    assert b"archived" in client.get("/records/1").data
    assert client.post("/records/1/tasks", data={
        "title": "Web task", "due_date": "2026-12-31"}).status_code == 302
    assert b"Web task" in client.get("/records/1").data
    assert client.get("/records/9999").status_code == 404


def test_dsars_page_add_and_workflow(client):
    client.post("/demo")
    page = client.get("/dsars")
    assert page.status_code == 200 and b"DEMO-DSAR-001" in page.data
    assert b"OVERDUE" in page.data
    resp = client.post("/dsars", data={
        "reference": "DSAR-WEB-1", "request_type": "access",
        "received_date": "2026-12-01"})
    assert resp.status_code == 302
    assert b"DSAR-WEB-1" in client.get("/dsars").data
    # illegal jump received -> completed is a 400
    with dbmod.get_db(dbmod.DEFAULT_DB) as c:
        did = c.execute("SELECT id FROM dsars WHERE reference='DSAR-WEB-1'"
                        ).fetchone()["id"]
    assert client.post(f"/dsars/{did}/status",
                       data={"status": "completed"}).status_code == 400
    assert client.post(f"/dsars/{did}/status",
                       data={"status": "in_progress"}).status_code == 302


def test_tasks_page_add_and_done(client):
    client.post("/demo")
    page = client.get("/tasks")
    assert page.status_code == 200 and b"OVERDUE" in page.data
    assert client.post("/tasks", data={
        "title": "Web-only task", "due_date": "2026-12-31"}
        ).status_code == 302
    assert b"Web-only task" in client.get("/tasks").data
    assert client.post("/tasks/1/done").status_code == 302
    with dbmod.get_db(dbmod.DEFAULT_DB) as c:
        status = c.execute("SELECT status FROM tasks WHERE id=1"
                           ).fetchone()["status"]
    assert status == "done"


def test_reports_page_and_downloads(client):
    client.post("/demo")
    page = client.get("/reports")
    assert page.status_code == 200 and b"Audit log" in page.data
    md = client.get("/reports/report.md")
    assert md.status_code == 200 and b"Not legal advice" in md.data
    for kind in ("records", "dsars", "tasks"):
        resp = client.get(f"/reports/{kind}.csv")
        assert resp.status_code == 200
        assert resp.mimetype == "text/csv"
    assert client.get("/reports/nope.csv").status_code == 404


# ---------------------------------------------------------------------- CLI
def run_cli(db_path, *argv):
    return cli.main(["--db", str(db_path), "--today", "2026-12-15", *argv])


def test_cli_seed_dashboard_overdue(tmp_path, capsys):
    db = tmp_path / "cli.db"
    assert run_cli(db, "seed-demo") == 0
    assert "12 records" in capsys.readouterr().out
    assert run_cli(db, "seed-demo") == 0
    assert "already loaded" in capsys.readouterr().out
    assert run_cli(db, "dashboard") == 0
    out = capsys.readouterr().out
    assert "73/100" in out and "2 overdue" in out
    assert run_cli(db, "overdue") == 0
    out = capsys.readouterr().out
    assert "DEMO-DSAR-001" in out and "Overdue tasks: 3" in out


def test_cli_list_and_report(tmp_path, capsys):
    db = tmp_path / "cli.db"
    run_cli(db, "seed-demo")
    capsys.readouterr()
    assert run_cli(db, "list-records") == 0
    assert "DEMO Old marketing spreadsheet" in capsys.readouterr().out
    assert run_cli(db, "list-dsars") == 0
    assert "OVERDUE" in capsys.readouterr().out
    out_file = tmp_path / "report.md"
    assert run_cli(db, "report", "--out", str(out_file)) == 0
    assert "Not legal advice" in out_file.read_text(encoding="utf-8")
    csv_file = tmp_path / "dsars.csv"
    assert run_cli(db, "report", "--format", "csv", "--kind", "dsars",
                   "--out", str(csv_file)) == 0
    assert csv_file.read_text(encoding="utf-8").startswith("reference,")


def test_cli_add_record_dsar_task(tmp_path, capsys):
    db = tmp_path / "cli.db"
    assert run_cli(db, "add-record", "CLI CRM", "--basis", "contract",
                   "--retention", "730", "--owner", "Sales") == 0
    assert "Record added" in capsys.readouterr().out
    assert run_cli(db, "add-dsar", "DSAR-CLI", "--type", "deletion",
                   "--received", "2026-12-01") == 0
    assert "due 2026-12-31" in capsys.readouterr().out
    assert run_cli(db, "add-task", "CLI task", "2026-12-20",
                   "--record", "CLI CRM") == 0
    assert run_cli(db, "done-task", "1") == 0
    assert run_cli(db, "dsar-status", "1", "in_progress") == 0
    # illegal transition -> exit 1 with error
    assert run_cli(db, "dsar-status", "1", "received") == 1


def test_cli_bad_today(tmp_path, capsys):
    assert cli.main(["--db", str(tmp_path / "x.db"), "--today", "15-12-2026",
                     "dashboard"]) == 2
