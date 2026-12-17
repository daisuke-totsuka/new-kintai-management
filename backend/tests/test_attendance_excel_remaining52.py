"""Remaining official attendance cases from 04_BEテスト."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService
from test_attendance import ACTIVE_WORK_TYPES, USER_ID, _client


CASES = json.loads(Path(__file__).with_name("fixtures").joinpath(
    "attendance_excel_remaining52.json").read_text(encoding="utf-8"))
MONTHLY = "/api/attendance/monthly"
WORK_TYPES = set(ACTIVE_WORK_TYPES)


def cases_for(*specs):
    return [pytest.param(case, id=key) for key, case in CASES.items() if key.split("-")[0] in specs]


@pytest.mark.parametrize("case", cases_for("E003", "E006", "E009", "E011"))
def test_excel_business(case, monkeypatch):
    service = AttendanceValidationService()
    row = case["row"]
    calculate = Mock(return_value=case["actual"])
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
    if case["action"] == "submit":
        results, calculated = service.validate_submit(case["year"], case["month"], [row],
                                                      [case["normal"]], WORK_TYPES)
    else:
        results, calculated = service.validate_save_business([row], [case["normal"]], WORK_TYPES)
    assert len(calculated) == 1 and calculated[0]["actual_work_minutes"] == case["actual"]
    assert calculate.call_count == 1
    assert [[r["code"], r["severity"], r["field"]] for r in results] == case["expected"]
    if case["spec"] == "E006":
        assert calculated[0]["work_description"] == row["work_description"]


@pytest.mark.parametrize("case", cases_for("E016"))
def test_excel_missing_offset_draft(case, monkeypatch):
    client, repo = _client(monkeypatch)
    source = case["row"]
    row = dict(attendanceDay=1, startTime=source["start_time"], endTime=source["end_time"],
               breakMinutes=source["break_minutes"], workTypeCode=source["work_type_code"],
               workDescription=source["work_description"], lateEarlyMinutes=None)
    payload = dict(userId=USER_ID, targetYear=case["year"], targetMonth=case["month"], changedRows=[row])
    pending = client.post(MONTHLY, json=payload)
    assert pending.status_code == 409 and pending.json["confirmationRequired"] is True
    assert [(r["code"], r["field"]) for r in pending.json["validationResults"]] == [("E016", "lateEarlyMinutes")]
    assert not repo.headers and not repo.records and not repo.summaries
    approved = client.post(MONTHLY, json=payload | {"confirmBusinessErrors": True})
    assert approved.status_code == 200 and approved.json["header"]["status"] == "draft"
    assert repo.records[0]["late_early_minutes"] is None
    assert repo.records[0]["actual_work_minutes"] == case["actual"]


@pytest.mark.parametrize("case", cases_for("E019"))
def test_excel_year_contract(case):
    service = AttendanceValidationService()
    results = service.validate_save(case["year"], 10, [], WORK_TYPES)
    assert [(r["code"], r["field"]) for r in results] == (
        [] if case["allowed"] else [("E019", "target_year")]
    )


@pytest.mark.parametrize("month", [pytest.param("10", id="E020-BE-C-012")])
def test_excel_numeric_string_month(month, monkeypatch):
    client, repo = _client(monkeypatch)
    rejected = client.post(MONTHLY, json={
        "userId": USER_ID, "targetYear": 2026, "targetMonth": month, "changedRows": [],
    })
    assert rejected.status_code == 400
    assert [(r["code"], r["field"]) for r in rejected.json["validationResults"]] == [("E020", "targetMonth")]
    assert not repo.headers and not repo.records and not repo.summaries


@pytest.mark.parametrize("minutes,expected", [(424.8, ["WARNING_15_MINUTES"]), (419.8, [])])
def test_e003_rounds_fractional_stub_before_remainder(minutes, expected, monkeypatch):
    service = AttendanceValidationService()
    case = CASES["E003-BE-P-024"]
    monkeypatch.setattr(service.work_time, "actual_work_minutes", Mock(return_value=minutes))
    results, _ = service.validate_submit(case["year"], case["month"], [case["row"]],
                                         [case["normal"]], WORK_TYPES)
    assert [result["code"] for result in results] == expected
