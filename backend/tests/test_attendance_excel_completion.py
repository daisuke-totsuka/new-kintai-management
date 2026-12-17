"""Execute the confirmed Backend portions of the remaining official cases."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService, has_daily_input, normalize_input_row
from services.midnight_work_service import MidnightWorkService
from test_attendance import ACTIVE_WORK_TYPES, USER_ID, _client

CASES = json.loads(Path(__file__).with_name("fixtures").joinpath("attendance_excel_completion.json").read_text(encoding="utf-8"))
MONTHLY = "/api/attendance/monthly"


def selected_setting(case, monkeypatch):
    service = AttendanceValidationService()
    work_type_check = Mock(wraps=service._validate_work_type_row)
    monkeypatch.setattr(service, "_validate_work_type_row", work_type_check)
    rows = [{"attendance_day": day} for day in range(1, 32)]
    service.validate_submit(2026, 10, rows, case["settings"], set(ACTIVE_WORK_TYPES))
    daily_calls = [(call.args[0]["attendance_day"], call.args[1]) for call in work_type_check.call_args_list]
    assert [day for day, _ in daily_calls] == list(range(1, 32))
    selected = dict(daily_calls)[case["day"]]
    return [selected["start_minutes"], selected["end_minutes"], selected["break_minutes"]]


def warning_stages(case, monkeypatch):
    service = AttendanceValidationService()
    calculate = Mock(return_value=case["actual"])
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
    row = case["row"]
    results, calculated = service.validate_submit(case["year"], case["month"], [row],
                                                  case["settings"], set(ACTIVE_WORK_TYPES))
    calculate.assert_called_once_with(row["start_time"], row["end_time"], row["break_minutes"])
    assert calculated[0]["actual_work_minutes"] == case["actual"]
    return sorted([r["code"], r["severity"], r["field"]] for r in results if r["code"] == "E017")


def zero_and_missing(case, monkeypatch):
    # Use the existing Q input contract. Prepare an existing value before each
    # variant so the omitted key is distinguishable from the explicit blank values.
    base = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10}
    row = {"attendanceDay": 1, "startTime": "09:00", "endTime": "18:00",
           "breakMinutes": 60, "workTypeCode": "", "workDescription": "開発"}
    inputs = [{"lateEarlyMinutes": value} for value in case["sent_variants"]] + [{}]
    observed = []
    for raw in inputs:
        client, repo = _client(monkeypatch)
        created = client.post(MONTHLY, json={**base, "changedRows": [{**row, "lateEarlyMinutes": 30}]})
        assert created.status_code == 200
        assert repo.records[0]["late_early_minutes"] == 30
        normalized = normalize_input_row(raw)
        value = normalized["late_early_minutes"]
        has_input = has_daily_input(normalized)
        updated = client.post(MONTHLY, json={**base, "baseUpdatedAt": created.json["header"]["updatedAt"],
                                            "changedRows": [{**row, **raw}]})
        assert updated.status_code == 200
        reread = client.get(MONTHLY, query_string=base)
        assert reread.status_code == 200
        saved = repo.records[0]["late_early_minutes"]
        presented = reread.json["rows"][0]["lateEarlyMinutes"]
        assert presented == ("" if saved is None else str(saved))
        if raw.get("lateEarlyMinutes") in (0, "0"):
            assert has_input and value == "0" and saved == 0
        else:
            assert not has_input and value is None
        observed.append({"request": raw, "has_daily_input": has_input, "normalized_q": value,
                         "previous_q": 30, "saved_q": saved, "get_q": presented})
    return observed


@pytest.mark.parametrize("case", [pytest.param(case, id=key) for key, case in CASES.items()])
def test_attendance_excel_completion(case, monkeypatch, record_property):
    mode = case["mode"]
    if mode == "setting_switch":
        observed = selected_setting(case, monkeypatch)
        record_property("completion_observed", observed)
        assert observed == case["expected"]
    elif mode == "warning_stages":
        observed = warning_stages(case, monkeypatch)
        record_property("completion_observed", observed)
        assert observed == case["targets"]
    elif mode == "midnight_overlap":
        observed = MidnightWorkService().calc_midnight_rest(case["night"], case["break_interval"])
        record_property("completion_observed", observed)
        assert observed == case["expected"]
    else:
        assert mode == "zero_and_missing"
        record_property("completion_observed", zero_and_missing(case, monkeypatch))
