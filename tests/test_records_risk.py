"""Records, retention and risk-scoring tests (deterministic dates)."""
from datetime import date, timedelta

import pytest

import records as recmod
import risk as riskmod
from conftest import TODAY


def add(conn, name="Rec", **kw):
    defaults = dict(lawful_basis="contract", retention_days=365,
                    owner="Owner", storage_type="internal",
                    sensitivity="low", encryption="enabled",
                    access_control="strong",
                    oldest_data_date="2026-12-01",
                    last_reviewed="2026-12-01")
    defaults.update(kw)
    return recmod.add_record(conn, name, **defaults)


# ------------------------------------------------------------------ records
def test_add_and_get_record(conn):
    rid = add(conn, "CRM", system="Cloud CRM")
    rec = recmod.get_record(conn, rid)
    assert rec["name"] == "CRM" and rec["system"] == "Cloud CRM"
    assert rec["status"] == "active"


def test_record_name_required(conn):
    with pytest.raises(ValueError):
        add(conn, "  ")


def test_duplicate_record_name_rejected(conn):
    add(conn, "CRM")
    with pytest.raises(ValueError, match="already exists"):
        add(conn, "CRM")


@pytest.mark.parametrize("field,value", [
    ("lawful_basis", "because"), ("sensitivity", "extreme"),
    ("storage_type", "moon"), ("encryption", "maybe"),
    ("access_control", "open"),
])
def test_invalid_enum_fields_rejected(conn, field, value):
    with pytest.raises(ValueError):
        add(conn, **{field: value})


def test_retention_must_be_positive(conn):
    with pytest.raises(ValueError):
        add(conn, retention_days=0)
    with pytest.raises(ValueError):
        add(conn, retention_days=-5)


def test_negative_volume_rejected(conn):
    with pytest.raises(ValueError):
        add(conn, volume_estimate=-1)


def test_malformed_dates_rejected(conn):
    with pytest.raises(ValueError):
        add(conn, oldest_data_date="15/12/2026")
    with pytest.raises(ValueError):
        add(conn, last_reviewed="not-a-date")


def test_list_records_search_and_filters(conn):
    add(conn, "Customer CRM", sensitivity="medium")
    add(conn, "HR files", sensitivity="critical",
        lawful_basis="legal_obligation")
    assert len(recmod.list_records(conn, today=TODAY)) == 2
    assert [i["record"]["name"] for i in
            recmod.list_records(conn, search="crm", today=TODAY)] == \
        ["Customer CRM"]
    assert len(recmod.list_records(conn, sensitivity="critical",
                                   today=TODAY)) == 1
    assert len(recmod.list_records(conn, lawful_basis="contract",
                                   today=TODAY)) == 1
    assert recmod.list_records(conn, search="zzz", today=TODAY) == []


def test_list_sorted_by_score_desc(conn):
    add(conn, "Safe", sensitivity="low")
    add(conn, "Risky", sensitivity="critical", lawful_basis="unknown",
        encryption="disabled", owner="")
    items = recmod.list_records(conn, today=TODAY)
    assert items[0]["record"]["name"] == "Risky"
    assert items[0]["score"] > items[1]["score"]


def test_archive_and_reactivate(conn):
    rid = add(conn)
    recmod.set_status(conn, rid, "archived")
    assert recmod.get_record(conn, rid)["status"] == "archived"
    assert len(recmod.list_records(conn, status="archived", today=TODAY)) == 1
    recmod.set_status(conn, rid, "active")
    assert recmod.get_record(conn, rid)["status"] == "active"


def test_set_status_invalid(conn):
    rid = add(conn)
    with pytest.raises(ValueError):
        recmod.set_status(conn, rid, "deleted")
    with pytest.raises(ValueError):
        recmod.set_status(conn, 9999, "archived")


def test_mark_reviewed(conn):
    rid = add(conn, last_reviewed=None)
    when = recmod.mark_reviewed(conn, rid, TODAY)
    assert when == "2026-12-15"
    assert recmod.get_record(conn, rid)["last_reviewed"] == "2026-12-15"


def test_audit_log_written(conn):
    add(conn, "Audited")
    rows = conn.execute("SELECT action FROM audit_log").fetchall()
    assert "record_added" in [r["action"] for r in rows]


# ---------------------------------------------------------------- retention
def test_retention_ok(conn):
    rid = add(conn, retention_days=365, oldest_data_date="2026-06-01")
    status = riskmod.retention_status(recmod.get_record(conn, rid), TODAY)
    assert status["state"] == "ok" and status["days_left"] > 30


def test_retention_past(conn):
    rid = add(conn, retention_days=30, oldest_data_date="2026-10-01")
    status = riskmod.retention_status(recmod.get_record(conn, rid), TODAY)
    assert status["state"] == "past_retention"
    assert status["expiry"] == "2026-10-31"
    assert status["days_overdue"] == 45


def test_retention_due_soon(conn):
    oldest = (TODAY - timedelta(days=80)).isoformat()
    rid = add(conn, retention_days=90, oldest_data_date=oldest)
    status = riskmod.retention_status(recmod.get_record(conn, rid), TODAY)
    assert status["state"] == "due_soon" and status["days_left"] == 10


