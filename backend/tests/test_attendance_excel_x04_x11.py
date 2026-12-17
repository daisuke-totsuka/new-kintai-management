"""The cases in 07_番号外テスト, Excel rows 10 through 54."""
from unittest.mock import Mock

import pytest

from services.attendance_validation_service import AttendanceValidationService
from services.midnight_work_service import MidnightWorkService
from services.work_time_calculation_service import WorkTimeCalculationService
from test_attendance import USER_ID, _client


BASE = {"start_time": "09:00", "end_time": "18:00", "break_minutes": 60}
MONTHLY = "/api/attendance/monthly"


@pytest.mark.parametrize("start,end,minutes,stages", [
    pytest.param("09:00", "18:00", 540, (60,), id="X04-BE-001"),
    pytest.param("22:00", "05:00", 420, (60,), id="X04-BE-002"),
    pytest.param("09:00", "09:30", 1470, (60, 120), id="X04-BE-003"),
    pytest.param("09:30", "09:00", 1410, (60, 120), id="X04-BE-004"),
    pytest.param("09:00", "09:00", 1440, (60, 120), id="X04-BE-005"),
])
def test_elapsed(start, end, minutes, stages):
    service = WorkTimeCalculationService()
    assert service.elapsed_minutes(start, end) == minutes
    assert service.actual_work_minutes(start, end, 0) == minutes
    assert service.required_break_stages(start, end, 60) == stages


def _normal_row(day, holiday_flag=0, **fields):
    return {"attendance_day": day, "holiday_flag": holiday_flag, **fields}


@pytest.mark.parametrize("days,expected", [
    pytest.param([_normal_row(3, 1), _normal_row(4, 2), _normal_row(5, 4)],
                 [True, False, True], id="X05-BE-001"),
    pytest.param([_normal_row(31, 1), _normal_row(1, 4)],
                 [True, True], id="X05-BE-002"),
])
def test_week_holiday_flag(days, expected, monkeypatch):
    service = AttendanceValidationService()
    if len(days) == 2:
        # Observe False at the end of the prior computation on the same service.
        updates = []
        advance = service._week_flag_after

        def track_flag(row, current):
            result = advance(row, current)
            updates.append(result)
            return result

        monkeypatch.setattr(service, "_week_flag_after", track_flag)
        batches = [(10, days[:1]), (11, days[1:])]
    else:
        batches = [(10, days)]
    observed = []
    for month, rows in batches:
        errors, calculated = service.validate_submit(2026, month, rows, [BASE])
        assert not errors
        observed.extend(row["week_holiday_flag"] for row in calculated)
    assert observed == expected
    if len(days) == 2:
        assert updates == [False, True]


@pytest.mark.parametrize("start,end,normalized,actual,night", [
    pytest.param("00:00", "05:00", (1440, 1740), 300, 300, id="X06-BE-001"),
    pytest.param("04:00", "06:00", (240, 360), 120, None, id="X06-BE-002"),
    pytest.param("22:00", "05:00", (1320, 1740), 420, 420, id="X06-BE-003"),
    pytest.param("22:00", "09:00", (1320, 1980), 660, 420, id="X06-BE-004"),
    pytest.param("22:00", "09:01", (1320, 541), 661, -779, id="X06-BE-005"),
])
def test_midnight_normalization(start, end, normalized, actual, night, monkeypatch):
    service = AttendanceValidationService()
    row = _normal_row(1, start_time=start, end_time=end, break_minutes=0,
                      work_type_code="ｼﾌﾄ", work_description="開発")
    assert service.work_time.actual_work_minutes(start, end, 0) == actual
    assert service.midnight.normalize_shift(start, end) == normalized
    assert service.midnight.calculate_for_row(row, [BASE], actual) == night
    if end == "09:01":
        midnight = Mock(wraps=service.midnight.calculate_for_row)
        monkeypatch.setattr(service.midnight, "calculate_for_row", midnight)
        errors, calculated = service.validate_submit(2026, 10, [row], [BASE])
        assert errors[0]["code"] == "E003"
        assert calculated[0]["midnight_minutes"] is None
        midnight.assert_not_called()


