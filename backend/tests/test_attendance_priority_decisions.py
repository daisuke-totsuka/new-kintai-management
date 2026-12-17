from copy import deepcopy
from itertools import count

import pytest

from services.attendance_monthly_service import AttendanceMonthlyService
from services.attendance_validation_service import AttendanceValidationService
from test_attendance import USER_ID, _client


MONTHLY = "/api/attendance/monthly"


@pytest.mark.parametrize(
    "action,value",
    [
        pytest.param("save", "-30", id="E017-BE-S-025"),
        pytest.param("submit", "-30", id="E017-BE-P-025"),
        pytest.param("save", "abc", id="E017-BE-S-026"),
        pytest.param("submit", "abc", id="E017-BE-P-026"),
    ],
)
def test_e017_confirmed_format_and_signed_offset(action, value, monkeypatch):
    client, repo = _client(monkeypatch)
    payload = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10, "baseUpdatedAt": None}
    row = {
        "attendanceDay": 1,
        "startTime": "09:00",
        "endTime": "18:00",
        "breakMinutes": "60",
        "workTypeCode": "遅刻",
        "workDescription": "開発",
        "lateEarlyMinutes": value,
    }
    if action == "submit" and value == "-30":
        saved = client.post(MONTHLY, json={**payload, "changedRows": [row], "confirmBusinessErrors": True})
        assert saved.status_code == 200
        payload["baseUpdatedAt"] = saved.json["header"]["updatedAt"]
    else:
        payload["changedRows"] = [row]

    before = deepcopy((repo.headers, repo.records, repo.summaries))
    endpoint = MONTHLY if action == "save" else MONTHLY + "/submit"
    response = client.post(endpoint, json=payload)
    assert (repo.headers, repo.records, repo.summaries) == before
    results = response.json["validationResults"]
    if value == "abc":
        assert response.status_code == 400
        assert [(item["code"], item["field"]) for item in results] == [
            ("FORMAT_LATE_EARLY", "lateEarlyMinutes"),
        ]
        return

    assert [(item["code"], item["field"]) for item in results if item["attendanceDay"] == 1] == [
        ("E004", "startTime"),
    ]
    if action == "save":
        assert response.status_code == 409
        assert response.json["confirmationRequired"] is True
        stored = client.post(MONTHLY, json={**payload, "confirmBusinessErrors": True})
        assert stored.json["header"]["status"] == "draft"
        assert repo.records[0]["late_early_minutes"] == -30
    else:
        assert response.status_code == 400
        assert response.json["header"]["status"] == "draft"


def test_x15_threshold_short_month_midnight_and_warning(monkeypatch):
    _client(monkeypatch)
    service = AttendanceMonthlyService()
    # Non-red slots include both a flag-4 day and A35:A37 in a 28-day month.
    rows = [{"holiday_flag": 1}] * 5 + [{"holiday_flag": 2}] + [{"holiday_flag": 3}] * 5
    rows += [{"holiday_flag": 0}] * 16 + [{"holiday_flag": 4}]
    for total, label in ((12295, "完了"), (12300, "完了"), (12305, "完了*")):
        assert service._completion_label([], [], {"total_actual_work_minutes": total}, rows) == label
    midnight = {"total_actual_work_minutes": 600, "midnight_minutes": 5}
    assert service._completion_label([], [], midnight, rows) == "完了*"
    assert service._completion_label([], [{"code": "E014"}], midnight, rows) == "警告"


def test_submit_warning_approval_respects_current_version_and_blocking_errors(monkeypatch):
    seconds = count()
    monkeypatch.setattr(AttendanceMonthlyService, "_now", lambda self: f"2026-07-01T00:00:{next(seconds):02d}+00:00")
    client, repo = _client(monkeypatch)
    payload = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 7}
    month = client.get(MONTHLY, query_string=payload).json
    rows = [{
        "attendanceDay": row["attendanceDay"], "startTime": "09:00", "endTime": "18:00",
        "breakMinutes": "60", "workDescription": "開発",
    } for row in month["rows"] if row["holidayFlag"] == 0]
    rows[0].update(workTypeCode="振休", endTime="17:30")
    saved = client.post(MONTHLY, json={**payload, "changedRows": rows, "confirmBusinessErrors": True})
    assert saved.status_code == 200
    payload["baseUpdatedAt"] = saved.json["header"]["updatedAt"]
    endpoint = MONTHLY + "/submit"
    pending = client.post(endpoint, json={**payload, "confirmWarnings": "true"})
    assert pending.status_code == 409
    assert pending.json["submissionConfirmationRequired"] is True

    rows[1].update(workTypeCode="早退", lateEarlyMinutes="-15")
    changed = client.post(MONTHLY, json={**payload, "changedRows": [rows[1]], "confirmBusinessErrors": True})
    assert changed.status_code == 200
    stale = client.post(endpoint, json={**payload, "confirmWarnings": True})
    assert stale.status_code == 409
    assert not stale.json.get("submissionConfirmationRequired")
    payload["baseUpdatedAt"] = changed.json["header"]["updatedAt"]
    blocked = client.post(endpoint, json={**payload, "confirmWarnings": True})
    assert blocked.status_code == 400
    assert {"E014", "E017"} <= {item["code"] for item in blocked.json["validationResults"]}
    assert repo.headers[0]["status"] == "draft"


def test_monthly_format_rejects_nontext_work_fields(monkeypatch):
    client, repo = _client(monkeypatch)
    payload = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10, "baseUpdatedAt": None}
    for path in (MONTHLY, MONTHLY + "/submit"):
        response = client.post(path, json={
            **payload, "confirmBusinessErrors": True, "confirmWarnings": True,
            "changedRows": [{"attendanceDay": 1, "workTypeCode": False, "workDescription": 42}],
        })
        assert response.status_code == 400
        assert {"FORMAT_WORK_DESCRIPTION", "FORMAT_WORK_TYPE"} == {
            item["code"] for item in response.json["validationResults"]
        }
        assert not repo.records


def test_negative_early_leave_offset_affects_end_time():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1, "effective_to_day": 31,
        "start_time": "09:00", "end_time": "18:00", "break_minutes": 60,
    }]
    for end, expected in (("18:00", ["E005"]), ("18:30", [])):
        result, _ = service.validate_submit(2026, 10, [{
            "attendanceDay": 1, "startTime": "09:00", "endTime": end,
            "breakMinutes": "90", "workTypeCode": "早退", "workDescription": "開発",
            "lateEarlyMinutes": "-30",
        }], normal)
        assert [item["code"] for item in result if item["severity"] == "error"] == expected
