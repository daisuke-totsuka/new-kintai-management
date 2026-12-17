"""正式Excelで対象ルールと入力の扱いを確認できた分類Aケース。"""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService
from test_attendance import ACTIVE_WORK_TYPES


FIXTURE = Path(__file__).with_name("fixtures") / "attendance_excel_class_a.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))
WORK_TYPES = set(ACTIVE_WORK_TYPES)


def half_leave(service, case):
    normal = case["normal"]
    default = {
        "attendance_day": "2026-10-01",
        "holiday_flag": 0,
        "break_minutes": "60",
        "work_description": "開発",
        "start_time": normal["start_time"],
        "end_time": normal["end_time"],
    }
    comparisons = (
        ("前休", "start_time", case["front_half_start"], "E004"),
        ("後休", "end_time", case["back_half_end"], "E005"),
    )
    observed = []
    for work_type, field, half_time, error_code in comparisons:
        row = {**default, "work_type_code": work_type, field: half_time}
        results, _ = service.validate_submit(2026, 10, [row], [normal], WORK_TYPES)
        errors = [(r["code"], r["severity"], r["field"]) for r in results if r["code"] in {"E004", "E005"}]
        assert errors == [(error_code, "error", field)]
        valid, _ = service.validate_submit(2026, 10, [{**row, field: normal[field]}], [normal], WORK_TYPES)
        assert not any(r["code"] in {"E004", "E005"} for r in valid)
        observed.append({"work_type": work_type, "checked_time": half_time, "normal_time": normal[field], "errors": errors})
    return observed


@pytest.mark.parametrize("case", [pytest.param(case, id=key) for key, case in CASES.items()])
def test_attendance_excel_class_a(case, monkeypatch, record_property):
    service = AttendanceValidationService()
    if case["mode"] == "half_leave":
        record_property("observed", half_leave(service, case))
        return

    row = case["row"]
    assert None in (row["start_time"], row["end_time"], row["break_minutes"])
    assert service.work_time.actual_work_minutes(row["start_time"], row["end_time"], row["break_minutes"]) is None
    calculate = Mock(return_value=case["actual"])
    check_work_type = Mock(wraps=service._validate_work_type_row)
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
    monkeypatch.setattr(service, "_validate_work_type_row", check_work_type)
    if case["mode"] == "submit":
        results, evaluated = service.validate_submit(case["year"], case["month"], [row], case["settings"], WORK_TYPES)
    else:
        results, evaluated = service.validate_save_business([row], case["settings"], WORK_TYPES)

    calculate.assert_called_once_with(row["start_time"], row["end_time"], row["break_minutes"])
    check_work_type.assert_called_once()
    assert len(evaluated) == 1 and evaluated[0]["actual_work_minutes"] is None
    record_property("observed", {"actual_work_minutes": evaluated[0]["actual_work_minutes"], "validation": results})
    assert not any(result["code"] == case["spec"] for result in results)