@pytest.mark.parametrize("dates,day,start,starts,limits,lengths,left,night", [
    pytest.param((None, None), 1, "09:00", (720, 1080, 1320), (45, 30, 30), (45, 30, 30), 15, 390, id="X07-BE-001"),
    pytest.param((None, None), 1, "10:00", (780, 1125, 1365), (45, 30, 30), (45, 30, 30), 15, 390, id="X07-BE-002"),
    pytest.param((1, 16), 1, "09:00", (720, 1080, 1320), (45, 30, 30), (45, 30, 30), 15, 390, id="X07-BE-003"),
    pytest.param((1, 16), 16, "10:00", (780, 1140, 1380), (90, 30, 30), (90, 30, 0), 0, 420, id="X07-BE-004"),
    pytest.param((1, 16), 16, "11:00", (840, 1185, 1425), (90, 30, 30), (90, 30, 0), 0, 420, id="X07-BE-005"),
    pytest.param((1, 16), 17, "10:00", (780, 1140, 1380), (90, 30, 30), (90, 30, 0), 0, 420, id="X07-BE-006"),
])
def test_break_placement(dates, day, start, starts, limits, lengths, left, night):
    service = MidnightWorkService()
    settings = [
        BASE | {"effective_to_day": dates[0], "break_minutes": 45},
        {"effective_from_day": dates[1], "start_time": "10:00", "end_time": "19:00", "break_minutes": 90},
    ]
    row = _normal_row(day, start_time=start, end_time="05:00", break_minutes=120)
    assert service.break_pattern(service.work_time.parse_time(start), day, settings) == (starts, limits)
    assert service.allocate_breaks(120, limits) == (lengths, left)
    actual = service.work_time.actual_work_minutes(start, "05:00", 120)
    assert service.calculate_for_row(row, settings, actual) == night


@pytest.mark.parametrize("start,end,band,actual,night", [
    pytest.param("21:00", "06:00", (1320, 1740), 540, 420, id="X08-BE-001"),
    pytest.param("21:00", "23:00", (1320, 1380), 120, 60, id="X08-BE-002"),
    pytest.param("23:00", "06:00", (1380, 1740), 420, 360, id="X08-BE-003"),
    pytest.param("23:00", "04:00", (1380, 1680), 300, 300, id="X08-BE-004"),
    pytest.param("21:00", "22:00", (1320, 1320), 60, None, id="X08-BE-005"),
    pytest.param("05:00", "06:00", (0, 0), 60, None, id="X08-BE-006"),
])
def test_midnight_band(start, end, band, actual, night):
    service = MidnightWorkService()
    row = _normal_row(1, start_time=start, end_time=end, break_minutes=0)
    assert service.midnight_range(*service.normalize_shift(start, end)) == band
    assert service.calculate_for_row(row, [BASE], actual) == night


@pytest.mark.parametrize("rest,lengths,left", [
    pytest.param(0, (0, 0, 0), 0, id="X09-BE-001"),
    pytest.param(30, (30, 0, 0), 0, id="X09-BE-002"),
    pytest.param(60, (60, 0, 0), 0, id="X09-BE-003"),
    pytest.param(75, (60, 15, 0), 0, id="X09-BE-004"),
    pytest.param(90, (60, 30, 0), 0, id="X09-BE-005"),
    pytest.param(105, (60, 30, 15), 0, id="X09-BE-006"),
    pytest.param(120, (60, 30, 30), 0, id="X09-BE-007"),
    pytest.param(150, (60, 30, 30), 30, id="X09-BE-008"),
])
def test_break_allocation(rest, lengths, left):
    assert MidnightWorkService().allocate_breaks(rest, (60, 30, 30)) == (lengths, left)


@pytest.mark.parametrize("rest,deduction", [
    pytest.param((1380, 1410), 30, id="X10-BE-001"),
    pytest.param((1305, 1335), 15, id="X10-BE-002"),
    pytest.param((1725, 1755), 15, id="X10-BE-003"),
    pytest.param((1200, 1260), 0, id="X10-BE-004"),
    pytest.param((1800, 1830), 0, id="X10-BE-005"),
    pytest.param((1290, 1320), 0, id="X10-BE-006"),
    pytest.param((1740, 1770), 0, id="X10-BE-007"),
    pytest.param((1320, 1740), 420, id="X10-BE-008"),
    pytest.param((1260, 1800), 480, id="X10-BE-009"),
])
def test_midnight_break_deduction(rest, deduction):
    assert MidnightWorkService().calc_midnight_rest((1320, 1740), rest) == deduction


