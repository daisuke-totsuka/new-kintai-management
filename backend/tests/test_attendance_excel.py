"""Backend rule cases compiled from the formal attendance workbook."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService, has_daily_input
from test_attendance import ACTIVE_WORK_TYPES, USER_ID, _client

CASES = json.loads(Path(__file__).with_name("fixtures").joinpath("attendance_excel_cases.json").read_text(encoding="utf-8"))


def validate_period(service, case, monkeypatch):
    year, month = case["year"], case["month"]
    results = service.validate_save(year, month, [])
    if case["expected"]:
        client, repo = _client(monkeypatch)
        before = (list(repo.headers), list(repo.records), dict(repo.summaries))
        response = client.post("/api/attendance/monthly", json={
            "userId": USER_ID, "targetYear": year, "targetMonth": month,
            "baseUpdatedAt": None, "changedRows": [],
        })
        assert response.status_code == 400
        assert [(item["code"], item["severity"], item["field"]) for item in response.json["validationResults"]] == [
            (code, severity, {"target_year": "targetYear", "target_month": "targetMonth"}[field])
            for code, severity, field in case["expected"]
        ]
        assert (repo.headers, repo.records, repo.summaries) == before
    return results


def validate_row(service, case, monkeypatch):
    row = case["row"]
    normal = [case["normal"]]
    work_types = set(ACTIVE_WORK_TYPES)
    if case["mode"] == "save_date":
        # H/I alone must not turn a row into user input during the date precheck.
        date_row = {**row, "actual_work_minutes": case["actual"]}
        return service.validate_save(case["year"], case["month"], [date_row], work_types)
    # The workbook injects H/I independently from the entered start, end and break.
    if "actual" in case:
        calculate = Mock(return_value=case["actual"])
        monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
    if "branch" in case:
        branch = Mock(wraps=getattr(service, case["branch"]))
        monkeypatch.setattr(service, case["branch"], branch)
    if case["mode"] == "submit":
        submit_row = {**row, "actual_work_minutes": case["actual"]} if case["spec"] == "E002" else row
        results, calculated = service.validate_submit(case["year"], case["month"], [submit_row], normal, work_types)
    else:
        results, calculated = service.validate_save_business([row], normal, work_types)

    if case["mode"] == "save" and not has_daily_input(row):
        assert not calculated and not results
        calculate.assert_not_called()
        return results

    if case["spec"] == "E002":
        # Date errors are returned before the business row is calculated.
        return results
    assert len(calculated) == 1, results
    if "actual" in case:
        calculate.assert_called_once_with(row["start_time"], row["end_time"], row["break_minutes"])
        assert calculated[0]["actual_work_minutes"] == case["actual"]
    if "branch" in case:
        branch.assert_called_once()
        assert calculated[0]["late_early_minutes"] == case["normalized_q"]
    if case["spec"] == "E003":
        assert calculated[0]["warning_flag"] is any(code == "WARNING_15_MINUTES" for code, _, _ in case["expected"])
    return results


def validate_confirmation(case, monkeypatch):
    client, repo = _client(monkeypatch)
    payload = {"userId": USER_ID, "targetYear": case["year"], "targetMonth": case["month"],
               "baseUpdatedAt": None, "changedRows": [case["row"]]}
    endpoint = "/api/attendance/monthly"
    pending = client.post(endpoint, json={**payload, "confirmBusinessErrors": False})
    assert pending.status_code == 409
    assert pending.json["confirmationRequired"] is True
    assert not repo.headers and not repo.records and not repo.summaries
    assert [[r["code"], r["severity"], r["field"]] for r in pending.json["validationResults"]] == case["expected"]
    approved = client.post(endpoint, json={**payload, "confirmBusinessErrors": True})
    assert approved.status_code == 200
    assert approved.json["header"]["status"] == "draft"
    assert len(repo.records) == 1
    assert repo.records[0]["actual_work_minutes"] == case["actual"]
    return approved.json["validationResults"]


@pytest.mark.parametrize("case", [pytest.param(case, id=key) for key, case in CASES.items()])
def test_attendance_excel(case, monkeypatch):
    if case["mode"] == "confirm":
        results = validate_confirmation(case, monkeypatch)
        assert [[r["code"], r["severity"], r["field"]] for r in results] == case["expected"]
        return
    service = AttendanceValidationService()
    results = validate_period(service, case, monkeypatch) if case["mode"] == "period" else validate_row(service, case, monkeypatch)
    codes = {case["spec"]}
    if case["spec"] == "E003":
        codes.add("WARNING_15_MINUTES")
    matches = [[item["code"], item["severity"], item["field"]] for item in results if item["code"] in codes]
    assert matches == case["expected"]
