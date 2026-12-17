"""Raw-input and repeated-save cases for the final Excel integration pass."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService, normalize_input_row
from test_attendance import ACTIVE_WORK_TYPES, USER_ID, _client

CASES = json.loads(Path(__file__).with_name("fixtures").joinpath("attendance_excel_final.json").read_text(encoding="utf-8"))
MONTHLY = "/api/attendance/monthly"
TYPES = set(ACTIVE_WORK_TYPES)


def matrix_run(c, monkeypatch):
    service = AttendanceValidationService()
    row = c["row"]
    if c.get("partial_fields"):
        normalized = normalize_input_row(row)
        assert {field: normalized[field] for field in c["partial_fields"]} == c["partial_fields"]
        assert service.work_time.actual_work_minutes(row["start_time"], row["end_time"], row["break_minutes"]) is None
    settings = c.get("settings", [c["normal"]])
    if c["mode"] == "save_date":
        return service.validate_save(c["year"], c["month"], [row], TYPES)
    calculate = Mock(return_value=c["actual"])
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
    if c["mode"] == "submit":
        results, calculated = service.validate_submit(c["year"], c["month"], [row], settings, TYPES)
    else:
        results, calculated = service.validate_save_business([row], settings, TYPES)
    if c["mode"] == "save" or not c.get("partial_fields"):
        calculate.assert_called_once_with(row["start_time"], row["end_time"], row["break_minutes"])
        assert [item["actual_work_minutes"] for item in calculated] == [c["actual"]]
    # A positive expected rule must still be visible if input validation stops before it.
    # Compile rejects absence-only submit oracles for that situation.
    return results


def api_run(c, monkeypatch):
    client, repo = _client(monkeypatch)
    body = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10, "confirmBusinessErrors": False}
    mode = c["mode"]
    if mode == "recheck":
        good = {"attendanceDay": 1, "startTime": "09:00", "endTime": "18:00",
                "breakMinutes": "60", "workTypeCode": "", "workDescription": "開発", "lateEarlyMinutes": ""}
        first = client.post(MONTHLY, json={**body, "changedRows": [{**good, "endTime": ""}]})
        assert first.status_code == 409
        assert ("E007", "endTime") in {(r["code"], r["field"]) for r in first.json["validationResults"]}
        assert not repo.headers and not repo.records and not repo.validation_results
        second = client.post(MONTHLY, json={**body, "changedRows": [good]})
        assert second.status_code == 200 and second.json["header"]["status"] == "draft"
        assert second.json["validationResults"] == []
        assert repo.records[0]["end_time"] == "18:00" and not repo.validation_results
        return
    response = client.post(MONTHLY, json={**body, "changedRows": c["rows"]})
    assert not repo.headers and not repo.records and not repo.summaries and not repo.validation_results
    if mode == "bad_type":
        assert response.status_code == 400
        assert not response.json.get("confirmationRequired")
        assert {(v["code"], v["severity"], v["field"], v["attendanceDay"]) for v in response.json["validationResults"]} == {
            ("FORMAT_TIME", "error", "startTime", 1),
        }
    else:
        assert response.status_code == 409 and response.json["confirmationRequired"]
        observed = {(v["code"], v["severity"], v["field"], v["attendanceDay"]) for v in response.json["validationResults"]}
        assert {("E007", "error", "endTime", 1), ("E006", "error", "workDescription", 2),
                ("E014", "warning", "actualWorkMinutes", 3)} <= observed
        assert len(observed) == len(response.json["validationResults"])


@pytest.mark.parametrize("case", [pytest.param(case, id=key) for key, case in CASES.items()])
def test_attendance_excel_final(case, monkeypatch):
    if case["mode"] in {"recheck", "collect", "bad_type"}:
        api_run(case, monkeypatch)
        return
    results = matrix_run(case, monkeypatch)
    observed = sorted([r["code"], r["severity"], r["field"]] for r in results if r["code"] == case["spec"])
    assert observed == sorted(case["expected"]), {"expected": case["expected"], "results": results}