@pytest.mark.parametrize("actual,hours", [
    pytest.param(300, "5", id="X11-BE-001"),
    pytest.param(360, "6", id="X11-BE-002"),
    pytest.param(420, "6", id="X11-BE-003"),
])
def test_midnight_hours_return(actual, hours):
    assert MidnightWorkService().return_hours(360, actual) == hours


@pytest.mark.parametrize("start,end,rest,night", [
    ("22:00", "09:01", 91, -779),
    ("22:00", "05:00", 420, 0),
    ("21:00", "22:00", 0, None),
])
def test_midnight_results_survive_save_and_submit(monkeypatch, start, end, rest, night):
    client, repo = _client(monkeypatch)
    payload = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10}
    row = {"attendanceDay": 1, "startTime": start, "endTime": end, "breakMinutes": rest,
           "workTypeCode": "ｼﾌﾄ", "workDescription": "開発"}
    valid_workday = {"startTime": "09:00", "endTime": "18:00", "breakMinutes": 60,
                     "workDescription": "開発"}
    month = client.get(MONTHLY, query_string=payload).json["rows"]
    other_workdays = [
        valid_workday | {"attendanceDay": item["attendanceDay"]}
        for item in month if item["attendanceDay"] != 1 and item["holidayFlag"] == 0
    ]
    saved = client.post(MONTHLY, json={**payload, "changedRows": [row, *other_workdays]})
    assert saved.status_code == 200
    assert saved.json["rows"][0]["midnightMinutes"] == night
    assert saved.json["summary"]["midnightMinutes"] == (night or 0)
    assert repo.records[0]["midnight_minutes"] == night
    submitted = client.post(MONTHLY + "/submit", json={
        **payload, "baseUpdatedAt": saved.json["header"]["updatedAt"],
    })
    assert submitted.status_code == 200
    assert submitted.json["header"]["completionLabel"] == ("完了" if night is None else "完了*")
    assert submitted.json["rows"][0]["midnightMinutes"] == night
    assert submitted.json["summary"]["midnightMinutes"] == (night or 0)


def test_sunday_validation_uses_previous_saturday_and_ignores_client_flag(monkeypatch):
    client, repo = _client(monkeypatch)
    payload = {"userId": USER_ID, "targetYear": 2026, "targetMonth": 10}
    work = {"startTime": "09:00", "endTime": "16:00", "breakMinutes": 60, "workDescription": "開発"}
    sunday = work | {"attendanceDay": 4, "weekHolidayFlag": True}
    # A blank Saturday removes the restriction. The dirty-submit endpoint
    # requests a save first because the Sunday input itself has no errors.
    pending = client.post(MONTHLY + "/submit", json=payload | {"changedRows": [sunday]})
    assert pending.status_code == 409
    assert not repo.headers and not repo.records

    saturday = work | {"attendanceDay": 3}
    saved = client.post(MONTHLY, json=payload | {"changedRows": [saturday]})
    assert saved.status_code == 200
    payload["baseUpdatedAt"] = saved.json["header"]["updatedAt"]
    sunday["weekHolidayFlag"] = False
    changed = payload | {"changedRows": [sunday]}
    for suffix, status in (("", 409), ("/submit", 400)):
        rejected = client.post(MONTHLY + suffix, json=changed)
        assert rejected.status_code == status
        assert [(error["code"], error["attendanceDay"]) for error in rejected.json["errors"]] == [("E010", 4)]
        assert [item["attendance_day"] for item in repo.records] == [3]


def test_break_pattern_between_base_dates_uses_first_rest_for_shift_offsets():
    service = MidnightWorkService()
    settings = [
        BASE | {"effective_to_day": 1, "break_minutes": 45},
        {"effective_from_day": 16, "start_time": "10:00", "end_time": "19:00", "break_minutes": 90},
    ]
    assert service.break_pattern(540, 2, settings) == ((720, 1065, 1305), (60, 30, 30))
