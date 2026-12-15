"""DSAR workflow / overdue and remediation-task tests."""
import pytest

import dsar as dsarmod
import records as recmod
import tasks as taskmod
from conftest import TODAY


# --------------------------------------------------------------------- DSAR
def test_due_date_is_received_plus_30_days():
    assert dsarmod.due_date_for("2026-12-01") == "2026-12-31"
    assert dsarmod.due_date_for("2026-01-15") == "2026-02-14"


def test_add_dsar_sets_due_date(conn):
    did = dsarmod.add_dsar(conn, "DSAR-1", request_type="deletion",
                           received_date="2026-12-01", owner="HR")
    dsar = dsarmod.get_dsar(conn, did)
    assert dsar["due_date"] == "2026-12-31"
    assert dsar["status"] == "received"


def test_dsar_reference_required_and_unique(conn):
    with pytest.raises(ValueError):
        dsarmod.add_dsar(conn, " ")
    dsarmod.add_dsar(conn, "DSAR-1", received_date="2026-12-01")
    with pytest.raises(ValueError, match="already exists"):
        dsarmod.add_dsar(conn, "DSAR-1", received_date="2026-12-02")


def test_dsar_invalid_type(conn):
    with pytest.raises(ValueError):
        dsarmod.add_dsar(conn, "X", request_type="everything")


def test_dsar_overdue_detection(conn):
    dsarmod.add_dsar(conn, "OLD", received_date="2026-10-01")   # due 10-31
    dsarmod.add_dsar(conn, "NEW", received_date="2026-12-10")   # due 01-09
    overdue = dsarmod.overdue_dsars(conn, TODAY)
    assert [a["dsar"]["reference"] for a in overdue] == ["OLD"]
    assert overdue[0]["days_left"] == -45


def test_dsar_due_today_not_overdue_but_due_soon(conn):
    dsarmod.add_dsar(conn, "TODAY", received_date="2026-11-15")  # due 12-15
    item = dsarmod.list_dsars(conn, today=TODAY)[0]
    assert item["days_left"] == 0
    assert item["overdue"] is False and item["due_soon"] is True


def test_completed_dsar_never_overdue(conn):
    did = dsarmod.add_dsar(conn, "DONE", received_date="2026-09-01")
    dsarmod.set_status(conn, did, "in_progress", TODAY)
    dsarmod.set_status(conn, did, "completed", TODAY)
    dsar = dsarmod.get_dsar(conn, did)
    assert dsarmod.is_overdue(dsar, TODAY) is False
    assert dsarmod.days_left(dsar, TODAY) is None
    assert dsar["completed_date"] == "2026-12-15"


def test_dsar_workflow_happy_path(conn):
    did = dsarmod.add_dsar(conn, "FLOW", received_date="2026-12-01")
    assert dsarmod.set_status(conn, did, "awaiting_verification", TODAY) == \
        "awaiting_verification"
    assert dsarmod.set_status(conn, did, "in_progress", TODAY) == "in_progress"
    assert dsarmod.set_status(conn, did, "completed", TODAY) == "completed"


@pytest.mark.parametrize("start,target", [
    ("received", "completed"),          # must go through in_progress
    ("awaiting_verification", "completed"),
    ("completed", "in_progress"),       # terminal
    ("rejected", "received"),           # terminal
])
def test_dsar_illegal_transitions(conn, start, target):
    did = dsarmod.add_dsar(conn, "X", received_date="2026-12-01")
    if start == "awaiting_verification":
        dsarmod.set_status(conn, did, "awaiting_verification", TODAY)
    elif start == "completed":
        dsarmod.set_status(conn, did, "in_progress", TODAY)
        dsarmod.set_status(conn, did, "completed", TODAY)
    elif start == "rejected":
        dsarmod.set_status(conn, did, "rejected", TODAY)
    with pytest.raises(ValueError, match="cannot move"):
        dsarmod.set_status(conn, did, target, TODAY)


def test_dsar_same_status_is_noop_and_unknown_rejected(conn):
    did = dsarmod.add_dsar(conn, "X", received_date="2026-12-01")
    assert dsarmod.set_status(conn, did, "received", TODAY) == "received"
    with pytest.raises(ValueError):
        dsarmod.set_status(conn, did, "lost", TODAY)
    with pytest.raises(ValueError):
        dsarmod.set_status(conn, 9999, "in_progress", TODAY)


def test_list_dsars_filters(conn):
    dsarmod.add_dsar(conn, "A", request_type="access",
                     received_date="2026-12-01")
    dsarmod.add_dsar(conn, "B", request_type="deletion",
                     received_date="2026-12-02")
    assert len(dsarmod.list_dsars(conn, request_type="deletion",
                                  today=TODAY)) == 1
    assert len(dsarmod.list_dsars(conn, status="received", today=TODAY)) == 2
    assert dsarmod.list_dsars(conn, status="completed", today=TODAY) == []


# -------------------------------------------------------------------- tasks
def test_add_task_linked_to_record_and_dsar(conn):
    rid = recmod.add_record(conn, "CRM")
    did = dsarmod.add_dsar(conn, "D1", received_date="2026-12-01")
    tid = taskmod.add_task(conn, "Fix it", "2026-12-20", record_id=rid,
                           dsar_id=did, owner="IT", priority="high")
    task = taskmod.get_task(conn, tid)
    assert task["record_name"] == "CRM"
    assert task["dsar_reference"] == "D1"


def test_task_validation(conn):
    with pytest.raises(ValueError):
        taskmod.add_task(conn, " ", "2026-12-20")
    with pytest.raises(ValueError):
        taskmod.add_task(conn, "T", "20-12-2026")
    with pytest.raises(ValueError):
        taskmod.add_task(conn, "T", "2026-12-20", priority="urgent")
    with pytest.raises(ValueError):
        taskmod.add_task(conn, "T", "2026-12-20", record_id=9999)
    with pytest.raises(ValueError):
        taskmod.add_task(conn, "T", "2026-12-20", dsar_id=9999)


def test_task_overdue_and_due_soon(conn):
    taskmod.add_task(conn, "Late", "2026-12-10")
    taskmod.add_task(conn, "Soon", "2026-12-20")
    taskmod.add_task(conn, "Later", "2027-02-01")
    overdue = taskmod.overdue_tasks(conn, TODAY)
    assert [a["task"]["title"] for a in overdue] == ["Late"]
    items = {a["task"]["title"]: a
             for a in taskmod.list_tasks(conn, today=TODAY)}
    assert items["Soon"]["due_soon"] is True
    assert items["Later"]["due_soon"] is False


def test_done_task_not_overdue_and_stamps_date(conn):
    tid = taskmod.add_task(conn, "Late", "2026-12-01")
    taskmod.set_status(conn, tid, "done", TODAY)
    task = taskmod.get_task(conn, tid)
    assert task["completed_at"] == "2026-12-15"
    assert taskmod.overdue_tasks(conn, TODAY) == []


def test_task_status_validation(conn):
    tid = taskmod.add_task(conn, "T", "2026-12-20")
    with pytest.raises(ValueError):
        taskmod.set_status(conn, tid, "archived", TODAY)
    with pytest.raises(ValueError):
        taskmod.set_status(conn, 9999, "done", TODAY)


def test_list_tasks_by_record(conn):
    rid = recmod.add_record(conn, "CRM")
    taskmod.add_task(conn, "Linked", "2026-12-20", record_id=rid)
    taskmod.add_task(conn, "Unlinked", "2026-12-20")
    items = taskmod.list_tasks(conn, record_id=rid, today=TODAY)
    assert [a["task"]["title"] for a in items] == ["Linked"]
