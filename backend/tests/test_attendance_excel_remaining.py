"""Additional rule cases compiled from the formal attendance workbook."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_aggregation_service import AttendanceAggregationService
from services.attendance_validation_service import AttendanceValidationService
from test_attendance import ACTIVE_WORK_TYPES, USER_ID, _client
from test_attendance_excel import validate_row


CASES = json.loads(Path(__file__).with_name("fixtures").joinpath("attendance_excel_remaining.json").read_text(encoding="utf-8"))
WORK_TYPES = set(ACTIVE_WORK_TYPES)
NORMAL = {"effective_from_day": 1, "effective_to_day": 31, "start_time": "09:00", "end_time": "18:00",
          "break_minutes": 60}
MONTHLY = "/api/attendance/monthly"


def api_case(case, monkeypatch):
    client, repo = _client(monkeypatch)
    body = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10, "changedRows": case["rows"]}
    mode = case["mode"]
    response = client.post(MONTHLY, json={**body, "confirmBusinessErrors": mode != "block_save"})
    if mode == "block_save":
        assert response.status_code == 409 and response.json["confirmationRequired"] is True
        assert not repo.headers and not repo.records and not repo.summaries
    else:
        assert response.status_code == 200
        assert response.json["header"]["status"] == "draft"
        assert len(repo.records) == 1
        assert repo.records[0]["work_type_code"] == "遅刻"
        assert repo.records[0]["late_early_minutes"] is None
        if mode == "reject_submit":
            base_at = response.json["header"]["updatedAt"]
            response = client.post(f"{MONTHLY}/submit", json={
                "userId": USER_ID, "targetYear": 2026, "targetMonth": 10, "baseUpdatedAt": base_at,
            })
            assert response.status_code == 400
            assert response.json["header"]["status"] == "draft"
            header = repo.find_header(USER_ID, 2026, 10)
            assert header["status"] == "draft" and header["updated_at"] == base_at
    assert case["target"] in [[i["code"], i["severity"], i["field"], i["attendanceDay"]]
                              for i in response.json["validationResults"]]
    assert not repo.validation_results


def row_check(service, case, monkeypatch):
    mode = case["mode"]
    if "settings" in case:
        calculate = Mock(return_value=case["actual"])
        monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
        args = [case["row"]], case["settings"], WORK_TYPES
        if mode == "save":
            results, calculated = service.validate_save_business(*args)
        else:
            results, calculated = service.validate_submit(case["year"], case["month"], *args)
        calculate.assert_called_once()
        assert len(calculated) == 1
        return results
    if mode == "save_rule_chain":
        result = service.validate_save(case["year"], case["month"], [case["row"]], WORK_TYPES)
        assert not result, result
        return validate_row(service, {**case, "mode": "save"}, monkeypatch)
    return validate_row(service, case, monkeypatch)


@pytest.mark.parametrize("case", [pytest.param(case, id=key) for key, case in CASES.items()])
def test_attendance_excel_remaining(case, monkeypatch):
    mode = case["mode"]
    service = AttendanceValidationService()
    if mode == "aggregate":
        results = AttendanceAggregationService().aggregate(case["rows"])
        assert {key: results[key] for key in case["expected"]} == case["expected"]
    elif mode in {"block_save", "approved_save", "reject_submit"}:
        api_case(case, monkeypatch)
    elif mode == "validate_only":
        results, _ = service.validate_save_business(case["rows"], [NORMAL], WORK_TYPES)
        assert ("E007", "error", "end_time", 1) in {
            (i["code"], i["severity"], i["field"], i["attendance_day"]) for i in results
        }
    elif mode == "empty_row":
        assert service.validate_save_business(case["rows"], [NORMAL], WORK_TYPES) == ([], [])
        control = {"attendanceDay": 2, "startTime": "09:00"}
        results, rows = service.validate_save_business([*case["rows"], control], [NORMAL], WORK_TYPES)
        assert [r["attendance_day"] for r in rows] == [2]
        assert any(r["code"] == "E007" and r["attendance_day"] == 2 for r in results)
    else:
        results = row_check(service, case, monkeypatch)
        match = [[i["code"], i["severity"], i["field"]] for i in results if i["code"] == case["spec"]]
        assert sorted(match) == sorted(case["expected"])