def test_retention_unknown_without_oldest_date(conn):
    rid = add(conn, oldest_data_date=None)
    status = riskmod.retention_status(recmod.get_record(conn, rid), TODAY)
    assert status["state"] == "unknown" and status["expiry"] is None


def test_retention_expiry_exactly_today_is_due_soon(conn):
    oldest = (TODAY - timedelta(days=365)).isoformat()
    rid = add(conn, retention_days=365, oldest_data_date=oldest)
    status = riskmod.retention_status(recmod.get_record(conn, rid), TODAY)
    assert status["state"] == "due_soon" and status["days_left"] == 0


# --------------------------------------------------------------------- risk
def test_clean_low_record_scores_low(conn):
    rid = add(conn)
    score, level, _ = riskmod.score_record(recmod.get_record(conn, rid), TODAY)
    assert score == 5 and level == "low"  # sensitivity base only


def test_unknown_lawful_basis_adds_points(conn):
    rid = add(conn, lawful_basis="unknown")
    score, _, parts = riskmod.score_record(recmod.get_record(conn, rid), TODAY)
    assert score == 20
    assert any("lawful basis" in label for label, _ in parts)


def test_sensitive_categories_add_points(conn):
    rid = add(conn, data_categories="name, health records")
    score, _, _ = riskmod.score_record(recmod.get_record(conn, rid), TODAY)
    assert score == 15


def test_no_owner_and_weak_security_add_points(conn):
    rid = add(conn, owner="", encryption="disabled", access_control="none",
              storage_type="third_party")
    score, _, _ = riskmod.score_record(recmod.get_record(conn, rid), TODAY)
    assert score == 5 + 8 + 12 + 12 + 8


def test_past_retention_adds_20(conn):
    rid = add(conn, retention_days=30, oldest_data_date="2026-01-01")
    score, _, parts = riskmod.score_record(recmod.get_record(conn, rid), TODAY)
    assert score == 25
    assert any("Past retention" in label for label, _ in parts)


def test_never_reviewed_and_stale_review(conn):
    rid = add(conn, "Never", last_reviewed=None)
    assert riskmod.score_record(recmod.get_record(conn, rid), TODAY)[0] == 13
    rid2 = add(conn, "Stale", last_reviewed="2025-01-01")
    assert riskmod.score_record(recmod.get_record(conn, rid2), TODAY)[0] == 15


def test_large_volume_adds_points(conn):
    rid = add(conn, volume_estimate=20000)
    assert riskmod.score_record(recmod.get_record(conn, rid), TODAY)[0] == 13
    rid2 = add(conn, "Mid", volume_estimate=2000)
    assert riskmod.score_record(recmod.get_record(conn, rid2), TODAY)[0] == 9


def test_long_retention_adds_points(conn):
    rid = add(conn, retention_days=3650, oldest_data_date="2026-12-01")
    assert riskmod.score_record(recmod.get_record(conn, rid), TODAY)[0] == 15


def test_score_capped_at_100(conn):
    rid = add(conn, sensitivity="critical", lawful_basis="unknown",
              data_categories="health, biometric", owner="",
              encryption="disabled", access_control="none",
              storage_type="third_party", volume_estimate=50000,
              retention_days=30, oldest_data_date="2020-01-01",
              last_reviewed=None)
    score, level, _ = riskmod.score_record(recmod.get_record(conn, rid), TODAY)
    assert score == 100 and level == "critical"


def test_archived_record_scores_zero(conn):
    rid = add(conn, sensitivity="critical", lawful_basis="unknown")
    recmod.set_status(conn, rid, "archived")
    assert riskmod.score_record(recmod.get_record(conn, rid), TODAY)[0] == 0


@pytest.mark.parametrize("score,level", [
    (0, "low"), (34, "low"), (35, "medium"), (59, "medium"),
    (60, "high"), (79, "high"), (80, "critical"), (100, "critical"),
])
def test_risk_levels(score, level):
    assert riskmod.risk_level(score) == level


def test_org_risk_average_plus_penalties(conn):
    add(conn, "A")   # score 5
    add(conn, "B", sensitivity="medium")  # score 15
    rows = conn.execute("SELECT * FROM records").fetchall()
    score, _ = riskmod.org_risk(rows, overdue_dsars=0, overdue_tasks=0,
                                today=TODAY)
    assert score == 10
    score2, _ = riskmod.org_risk(rows, overdue_dsars=2, overdue_tasks=3,
                                 today=TODAY)
    assert score2 == 10 + 10 + 6


def test_org_risk_penalties_capped_and_empty(conn):
    assert riskmod.org_risk([], today=TODAY) == (0, "low")
    add(conn, "A")
    rows = conn.execute("SELECT * FROM records").fetchall()
    score, _ = riskmod.org_risk(rows, overdue_dsars=99, overdue_tasks=99,
                                today=TODAY)
    assert score == 5 + 15 + 10


def test_scoring_is_deterministic_with_reference_date(conn):
    rid = add(conn, retention_days=30, oldest_data_date="2026-11-01")
    rec = recmod.get_record(conn, rid)
    early = riskmod.score_record(rec, date(2026, 11, 15))[0]
    late = riskmod.score_record(rec, TODAY)[0]
    assert late > early  # crossed retention expiry between the two dates
