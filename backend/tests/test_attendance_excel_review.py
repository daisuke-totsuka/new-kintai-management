"""Check each official row through the Backend save or submit validator."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService, normalize_input_row
from test_attendance import ACTIVE_WORK_TYPES

CASES = json.loads(Path(__file__).with_name("fixtures").joinpath("attendance_excel_review.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", [pytest.param(case, id=key) for key, case in CASES.items()])
def test_attendance_excel_review(case, monkeypatch, record_property):
    service = AttendanceValidationService()
    row, settings = case["row"], case["settings"]
    types = set(ACTIVE_WORK_TYPES)
    for field in ("start_time", "end_time"):
        assert normalize_input_row(row)[field] == row[field]

    calculate = Mock(return_value=case["actual"])
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate)
    if case["mode"] == "submit":
        results, calculated = service.validate_submit(case["year"], case["month"], [row], settings, types)
    else:
        results, calculated = service.validate_save_business([row], settings, types)

    # A row filtered out before the business checks cannot substantiate rule absence.
    # Report its actual errors and empty calculated row in pytest's per-ID evidence.
    observed = {
        "reached_business": len(calculated) == 1 and calculate.call_count == 1,
        "target_results": [[r["code"], r["severity"], r["field"]] for r in results if r["code"] == case["spec"]],
    }
    record_property("attendance_excel_observed", {**observed, "all_results": results})
    assert observed == {"reached_business": True, "target_results": case["expected"]}, results
    calculate.assert_called_once_with(row["start_time"], row["end_time"], row["break_minutes"])
    assert calculated[0]["actual_work_minutes"] == case["actual"]
