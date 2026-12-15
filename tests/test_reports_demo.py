"""Demo seed, dashboard metrics and report tests."""
import demo_data
import reports as rep
from conftest import TODAY


def test_demo_seed_counts(demo_conn):
    assert demo_conn.execute(
        "SELECT COUNT(*) c FROM records").fetchone()["c"] == 12
    assert demo_conn.execute(
        "SELECT COUNT(*) c FROM dsars").fetchone()["c"] == 7
    assert demo_conn.execute(
        "SELECT COUNT(*) c FROM tasks").fetchone()["c"] == 8


def test_demo_seed_idempotent(demo_conn):
    again = demo_data.load_demo(demo_conn, TODAY)
    assert again["already_loaded"] is True
    assert demo_conn.execute(
        "SELECT COUNT(*) c FROM records").fetchone()["c"] == 12


def test_demo_everything_labelled_demo(demo_conn):
    names = [r["name"] for r in
             demo_conn.execute("SELECT name FROM records")]
    assert all(n.startswith("DEMO") for n in names)
    subjects = [r["subject_name"] for r in
                demo_conn.execute("SELECT subject_name FROM dsars")]
    assert all(s.startswith("DEMO") for s in subjects)


def test_demo_dashboard_metrics(demo_conn):
    s = rep.dashboard_stats(demo_conn, TODAY)
    assert s["active_records"] == 11 and s["archived_records"] == 1
    assert s["org_score"] == 73 and s["org_level"] == "high"
    assert s["avg_score"] == 57.5
    assert s["high_risk"] == 5
    assert s["past_retention"] == 4
    assert s["retention_due_soon"] == 1
    assert s["no_lawful_basis"] == 1
    assert s["open_dsars"] == 6 and s["overdue_dsars"] == 2
    assert s["completed_dsars"] == 1
    assert s["open_tasks"] == 8 and s["overdue_tasks"] == 3
    assert s["top_risks"][0][0]["name"] == "DEMO Old marketing spreadsheet"
    assert s["top_risks"][0][1] == 100


def test_empty_dashboard(conn):
    s = rep.dashboard_stats(conn, TODAY)
    assert s["total_records"] == 0 and s["org_score"] == 0
    assert s["levels"] == {"critical": 0, "high": 0, "medium": 0, "low": 0}


def test_markdown_report_contents(demo_conn):
    md = rep.markdown_report(demo_conn, TODAY)
    assert "Not legal advice" in md
    assert "73/100" in md
    assert "DEMO Old marketing spreadsheet" in md
    assert "DEMO-DSAR-001" in md and "OVERDUE" in md
    assert "BY: KADIM Mohamed" in md


def test_records_csv(demo_conn):
    body = rep.records_csv(demo_conn, TODAY)
    lines = body.strip().splitlines()
    assert lines[0].startswith("name,system,purpose")
    assert len(lines) == 13  # header + 12 records
    assert "past_retention" in body


def test_dsars_csv(demo_conn):
    body = rep.dsars_csv(demo_conn, TODAY)
    lines = body.strip().splitlines()
    assert lines[0].startswith("reference,request_type")
    assert len(lines) == 8
    assert body.count(",yes,") == 2  # two overdue


def test_tasks_csv(demo_conn):
    body = rep.tasks_csv(demo_conn, TODAY)
    lines = body.strip().splitlines()
    assert lines[0].startswith("id,title,record")
    assert len(lines) == 9
    assert body.count(",yes,") == 3  # three overdue


def test_demo_audit_history(demo_conn):
    actions = [r["action"] for r in demo_conn.execute(
        "SELECT action FROM audit_log")]
    assert "demo_loaded" in actions
    assert "record_added" in actions and "dsar_added" in actions
