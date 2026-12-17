from pathlib import Path
from unittest.mock import Mock

import pytest

from app import app
from api.attendance import attendance as attendance_api
from services import attendance_monthly_service
from services.attendance_validation_service import AttendanceValidationService
from services.holiday_service import HolidayCalendarService


USER_ID = "0000000001"
OTHER_USER_ID = "0000000002"
UUID_USER_ID = "550e8400-e29b-41d4-a716-446655440000"
EMPLOYEE_ID = "U001"
TWENTY_CHAR_OPERATOR_ID = "EMP00000000000000012"
TOO_LONG_OPERATOR_ID = "EMP000000000000000123"
WORK_TYPE_ROWS = [
    ("休出", "休出", 10),
    ("有休", "有休", 20),
    ("前休", "前休", 30),
    ("後休", "後休", 40),
    ("特休", "特休", 50),
    ("振休", "振休", 60),
    ("振予", "振予", 70),
    ("欠勤", "欠勤", 80),
    ("遅刻", "遅刻", 90),
    ("早退", "早退", 100),
    ("遅延", "遅延", 110),
    ("ｼﾌﾄ", "ｼﾌﾄ", 120),
    ("休業", "休業", 130),
]
ACTIVE_WORK_TYPES = [code for code, _, _ in WORK_TYPE_ROWS]


def _day(value):
    text = str(value)
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return int(text[8:10])
    return int(value)


class FakeAttendanceRepository:
    def __init__(self):
        self.headers = []
        self.records = []
        self.summaries = {}
        self.validation_results = {}
        self.work_types = [
            {"code": code, "display_name": name, "sort_order": sort_order, "is_active": True}
            for code, name, sort_order in WORK_TYPE_ROWS
        ]
        self.holidays = [{"holiday_date": "2026-07-20", "holiday_name": "祝日", "holiday_flag": 2}]
        self.normal = [
            {
                "id": "n1",
                "user_id": USER_ID,
                "effective_from_day": 1,
                "effective_to_day": 31,
                "start_time": "09:00",
                "end_time": "18:00",
                "break_minutes": 60,
                "created_by": "SYSTEM",
                "updated_by": "SYSTEM",
                "updated_at": "2026-07-01T00:00:00+00:00",
            }
        ]

    def find_header(self, user_id, target_year, target_month):
        for header in self.headers:
            header_year = header.get("target_year", header.get("targetYear"))
            header_month = header.get("target_month", header.get("targetMonth"))
            if header["user_id"] == user_id and header_year == target_year and header_month == target_month:
                return dict(header)
        return None

    def create_header(self, header):
        row = dict(header)
        row["id"] = row.get("id") or f"h{len(self.headers) + 1}"
        row["updated_at"] = row.get("updated_at") or "2026-07-01T00:00:00+00:00"
        self.headers.append(row)
        return dict(row)

    def update_header(self, header_id, data):
        for index, header in enumerate(self.headers):
            if header["id"] == header_id:
                self.headers[index] = {**header, **data}
                return dict(self.headers[index])
        return None

    def find_daily_records(self, header_id):
        return [dict(row) for row in self.records if row["monthly_header_id"] == header_id]

    def find_daily_record(self, header_id, attendance_day):
        for row in self.records:
            if row["monthly_header_id"] == header_id and _day(row["attendance_day"]) == _day(attendance_day):
                return dict(row)
        return None

    def create_daily_record(self, record):
        row = dict(record)
        row["id"] = row.get("id") or f"r{len(self.records) + 1}"
        self.records.append(row)
        return dict(row)

    def update_daily_record(self, record_id, record):
        for index, row in enumerate(self.records):
            if row["id"] == record_id:
                self.records[index] = {**row, **record}
                return dict(self.records[index])
        return None

    def delete_daily_record(self, header_id, attendance_day):
        before = len(self.records)
        self.records = [
            row
            for row in self.records
            if not (row["monthly_header_id"] == header_id and _day(row["attendance_day"]) == _day(attendance_day))
        ]
        return before - len(self.records)

    def find_summary(self, header_id):
        return self.summaries.get(header_id)

    def replace_summary(self, header_id, summary):
        self.summaries[header_id] = dict(summary)
        return dict(summary)

    def find_work_types(self):
        return [
            dict(row)
            for row in self.work_types
            if row.get("is_active", True)
        ]

    def find_holidays(self):
        return [dict(row) for row in self.holidays]

    def find_holidays_by_year(self, target_year):
        prefix = f"{int(target_year):04d}-"
        return [dict(row) for row in self.holidays if row["holiday_date"].startswith(prefix)]

    def find_holiday_by_date(self, holiday_date):
        for row in self.holidays:
            if row["holiday_date"] == holiday_date:
                return dict(row)
        return None

    def create_holiday(self, holiday):
        row = dict(holiday)
        self.holidays.append(row)
        return dict(row)

    def update_holiday_by_date(self, holiday_date, holiday):
        for index, row in enumerate(self.holidays):
            if row["holiday_date"] == holiday_date:
                self.holidays[index] = {**row, **holiday}
                return dict(self.holidays[index])
        return None

    def delete_holiday_by_date(self, holiday_date):
        before = len(self.holidays)
        self.holidays = [row for row in self.holidays if row["holiday_date"] != holiday_date]
        return before - len(self.holidays)

    def find_workday_overrides(self):
        return []

    def find_normal_work_time_settings(self, user_id):
        return [dict(row) for row in self.normal if row["user_id"] == user_id]

    def create_normal_work_time_setting(self, setting):
        row = dict(setting)
        row["id"] = f"n{len(self.normal) + 1}"
        self.normal.append(row)
        return dict(row)

    def update_normal_work_time_setting(self, setting_id, setting):
        for index, row in enumerate(self.normal):
            if row["id"] == setting_id:
                self.normal[index] = {**row, **setting}
                return dict(self.normal[index])
        return None

    def delete_normal_work_time_setting(self, setting_id, user_id):
        deleted = [row for row in self.normal if row["id"] == setting_id and row["user_id"] == user_id]
        self.normal = [
            row
            for row in self.normal
            if not (row["id"] == setting_id and row["user_id"] == user_id)
        ]
        return [dict(row) for row in deleted]


class StrictHolidaySchemaRepository(FakeAttendanceRepository):
    REQUIRED_HOLIDAY_COLUMNS = {
        "id",
        "holiday_date",
        "holiday_name",
        "holiday_flag",
        "is_holiday",
        "is_active",
        "created_at",
        "created_by",
        "updated_at",
        "updated_by",
    }

    def __init__(self):
        super().__init__()
        self.holidays = []

    def create_holiday(self, holiday):
        missing_columns = self.REQUIRED_HOLIDAY_COLUMNS - set(holiday)
        assert missing_columns == set()
        assert isinstance(holiday["id"], str)
        assert len(holiday["id"]) <= 20
        assert holiday["holiday_flag"] == 2
        assert holiday["is_holiday"] is True
        assert holiday["is_active"] is True
        assert holiday["created_by"] == "SYSTEM"
        assert holiday["updated_by"] == "SYSTEM"
        return super().create_holiday(holiday)


class FakeUserRepository:
    def find_by_id(self, user_id):
        return {
            "id": user_id,
            "employee_id": EMPLOYEE_ID,
            "name": "山田 太郎",
            "branch_name": "東京本社",
            "role_name": "一般ユーザー",
        }

    def find_by_employee_id(self, employee_id):
        return {
            "employee_id": employee_id,
            "name": "山田 太郎",
            "branch_name": "東京本社",
            "role_name": "一般ユーザ",
        }


def _client(monkeypatch):
    repo = FakeAttendanceRepository()
    return _client_with_repo(monkeypatch, repo)


def _client_with_repo(monkeypatch, repo):
    monkeypatch.setattr(attendance_monthly_service, "AttendanceRepository", lambda: repo)
    monkeypatch.setattr(attendance_monthly_service, "UserRepository", lambda: FakeUserRepository())
    monkeypatch.setattr(attendance_api, "get_current_user", lambda: {"user_id": USER_ID, "employee_id": EMPLOYEE_ID})
    app.config["TESTING"] = True
    return app.test_client(), repo


def test_monthly_get_and_work_types(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.get(f"/api/attendance/monthly?userId={USER_ID}&targetYear=2026&targetMonth=7")
    work_types_response = client.get("/api/attendance/work-types")

    assert response.status_code == 200
    body = response.get_json()
    assert body["header"]["status"] == "draft"
    assert len(body["rows"]) == 31
    assert body["normalWorkTime"][0]["startTime"] == "09:00"

    assert work_types_response.status_code == 200
    assert work_types_response.get_json()["workTypes"][0] == {
        "code": WORK_TYPE_ROWS[0][0],
        "displayName": WORK_TYPE_ROWS[0][1],
    }


def test_monthly_get_ignores_existing_validation_results(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "draft",
        "updated_at": "base",
    })
    legacy_validation_results = [{
        "code": "E006",
        "severity": "error",
        "attendance_day": 1,
        "field": "work_description",
        "message": "過去のエラー",
    }]
    repo.validation_results[header["id"]] = [dict(item) for item in legacy_validation_results]

    response = client.get(f"/api/attendance/monthly?userId={USER_ID}&targetYear=2026&targetMonth=7")

    assert response.status_code == 200
    assert response.get_json()["validationResults"] == []
    assert repo.validation_results[header["id"]] == legacy_validation_results


def test_monthly_get_seeds_holidays_with_holiday_masters_db_columns(monkeypatch):
    repo = StrictHolidaySchemaRepository()
    client, _ = _client_with_repo(monkeypatch, repo)

    response = client.get(f"/api/attendance/monthly?userId={USER_ID}&targetYear=2026&targetMonth=1")

    assert response.status_code == 200
    body = response.get_json()
    assert body["rows"][0]["holidayFlag"] == 2
    assert repo.holidays


def test_work_types_are_listed(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.get("/api/attendance/work-types")

    assert response.status_code == 200
    body = response.get_json()
    assert body["success"] is True
    assert len(body["workTypes"]) == 13
    assert body["workTypes"][0] == {
        "code": WORK_TYPE_ROWS[0][0],
        "displayName": WORK_TYPE_ROWS[0][1],
    }
    assert body["workTypes"][-1] == {
        "code": WORK_TYPE_ROWS[-1][0],
        "displayName": WORK_TYPE_ROWS[-1][1],
    }
    assert all("sortOrder" not in item for item in body["workTypes"])


def test_monthly_get_requires_user_id(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.get("/api/attendance/monthly?targetYear=2026&targetMonth=7")

    assert response.status_code == 400
    assert response.get_json()["error"] == "userId is required"


def test_monthly_get_rejects_other_user(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.get(f"/api/attendance/monthly?userId={OTHER_USER_ID}&targetYear=2026&targetMonth=7")

    assert response.status_code == 403


def test_save_changed_rows_and_delete(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert response.status_code == 200
    assert len(repo.records) == 1
    assert repo.records[0]["actual_work_minutes"] == 480
    updated_at = response.get_json()["header"]["updatedAt"]
    header_id = repo.headers[0]["id"]
    legacy_validation_results = [{
        "code": "E006",
        "severity": "error",
        "attendance_day": 1,
        "field": "work_description",
        "message": "過去のエラー",
    }]
    repo.validation_results[header_id] = [dict(item) for item in legacy_validation_results]

    delete_response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": updated_at,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "",
                    "endTime": "",
                    "breakMinutes": "",
                    "workTypeCode": "",
                    "workDescription": "",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert delete_response.status_code == 200
    assert delete_response.get_json()["validationResults"] == []
    assert repo.records == []
    assert repo.validation_results[header_id] == legacy_validation_results


def test_save_e003_required_cases_through_api(monkeypatch):
    cases = [
        ("", None, set()),
        ("17:00", 420, set()),
        ("17:05", 425, {"WARNING_15_MINUTES"}),
        ("17:10", 430, {"WARNING_15_MINUTES"}),
        ("17:15", 435, set()),
        ("17:07", 427, {"E003"}),
        ("17:13", 433, {"E003"}),
    ]

    for end_time, expected_actual, expected_codes in cases:
        client, repo = _client(monkeypatch)
        payload = {
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [{
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": end_time,
                    "breakMinutes": "60",
                    "workTypeCode": "ｼﾌﾄ",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
            }],
        }
        response = client.post("/api/attendance/monthly", json=payload)

        body = response.get_json()
        actual_codes = {
            result["code"]
            for result in body.get("validationResults", [])
            if result["code"] in {"E003", "WARNING_15_MINUTES"}
        }
        assert actual_codes == expected_codes, end_time
        if not expected_codes:
            assert response.status_code == 200, end_time
            assert len(repo.records) == 1, end_time
            assert repo.records[0]["actual_work_minutes"] == expected_actual, end_time
        else:
            assert response.status_code == 409, end_time
            assert body["confirmationRequired"] is True
            assert repo.headers == [], end_time
            assert repo.records == [], end_time
            assert repo.summaries == {}, end_time

            payload["confirmBusinessErrors"] = True
            approved = client.post("/api/attendance/monthly", json=payload)
            assert approved.status_code == 200, end_time
            assert len(repo.records) == 1, end_time
            assert repo.records[0]["actual_work_minutes"] == expected_actual, end_time
            assert repo.validation_results == {}, end_time


def test_save_e003_defers_incomplete_rows_through_api(monkeypatch):
    for start_time, end_time in [("09:00", ""), ("", "17:00"), ("", "")]:
        client, repo = _client(monkeypatch)
        response = client.post(
            "/api/attendance/monthly",
            json={
                "userId": USER_ID,
                "targetYear": 2026,
                "targetMonth": 7,
                "baseUpdatedAt": None,
                "changedRows": [{
                    "attendanceDay": 1,
                    "startTime": start_time,
                    "endTime": end_time,
                    "breakMinutes": "60",
                    "workTypeCode": "ｼﾌﾄ",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
                }],
            },
        )

        assert response.status_code == 200, (start_time, end_time)
        assert len(repo.records) == 1, (start_time, end_time)
        assert repo.records[0]["actual_work_minutes"] is None
        assert not {
            result["code"]
            for result in response.get_json().get("validationResults", [])
        } & {"E003", "WARNING_15_MINUTES"}


def test_save_e003_error_keeps_all_db_state_unchanged_for_multiple_rows(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "id": "h1",
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "target_year": 2026,
        "target_month": 7,
        "status": "draft",
        "updated_at": "base",
        "updated_by": EMPLOYEE_ID,
    })
    for attendance_day in (1, 2):
        repo.create_daily_record({
            "id": f"r{attendance_day}",
            "monthly_header_id": header["id"],
            "attendance_day": attendance_day,
            "day_of_week": "水",
            "holiday_flag": 0,
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
            "actual_work_minutes": 480,
            "work_type_code": "ｼﾌﾄ",
            "work_description": "変更前",
            "late_early_minutes": None,
            "midnight_minutes": 0,
            "warning_flag": False,
        })
    repo.summaries[header["id"]] = {"total_actual_work_minutes": 960}
    repo.validation_results[header["id"]] = [{
        "code": "EXISTING",
        "severity": "warning",
        "attendance_day": 1,
        "field": "work_description",
        "message": "変更前",
    }]
    before_headers = [dict(item) for item in repo.headers]
    before_records = [dict(item) for item in repo.records]
    before_summaries = {key: dict(value) for key, value in repo.summaries.items()}
    before_validation_results = {
        key: [dict(item) for item in value]
        for key, value in repo.validation_results.items()
    }

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": "base",
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "17:00",
                    "breakMinutes": "60",
                    "workTypeCode": "ｼﾌﾄ",
                    "workDescription": "正常行",
                    "lateEarlyMinutes": "",
                },
                {
                    "attendanceDay": 2,
                    "startTime": "09:00",
                    "endTime": "17:07",
                    "breakMinutes": "60",
                    "workTypeCode": "ｼﾌﾄ",
                    "workDescription": "E003行",
                    "lateEarlyMinutes": "",
                },
            ],
        },
    )

    assert response.status_code == 409
    assert response.get_json()["confirmationRequired"] is True
    validation_results = response.get_json()["validationResults"]
    assert len(validation_results) == 1
    assert {
        "code": "E003",
        "severity": "error",
        "attendanceDay": 2,
        "field": "actualWorkMinutes",
        "message": "5分単位で入力してください。",
    }.items() <= validation_results[0].items()
    assert repo.headers == before_headers
    assert repo.records == before_records
    assert repo.summaries == before_summaries
    assert repo.validation_results == before_validation_results


def test_save_collects_independent_e003_and_e018_before_confirmation(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [{
                "attendanceDay": 1,
                "startTime": "09:00",
                "endTime": "17:07",
                "breakMinutes": "60",
                "workTypeCode": " 未登録 ",
                "workDescription": "作業",
                "lateEarlyMinutes": "",
            }],
        },
    )

    assert response.status_code == 409
    body = response.get_json()
    assert body["confirmationRequired"] is True
    assert {result["code"] for result in body["validationResults"]} >= {"E003", "E018"}
    assert repo.headers == []
    assert repo.records == []
    assert repo.summaries == {}
    assert repo.validation_results == {}


def test_save_collects_e014_and_e016_then_approved_request_saves_draft(monkeypatch):
    client, repo = _client(monkeypatch)
    payload = {
        "userId": USER_ID,
        "targetYear": 2026,
        "targetMonth": 7,
        "baseUpdatedAt": None,
        "changedRows": [
            {
                "attendanceDay": 1,
                "startTime": "09:00",
                "endTime": "17:00",
                "breakMinutes": "60",
                "workTypeCode": "振休",
                "workDescription": "作業",
                "lateEarlyMinutes": "",
            },
            {
                "attendanceDay": 2,
                "startTime": "10:00",
                "endTime": "18:00",
                "breakMinutes": "60",
                "workTypeCode": "遅刻",
                "workDescription": "作業",
                "lateEarlyMinutes": "",
            },
        ],
    }

    pending = client.post("/api/attendance/monthly", json=payload)

    assert pending.status_code == 409
    pending_body = pending.get_json()
    assert pending_body["confirmationRequired"] is True
    assert {result["code"] for result in pending_body["validationResults"]} >= {"E014", "E016"}
    assert repo.headers == []
    assert repo.records == []
    assert repo.summaries == {}

    payload["confirmBusinessErrors"] = True
    approved = client.post("/api/attendance/monthly", json=payload)

    assert approved.status_code == 200
    assert repo.find_header(USER_ID, 2026, 7)["status"] == "draft"
    assert {record["attendance_day"] for record in repo.records} == {1, 2}
    assert {result["code"] for result in approved.get_json()["validationResults"]} >= {"E014", "E016"}
    assert repo.validation_results == {}


def test_save_technical_error_cannot_be_approved(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "confirmBusinessErrors": True,
            "changedRows": [{
                "attendanceDay": 1,
                "startTime": "09:00",
                "endTime": "18:00",
                "breakMinutes": "60",
                "workTypeCode": "遅刻",
                "workDescription": "作業",
                "lateEarlyMinutes": "1000",
            }],
        },
    )

    assert response.status_code == 400
    assert response.get_json().get("confirmationRequired") is not True
    assert {result["code"] for result in response.get_json()["validationResults"]} == {"FORMAT_LATE_EARLY"}
    assert repo.headers == []
    assert repo.records == []
    assert repo.summaries == {}


def test_save_excludes_blank_row_but_treats_zero_as_input(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "",
                    "endTime": "",
                    "breakMinutes": "",
                    "workTypeCode": "",
                    "workDescription": "",
                    "lateEarlyMinutes": "",
                },
                {
                    "attendanceDay": 2,
                    "startTime": "",
                    "endTime": "",
                    "breakMinutes": 0,
                    "workTypeCode": "欠勤",
                    "workDescription": "",
                    "lateEarlyMinutes": "",
                },
            ],
        },
    )

    assert response.status_code == 200
    assert {record["attendance_day"] for record in repo.records} == {2}
    assert repo.records[0]["break_minutes"] == 0
    assert response.get_json().get("validationResults", []) == []


def test_submit_rechecks_business_errors_after_approved_draft_save(monkeypatch):
    client, repo = _client(monkeypatch)
    save_payload = {
        "userId": USER_ID,
        "targetYear": 2026,
        "targetMonth": 7,
        "baseUpdatedAt": None,
        "confirmBusinessErrors": True,
        "changedRows": [{
            "attendanceDay": 1,
            "startTime": "10:00",
            "endTime": "18:00",
            "breakMinutes": "60",
            "workTypeCode": "遅刻",
            "workDescription": "作業",
            "lateEarlyMinutes": "",
        }],
    }
    saved = client.post("/api/attendance/monthly", json=save_payload)
    assert saved.status_code == 200

    header_before = dict(repo.find_header(USER_ID, 2026, 7))
    records_before = [dict(record) for record in repo.records]
    summaries_before = {key: dict(value) for key, value in repo.summaries.items()}
    validation_before = {
        key: [dict(result) for result in value]
        for key, value in repo.validation_results.items()
    }

    submitted = client.post(
        "/api/attendance/monthly/submit",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": header_before["updated_at"],
            "confirmBusinessErrors": True,
        },
    )

    assert submitted.status_code == 400
    assert "E016" in {result["code"] for result in submitted.get_json()["validationResults"]}
    assert repo.find_header(USER_ID, 2026, 7) == header_before
    assert repo.records == records_before
    assert repo.summaries == summaries_before
    assert repo.validation_results == validation_before


def test_save_e008_matches_vba_start_hour_rule_through_api(monkeypatch):
    cases = [
        ("欠勤", "09:00", "", "", True),
        ("振予", "09:00", "", "", True),
        ("休業", "09:00", "", "", True),
        ("欠勤", "", "18:00", "", False),
        ("欠勤", "", "", "0", False),
        ("欠勤", "", "", "", False),
        ("", "09:00", "18:00", "60", False),
    ]

    for work_type, start_time, end_time, break_minutes, expects_e008 in cases:
        client, repo = _client(monkeypatch)
        response = client.post(
            "/api/attendance/monthly",
            json={
                "userId": USER_ID,
                "targetYear": 2026,
                "targetMonth": 7,
                "baseUpdatedAt": None,
                "changedRows": [{
                    "attendanceDay": 1,
                    "startTime": start_time,
                    "endTime": end_time,
                    "breakMinutes": break_minutes,
                    "workTypeCode": work_type,
                    "workDescription": "作業" if work_type in {"振予", "休業"} or work_type == "" else "",
                    "lateEarlyMinutes": "",
                }],
            },
        )

        e008_results = [
            result
            for result in response.get_json().get("validationResults", [])
            if result.get("code") == "E008"
        ]
        assert bool(e008_results) is expects_e008, (work_type, start_time, end_time, break_minutes)
        if expects_e008:
            assert response.status_code == 409
            assert response.get_json()["confirmationRequired"] is True
            assert e008_results[0]["field"] == "startTime"
            assert repo.headers == []
            assert repo.records == []
            assert repo.summaries == {}
            assert repo.validation_results == {}
        else:
            assert response.status_code == 200
            assert len(repo.records) == 1


def test_save_and_submit_preserves_break_intervals_for_midnight_calculation(monkeypatch):
    client, repo = _client(monkeypatch)

    save_response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "21:00",
                    "endTime": "06:00",
                    "breakMinutes": "60",
                    "breakIntervals": [{"startTime": "23:00", "endTime": "00:00"}],
                    "workTypeCode": "ｼﾌﾄ",
                    "workDescription": "夜間作業",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert save_response.status_code == 200
    save_body = save_response.get_json()
    saved_row = next(row for row in save_body["rows"] if row["attendanceDay"] == 1)
    assert repo.records[0]["break_intervals"] == [{"start_time": "23:00", "end_time": "00:00"}]
    assert saved_row["breakIntervals"] == [{"startTime": "23:00", "endTime": "00:00"}]

    header_id = repo.headers[0]["id"]
    weekday_days = [
        item
        for item in HolidayCalendarService(repo).days_for_month(2026, 7)
        if item["holiday_flag"] == 0 and item["attendance_day"] != 1
    ]
    for item in weekday_days:
        repo.create_daily_record({
            "monthly_header_id": header_id,
            "attendance_day": item["attendance_day"],
            "day_of_week": item["day_of_week"],
            "holiday_flag": item["holiday_flag"],
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
            "break_intervals": [],
            "actual_work_minutes": None,
            "work_type_code": "",
            "work_description": "作業",
            "late_early_minutes": None,
            "midnight_minutes": 0,
            "warning_flag": False,
        })

    submit_response = client.post(
        "/api/attendance/monthly/submit",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": save_body["header"]["updatedAt"],
        },
    )

    assert submit_response.status_code == 200
    body = submit_response.get_json()
    midnight_row = next(row for row in body["rows"] if row["attendanceDay"] == 1)
    assert midnight_row["midnightMinutes"] == 360
    assert body["summary"]["midnightMinutes"] == 360


def test_save_accepts_uuid_user_id_and_uses_employee_id_for_audit_columns(monkeypatch):
    client, repo = _client(monkeypatch)
    uuid_normal = dict(repo.normal[0])
    uuid_normal.update({"id": "uuid-normal", "user_id": UUID_USER_ID})
    repo.normal.append(uuid_normal)
    monkeypatch.setattr(
        attendance_api,
        "get_current_user",
        lambda: {"user_id": UUID_USER_ID, "employee_id": EMPLOYEE_ID},
    )

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": UUID_USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert response.status_code == 200
    assert repo.headers[0]["user_id"] == UUID_USER_ID
    assert len(repo.headers[0]["user_id"]) == 36
    assert repo.headers[0]["created_by"] == EMPLOYEE_ID
    assert repo.headers[0]["updated_by"] == EMPLOYEE_ID
    assert repo.records[0]["created_by"] == EMPLOYEE_ID
    assert len(repo.headers[0]["created_by"]) <= 20
    assert len(repo.records[0]["created_by"]) <= 20


def test_save_accepts_twenty_character_operator_id(monkeypatch):
    client, repo = _client(monkeypatch)
    monkeypatch.setattr(
        attendance_api,
        "get_current_user",
        lambda: {"user_id": USER_ID, "employee_id": TWENTY_CHAR_OPERATOR_ID},
    )

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert response.status_code == 200
    assert repo.headers[0]["created_by"] == TWENTY_CHAR_OPERATOR_ID
    assert repo.headers[0]["updated_by"] == TWENTY_CHAR_OPERATOR_ID
    assert len(repo.headers[0]["created_by"]) == 20


def test_save_rejects_operator_id_longer_than_twenty_characters(monkeypatch):
    client, repo = _client(monkeypatch)
    monkeypatch.setattr(
        attendance_api,
        "get_current_user",
        lambda: {"user_id": USER_ID, "employee_id": TOO_LONG_OPERATOR_ID},
    )

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [],
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "operator_id must be 20 characters or less"
    assert repo.headers == []


def test_save_exception_returns_message_and_detail(monkeypatch):
    client, _ = _client(monkeypatch)

    class BrokenService:
        def save_monthly(self, data):
            raise RuntimeError("value too long for type character varying(20)")

    monkeypatch.setattr(attendance_api, "_service", lambda: BrokenService())

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [],
        },
    )

    assert response.status_code == 500
    assert response.get_json() == {
        "message": "保存処理でエラーが発生しました。",
        "detail": "value too long for type character varying(20)",
    }


def test_save_rejects_unknown_work_type(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "未登録",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert response.status_code == 409
    assert response.get_json()["confirmationRequired"] is True
    assert repo.records == []
    assert response.get_json()["validationResults"][0]["code"] == "E018"


def test_save_rejects_inactive_work_type(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.work_types.append({
        "code": "INACTIVE",
        "display_name": "無効",
        "sort_order": 999,
        "is_active": False,
    })

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "INACTIVE",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert response.status_code == 409
    assert response.get_json()["confirmationRequired"] is True
    assert repo.records == []
    assert response.get_json()["validationResults"][0]["code"] == "E018"


def test_save_rejects_late_early_minutes_out_of_range(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "1000",
                }
            ],
        },
    )

    assert response.status_code == 400
    assert repo.records == []
    assert response.get_json()["validationResults"][0]["code"] == "FORMAT_LATE_EARLY"


def test_save_accepts_thirty_minute_late_early_minutes(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "09:30",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "遅刻",
                    "workDescription": "作業",
                    "lateEarlyMinutes": "30",
                }
            ],
        },
    )

    assert response.status_code == 200
    assert repo.records[0]["late_early_minutes"] == 30.0


def test_conflict_returns_latest_rows_and_conflict_cells(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "draft",
        "updated_at": "latest",
    })
    repo.create_daily_record({
        "monthly_header_id": header["id"],
        "attendance_day": 1,
        "day_of_week": "水",
        "holiday_flag": 0,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
        "actual_work_minutes": 480,
        "work_type_code": "",
        "work_description": "最新",
        "late_early_minutes": None,
        "midnight_minutes": 0,
        "warning_flag": False,
    })

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": "stale",
            "changedRows": [
                {
                    "attendanceDay": 1,
                    "startTime": "10:00",
                    "endTime": "18:00",
                    "breakMinutes": "60",
                    "workTypeCode": "",
                    "workDescription": "入力中",
                    "lateEarlyMinutes": "",
                }
            ],
        },
    )

    assert response.status_code == 409
    body = response.get_json()
    assert body["latestHeader"]["updatedAt"] == "latest"
    assert {"startTime", "workDescription"}.issubset({cell["field"] for cell in body["conflictCells"]})


def test_save_invalid_month_returns_e020_validation_result(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 13,
            "baseUpdatedAt": None,
            "changedRows": [],
        },
    )

    assert response.status_code == 400
    body = response.get_json()
    assert [result["code"] for result in body["validationResults"]] == ["E020"]
    assert body["validationResults"][0]["field"] == "targetMonth"


def test_submit_validation_error_uses_response_field_names_and_keeps_updated_at(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "draft",
        "updated_at": "base",
    })
    repo.create_daily_record({
        "monthly_header_id": header["id"],
        "attendance_day": 1,
        "day_of_week": "水",
        "holiday_flag": 0,
        "start_time": "10:00",
        "end_time": "18:00",
        "break_minutes": 60,
        "actual_work_minutes": 420,
        "work_type_code": "",
        "work_description": "作業",
        "late_early_minutes": None,
        "midnight_minutes": 0,
        "warning_flag": False,
    })
    legacy_validation_results = [{
        "code": "E001",
        "severity": "error",
        "attendance_day": 2,
        "field": "start_time",
        "message": "過去のエラー",
    }]
    repo.validation_results[header["id"]] = [dict(item) for item in legacy_validation_results]

    response = client.post(
        "/api/attendance/monthly/submit",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": "base",
        },
    )

    assert response.status_code == 400
    body = response.get_json()
    assert body["header"]["updatedAt"] == "base"
    assert repo.find_header(USER_ID, 2026, 7)["updated_at"] == "base"
    e004 = next(result for result in body["validationResults"] if result["code"] == "E004")
    assert e004["field"] == "startTime"
    assert repo.validation_results[header["id"]] == legacy_validation_results


def test_submit_e008_uses_start_only_and_keeps_status_draft(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "draft",
        "updated_at": "base",
    })
    repo.create_daily_record({
        "monthly_header_id": header["id"],
        "attendance_day": 1,
        "day_of_week": "水",
        "holiday_flag": 0,
        "start_time": "09:00",
        "end_time": None,
        "break_minutes": None,
        "actual_work_minutes": None,
        "work_type_code": "欠勤",
        "work_description": None,
        "late_early_minutes": None,
        "midnight_minutes": 0,
        "warning_flag": False,
    })

    response = client.post(
        "/api/attendance/monthly/submit",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": "base",
        },
    )

    assert response.status_code == 400
    e008 = next(result for result in response.get_json()["validationResults"] if result["code"] == "E008")
    assert e008["field"] == "startTime"
    assert repo.find_header(USER_ID, 2026, 7)["status"] == "draft"
    assert repo.find_header(USER_ID, 2026, 7)["updated_at"] == "base"
    assert repo.validation_results == {}


def test_validate_monthly_returns_validation_results(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.post(
        "/api/attendance/monthly/validate",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": None,
        },
    )

    assert response.status_code == 400
    body = response.get_json()
    assert body["success"] is False
    assert len(body["validationResults"]) > 0
    assert repo.find_header(USER_ID, 2026, 7) is None
    assert repo.validation_results == {}


def test_submit_success_calculates_midnight_summary_and_status(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "draft",
        "updated_at": "base",
    })
    weekday_days = [
        item
        for item in HolidayCalendarService(repo).days_for_month(2026, 7)
        if item["holiday_flag"] == 0
    ]
    for item in weekday_days:
        is_midnight_shift = item["attendance_day"] == 1
        repo.create_daily_record({
            "monthly_header_id": header["id"],
            "attendance_day": item["attendance_day"],
            "day_of_week": item["day_of_week"],
            "holiday_flag": item["holiday_flag"],
            "start_time": "21:00" if is_midnight_shift else "09:00",
            "end_time": "06:00" if is_midnight_shift else "18:00",
            "break_minutes": 60,
            "actual_work_minutes": None,
            "work_type_code": "ｼﾌﾄ" if is_midnight_shift else "",
            "work_description": "夜間作業" if is_midnight_shift else "作業",
            "late_early_minutes": None,
            "break_intervals": [{"start_time": "23:00", "end_time": "00:00"}] if is_midnight_shift else [],
            "midnight_minutes": 0,
            "warning_flag": False,
        })

    response = client.post(
        "/api/attendance/monthly/submit",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": "base",
        },
    )

    assert response.status_code == 200
    body = response.get_json()
    midnight_row = next(row for row in body["rows"] if row["attendanceDay"] == 1)
    assert body["success"] is True
    assert body["header"]["status"] == "submitted"
    assert body["header"]["completionLabel"] == "完了*"
    assert midnight_row["actualWorkMinutes"] == 480
    assert midnight_row["midnightMinutes"] == 360
    assert body["summary"]["totalWorkDays"] == float(len(weekday_days))
    assert body["summary"]["totalActualWorkMinutes"] == len(weekday_days) * 480
    assert body["summary"]["midnightMinutes"] == 360
    assert repo.validation_results == {}


def test_submit_returns_e009_and_keeps_e012_unimplemented(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "draft",
        "updated_at": "base",
    })
    repo.create_daily_record({
        "monthly_header_id": header["id"],
        "attendance_day": 4,
        "day_of_week": "土",
        "holiday_flag": 1,
        "start_time": None,
        "end_time": None,
        "break_minutes": None,
        "actual_work_minutes": None,
        "work_type_code": "欠勤",
        "work_description": None,
        "late_early_minutes": None,
        "midnight_minutes": 0,
        "warning_flag": False,
    })

    response = client.post(
        "/api/attendance/monthly/submit",
        json={
            "userId": USER_ID,
            "targetYear": 2026,
            "targetMonth": 7,
            "baseUpdatedAt": "base",
        },
    )

    assert response.status_code == 400
    codes = {result["code"] for result in response.get_json()["validationResults"]}
    assert "E009" in codes
    assert "E012" not in codes


def test_holiday_service_applies_substitute_holiday_and_workday_override():
    class HolidayRepo:
        def find_holidays(self):
            return [{"holiday_date": "2026-07-05", "holiday_name": "祝日", "holiday_flag": 2}]

        def find_workday_overrides(self):
            return [{"work_date": "2026-07-07", "override_type": "workday", "holiday_flag": 4}]

    days = HolidayCalendarService(HolidayRepo()).days_for_month(2026, 7)
    by_day = {item["attendance_day"]: item for item in days}

    assert by_day[5]["holiday_flag"] == 2
    assert by_day[6]["holiday_flag"] == 2
    assert by_day[7]["holiday_flag"] == 4


def test_holidays_are_listed(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.get("/api/attendance/holidays?targetYear=2026&targetMonth=7")

    assert response.status_code == 200
    body = response.get_json()
    by_day = {item["attendance_day"]: item for item in body["holidays"]}
    assert body["success"] is True
    assert len(body["holidays"]) == 31
    assert by_day[20]["holiday_flag"] == 2


def test_holiday_service_seeds_default_japanese_holidays_only_when_year_is_empty():
    class EmptyHolidayRepo:
        def __init__(self):
            self.holidays = []

        def find_holidays(self):
            return [dict(row) for row in self.holidays]

        def find_holidays_by_year(self, target_year):
            prefix = f"{int(target_year):04d}-"
            return [dict(row) for row in self.holidays if row["holiday_date"].startswith(prefix)]

        def create_holiday(self, holiday):
            self.holidays.append(dict(holiday))
            return dict(holiday)

        def find_workday_overrides(self):
            return []

    repo = EmptyHolidayRepo()

    holidays = HolidayCalendarService(repo).holidays_for_year(2026)
    dates = {holiday["holidayDate"] for holiday in holidays}

    assert "2026-01-01" in dates
    assert "2026-05-06" in dates
    assert len(repo.holidays) == len(holidays)


def test_holiday_service_seeds_rows_with_holiday_masters_db_columns():
    repo = StrictHolidaySchemaRepository()

    holidays = HolidayCalendarService(repo).holidays_for_year(2026)
    stored = repo.holidays[0]

    assert holidays
    assert StrictHolidaySchemaRepository.REQUIRED_HOLIDAY_COLUMNS.issubset(stored)
    assert stored["id"].startswith("H")
    assert len(stored["id"]) == 20


def test_holiday_service_does_not_create_second_substitute_from_default_substitute():
    class EmptyHolidayRepo:
        def __init__(self):
            self.holidays = []

        def find_holidays(self):
            return [dict(row) for row in self.holidays]

        def find_holidays_by_year(self, target_year):
            prefix = f"{int(target_year):04d}-"
            return [dict(row) for row in self.holidays if row["holiday_date"].startswith(prefix)]

        def create_holiday(self, holiday):
            self.holidays.append(dict(holiday))
            return dict(holiday)

        def find_workday_overrides(self):
            return []

    service = HolidayCalendarService(EmptyHolidayRepo())
    service.holidays_for_year(2026)

    may_days = service.days_for_month(2026, 5)
    by_day = {day["attendance_day"]: day for day in may_days}

    assert by_day[6]["holiday_flag"] == 2
    assert by_day[7]["holiday_flag"] == 0


def test_holiday_service_does_not_seed_defaults_when_year_already_has_data():
    class ExistingHolidayRepo:
        def __init__(self):
            self.holidays = [{"holiday_date": "2026-07-20", "holiday_name": "custom", "holiday_flag": 2}]
            self.created = []

        def find_holidays(self):
            return [dict(row) for row in self.holidays]

        def find_holidays_by_year(self, target_year):
            prefix = f"{int(target_year):04d}-"
            return [dict(row) for row in self.holidays if row["holiday_date"].startswith(prefix)]

        def create_holiday(self, holiday):
            self.created.append(dict(holiday))
            self.holidays.append(dict(holiday))
            return dict(holiday)

        def find_workday_overrides(self):
            return []

    repo = ExistingHolidayRepo()

    holidays = HolidayCalendarService(repo).holidays_for_year(2026)

    assert holidays == [{"holidayDate": "2026-07-20", "holidayName": "custom", "holidayFlag": 2}]
    assert repo.created == []


def test_holiday_settings_api_adds_updates_and_deletes_holidays(monkeypatch):
    client, repo = _client(monkeypatch)

    create_response = client.put(
        "/api/attendance/holiday-settings",
        json={"holidayDate": "2026-07-21", "holidayName": "会社休日", "holidayFlag": 2},
    )
    update_response = client.put(
        "/api/attendance/holiday-settings",
        json={"holidayDate": "2026-07-21", "holidayName": "変更休日", "holidayFlag": 2},
    )
    delete_response = client.delete("/api/attendance/holiday-settings/2026-07-21")

    assert create_response.status_code == 200
    assert update_response.status_code == 200
    assert update_response.get_json()["holiday"]["holidayName"] == "変更休日"
    assert delete_response.status_code == 200
    assert repo.find_holiday_by_date("2026-07-21") is None


def test_unlock_returns_validated_or_submitted_to_draft(monkeypatch):
    client, repo = _client(monkeypatch)
    header = repo.create_header({
        "user_id": USER_ID,
        "employee_no": EMPLOYEE_ID,
        "employee_name": "山田 太郎",
        "targetYear": 2026,
        "targetMonth": 7,
        "status": "submitted",
        "updated_at": "base",
        "updated_by": "OLD",
    })
    legacy_validation_results = [{
        "code": "E006",
        "severity": "error",
        "attendance_day": 1,
        "field": "work_description",
        "message": "error",
    }]
    repo.validation_results[header["id"]] = [dict(item) for item in legacy_validation_results]

    response = client.post(
        "/api/attendance/monthly/unlock",
        json={"userId": USER_ID, "targetYear": 2026, "targetMonth": 7, "baseUpdatedAt": "base"},
    )

    assert response.status_code == 200
    unlocked = repo.find_header(USER_ID, 2026, 7)
    assert unlocked["status"] == "draft"
    assert unlocked["updated_by"] == EMPLOYEE_ID
    assert repo.validation_results[header["id"]] == legacy_validation_results

    repo.update_header(header["id"], {"status": "approved", "updated_at": "approved"})
    denied = client.post(
        "/api/attendance/monthly/unlock",
        json={"userId": USER_ID, "targetYear": 2026, "targetMonth": 7, "baseUpdatedAt": "approved"},
    )

    assert denied.status_code == 409


def test_normal_work_time_is_returned(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.get(f"/api/attendance/normal-work-time?userId={USER_ID}")

    assert response.status_code == 200
    body = response.get_json()
    assert body["success"] is True
    assert body["normalWorkTime"][0]["userId"] == USER_ID
    assert body["normalWorkTime"][0]["effectiveFromDay"] == 1
    assert body["normalWorkTime"][0]["effectiveToDay"] == 31
    assert body["normalWorkTime"][0]["startTime"] == "09:00"
    assert body["normalWorkTime"][0]["endTime"] == "18:00"


def test_normal_work_time_zero_settings_are_returned(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal = []

    response = client.get(f"/api/attendance/normal-work-time?userId={USER_ID}")

    assert response.status_code == 200
    assert response.get_json()["normalWorkTime"] == []


def test_normal_work_time_multiple_periods_are_returned_sorted(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal = [
        {
            "id": "n2",
            "user_id": USER_ID,
            "effective_from_day": 16,
            "effective_to_day": 31,
            "start_time": "08:30",
            "end_time": "17:30",
            "break_minutes": 60,
        },
        {
            "id": "n1",
            "user_id": USER_ID,
            "effective_from_day": 1,
            "effective_to_day": 15,
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
        },
    ]

    response = client.get(f"/api/attendance/normal-work-time?userId={USER_ID}")

    assert response.status_code == 200
    assert [item["id"] for item in response.get_json()["normalWorkTime"]] == ["n1", "n2"]


def test_normal_work_time_can_be_created(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal = []

    response = client.put(
        "/api/attendance/normal-work-time",
        json={
            "userId": USER_ID,
            "normalWorkTime": [
                {
                    "effectiveFromDay": 1,
                    "effectiveToDay": 31,
                    "startTime": "08:30",
                    "endTime": "17:30",
                    "breakMinutes": 60,
                },
            ],
        },
    )

    assert response.status_code == 200
    body = response.get_json()
    assert body["success"] is True
    assert body["message"] == "通常勤務時間を保存しました。"
    assert len(body["normalWorkTime"]) == 1
    assert body["normalWorkTime"][0]["startTime"] == "08:30"
    assert repo.normal[0]["id"] == "n1"
    assert repo.normal[0]["created_by"] == EMPLOYEE_ID
    assert repo.normal[0]["updated_by"] == EMPLOYEE_ID


def test_normal_work_time_can_be_updated(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal[0]["created_by"] = "ORIGINAL"

    response = client.put(
        "/api/attendance/normal-work-time",
        json={
            "userId": USER_ID,
            "normalWorkTime": [
                {
                    "id": "n1",
                    "effectiveFromDay": 1,
                    "effectiveToDay": 31,
                    "startTime": "08:30",
                    "endTime": "17:30",
                    "breakMinutes": 60,
                },
            ],
        },
    )

    assert response.status_code == 200
    assert repo.normal[0]["start_time"] == "08:30"
    assert repo.normal[0]["updated_by"] == EMPLOYEE_ID
    assert repo.normal[0]["created_by"] == "ORIGINAL"


def test_normal_work_time_can_be_deleted(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.delete("/api/attendance/normal-work-time/n1")

    assert response.status_code == 200
    assert response.get_json()["message"] == "通常勤務時間設定を削除しました。"
    assert repo.normal == []


def test_normal_work_time_accepts_full_month_range(monkeypatch):
    client, repo = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={
            "userId": USER_ID,
            "normalWorkTime": [
                {
                    "id": "n1",
                    "effectiveFromDay": 1,
                    "effectiveToDay": 31,
                    "startTime": "09:00",
                    "endTime": "18:00",
                    "breakMinutes": 0,
                },
            ],
        },
    )

    assert response.status_code == 200
    assert repo.normal[0]["effective_from_day"] == 1
    assert repo.normal[0]["effective_to_day"] == 31
    assert repo.normal[0]["break_minutes"] == 0


def test_normal_work_time_rejects_start_day_zero(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=0)]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["field"] == "effectiveFromDay"


def test_normal_work_time_rejects_end_day_thirty_two(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveToDay=32)]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["field"] == "effectiveToDay"


def test_normal_work_time_rejects_start_day_after_end_day(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=20, effectiveToDay=10)]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["field"] == "effectivePeriod"


def test_normal_work_time_rejects_negative_break_minutes(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(breakMinutes=-1)]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["field"] == "breakMinutes"


def test_normal_work_time_rejects_invalid_time_format(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(startTime="9:00")]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["field"] == "startTime"


def test_normal_work_time_rejects_end_time_not_after_start_time(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(startTime="18:00", endTime="09:00")]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["field"] == "endTime"


def test_normal_work_time_rejects_same_period_overlap(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=1, effectiveToDay=31)]},
    )

    assert response.status_code == 400
    assert response.get_json()["validationResults"][0]["message"] == "通常勤務時間の適用期間が既存の設定と重複しています。期間を確認してください。"


def test_normal_work_time_rejects_partial_overlap(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal[0]["effective_to_day"] = 15

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=10, effectiveToDay=20)]},
    )

    assert response.status_code == 400


def test_normal_work_time_rejects_containing_period(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal[0]["effective_from_day"] = 10
    repo.normal[0]["effective_to_day"] = 20

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=1, effectiveToDay=31)]},
    )

    assert response.status_code == 400


def test_normal_work_time_rejects_contained_period(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=10, effectiveToDay=20)]},
    )

    assert response.status_code == 400


def test_normal_work_time_accepts_adjacent_period(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal[0]["effective_to_day"] = 15

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=16, effectiveToDay=31)]},
    )

    assert response.status_code == 200
    assert len(repo.normal) == 2


def test_normal_work_time_accepts_gap_period(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal[0]["effective_to_day"] = 15

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(effectiveFromDay=20, effectiveToDay=31)]},
    )

    assert response.status_code == 200
    assert len(repo.normal) == 2


def test_normal_work_time_update_excludes_itself_from_overlap(monkeypatch):
    client, repo = _client(monkeypatch)
    repo.normal.append({
        "id": "n2",
        "user_id": USER_ID,
        "effective_from_day": 16,
        "effective_to_day": 31,
        "start_time": "08:30",
        "end_time": "17:30",
        "break_minutes": 60,
    })
    repo.normal[0]["effective_to_day"] = 15

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": USER_ID, "normalWorkTime": [normal_setting_payload(id="n1", effectiveFromDay=1, effectiveToDay=15)]},
    )

    assert response.status_code == 200


def test_normal_work_time_rejects_other_user_operation(monkeypatch):
    client, _ = _client(monkeypatch)

    response = client.put(
        "/api/attendance/normal-work-time",
        json={"userId": OTHER_USER_ID, "normalWorkTime": []},
    )

    assert response.status_code == 403


def test_submit_uses_normal_work_time_matching_attendance_day():
    service = AttendanceValidationService()
    normal = [
        {
            "effective_from_day": 1,
            "effective_to_day": 15,
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
        },
        {
            "effective_from_day": 16,
            "effective_to_day": 31,
            "start_time": "08:30",
            "end_time": "17:30",
            "break_minutes": 60,
        },
    ]

    results, _ = service.validate_submit(
        2026,
        7,
        [row(16, "", start="08:30", end="17:30", rest="60", content="作業")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert results == []


def test_submit_errors_when_normal_work_time_is_not_configured_for_day():
    service = AttendanceValidationService()
    normal = [
        {
            "effective_from_day": 20,
            "effective_to_day": 31,
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
        },
    ]

    results, _ = service.validate_submit(
        2026,
        7,
        [row(19, "", start="09:00", end="18:00", rest="60", content="作業")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert {
        "code": "E001",
        "attendance_day": 19,
        "field": "normal_work_time",
    }.items() <= results[0].items()


def test_submit_errors_when_multiple_normal_work_time_settings_match_day():
    service = AttendanceValidationService()
    normal = [
        {
            "effective_from_day": 1,
            "effective_to_day": 20,
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
        },
        {
            "effective_from_day": 10,
            "effective_to_day": 31,
            "start_time": "09:00",
            "end_time": "18:00",
            "break_minutes": 60,
        },
    ]

    results, _ = service.validate_submit(
        2026,
        7,
        [row(10, "", start="09:00", end="18:00", rest="60", content="作業")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert results[0]["code"] == "NORMAL_WORK_TIME_MULTIPLE"


def test_monthly_header_insert_values_match_column_lengths(monkeypatch):
    _client(monkeypatch)
    service = attendance_monthly_service.AttendanceMonthlyService()

    header = service._new_header(UUID_USER_ID, 2026, 7, EMPLOYEE_ID)

    assert len(header["id"]) == 20
    assert len(header["user_id"]) == 36
    assert header["target_year"] == 2026
    assert header["target_month"] == 7
    assert len(header["status"]) == 5
    assert len(header["created_by"]) == len(EMPLOYEE_ID)
    assert len(header["updated_by"]) == len(EMPLOYEE_ID)
    assert len(header["created_by"]) <= 20
    assert len(header["updated_by"]) <= 20


def test_attendance_monthly_headers_user_id_schema_allows_uuid():
    schema_path = Path(__file__).resolve().parents[1] / "db/schema/005_attendance.sql"
    schema = schema_path.read_text(encoding="utf-8")
    monthly_header_schema = schema.split("create table if not exists attendance_daily_records", 1)[0]

    assert "user_id text not null" in monthly_header_schema
    assert "alter column user_id type text" in monthly_header_schema
    assert "user_id character varying(20)" not in monthly_header_schema


def test_validation_service_returns_required_errors_by_field():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, _ = service.validate_submit(2026, 7, [row(3, "")], normal, set(ACTIVE_WORK_TYPES))

    required = {
        (result["attendance_day"], result["field"], result["message"])
        for result in results
        if result["message"] == "必須です。"
    }
    assert (3, "start_time", "必須です。") in required
    assert (3, "end_time", "必須です。") in required
    assert (3, "break_minutes", "必須です。") not in required
    assert (3, "work_description", "必須です。") not in required

    start_results, _ = service.validate_submit(
        2026,
        7,
        [row(3, "", start="09:00", end="18:00", rest="60")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    start_required = {
        (result["attendance_day"], result["field"], result["message"])
        for result in start_results
        if result["message"] == "必須です。"
    }
    assert (3, "work_description", "必須です。") in start_required


def test_validation_service_requires_work_description_for_blank_holiday_work_time_by_vba():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    for holiday_flag in (1, 2, 3):
        results, _ = service.validate_submit(
            2026,
            7,
            [row(holiday_flag, "", holiday=holiday_flag, start="09:00", end="18:00", rest="60")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )
        assert {
            "code": "E006",
            "attendance_day": holiday_flag,
            "field": "work_description",
            "message": "必須です。",
        }.items() <= results[0].items()

        no_start_results, _ = service.validate_submit(
            2026,
            7,
            [row(holiday_flag, "", holiday=holiday_flag, end="18:00", rest="60")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )
        assert "E006" not in {result["code"] for result in no_start_results}


def test_validation_service_returns_time_order_error():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, _ = service.validate_save_business(
        [row(3, "", start="18:00", end="09:00", rest="60", content="作業")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert any({
        "attendance_day": 3,
        "field": "end_time",
        "message": "出勤時刻より前です。",
    }.items() <= result.items() for result in results)


def test_validation_service_returns_numeric_range_error():
    service = AttendanceValidationService()

    results = service.validate_save(
        2026,
        7,
        [row(3, "", start="09:00", end="18:00", rest="60", content="作業", late="1000")],
        set(ACTIVE_WORK_TYPES),
    )

    assert results[0]["field"] == "late_early_minutes"
    assert results[0]["message"] == "-999.5以上999.5以下の数値で入力してください。"


def test_validation_service_returns_multiple_rows_and_same_row_multiple_errors():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, _ = service.validate_submit(2026, 7, [row(3, ""), row(5, "")], normal, set(ACTIVE_WORK_TYPES))

    assert {result["attendance_day"] for result in results} >= {3, 5}
    day3_fields = {result["field"] for result in results if result["attendance_day"] == 3}
    assert {"start_time", "end_time"}.issubset(day3_fields)
    assert "break_minutes" not in day3_fields


def test_validation_service_returns_no_error_for_valid_input():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, _ = service.validate_submit(
        2026,
        7,
        [row(3, "", start="09:00", end="18:00", rest="60", content="作業")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert results == []


def test_validation_service_requires_late_minutes_to_match_start_difference():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    ok_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "遅刻", start="09:30", end="18:00", rest="60", content="work", late="30")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    short_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "遅刻", start="09:45", end="18:00", rest="60", content="work", late="30")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    long_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "遅刻", start="10:00", end="18:00", rest="60", content="work", late="30")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert "E004" not in {result["code"] for result in ok_results}
    assert "E004" in {result["code"] for result in short_results}
    assert "E004" in {result["code"] for result in long_results}


def test_validation_service_allows_early_adjusted_end_at_or_after_normal_end():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "17:00",
        "break_minutes": 60,
    }]

    before_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "早退", start="09:00", end="14:59", rest="60", content="work", late="120")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    equal_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "早退", start="09:00", end="15:00", rest="60", content="work", late="120")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    after_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "早退", start="09:00", end="15:01", rest="60", content="work", late="120")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    break_adjusted_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "早退", start="09:00", end="14:00", rest="0", content="work", late="120")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    blank_break_adjusted_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "早退", start="09:00", end="14:00", rest="", content="work", late="120")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert "E005" in {result["code"] for result in before_results}
    assert "E005" not in {result["code"] for result in equal_results}
    assert "E005" not in {result["code"] for result in after_results}
    assert "E005" not in {result["code"] for result in break_adjusted_results}
    assert "E005" not in {result["code"] for result in blank_break_adjusted_results}


def test_validation_service_requires_back_half_leave_end_to_equal_normal_end():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "17:00",
        "break_minutes": 60,
    }]

    before_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "後休", start="09:00", end="16:59", rest="60", content="work")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    equal_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "後休", start="09:00", end="17:00", rest="60", content="work")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )
    after_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "後休", start="09:00", end="17:01", rest="60", content="work")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert "E005" in {result["code"] for result in before_results}
    assert "E005" not in {result["code"] for result in equal_results}
    assert "E005" in {result["code"] for result in after_results}


def test_validation_service_checks_holiday_work_359_360_361_minute_boundaries():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    for holiday_flag in (1, 2, 3):
        error_results, _ = service.validate_submit(
            2026,
            7,
            [row(4, "休出", holiday=holiday_flag, start="09:00", end="14:59", rest="0", content="work")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )
        boundary_results, _ = service.validate_submit(
            2026,
            7,
            [row(4, "休出", holiday=holiday_flag, start="09:00", end="15:00", rest="0", content="work")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )
        over_results, _ = service.validate_submit(
            2026,
            7,
            [row(4, "休出", holiday=holiday_flag, start="09:00", end="15:01", rest="0", content="work")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )

        assert "E011" in {result["code"] for result in error_results}
        assert "E011" not in {result["code"] for result in boundary_results}
        assert "E011" not in {result["code"] for result in over_results}

    weekday_results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "休出", holiday=0, start="09:00", end="18:00", rest="60", content="work")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert "E011" in {result["code"] for result in weekday_results}


def test_validation_service_covers_documented_codes_except_e012():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    scenarios = [
        ("E001", [row("2026-07-01", "", start="09:00", end="18:00", rest="60", content="作業")], []),
        ("E003", [row("2026-07-01", "", start="09:00", end="09:07", rest="0", content="作業")], normal),
        ("E004", [row("2026-07-01", "", start="10:00", end="18:00", rest="60", content="作業")], normal),
        ("E005", [row("2026-07-01", "", start="09:00", end="17:00", rest="60", content="作業")], normal),
        ("E006", [row("2026-07-01", "", start="09:00", end="18:00", rest="60")], normal),
        ("E007", [row("2026-07-01", "")], normal),
        ("E008", [row("2026-07-01", "欠勤", start="09:00")], normal),
        ("E009", [row("2026-07-04", "欠勤", holiday=1)], normal),
        ("E010", [row("2026-07-04", "有休", holiday=1, start="09:00", end="18:00", rest="60")], normal),
        ("E011", [row("2026-07-01", "休出", start="09:00", end="18:00", rest="60", content="作業")], normal),
        ("E013", [row("2026-07-01", "振休", start="09:00", end="14:00", rest="0", content="作業")], normal),
        ("E014", [row("2026-07-01", "振休", start="09:00", end="17:00", rest="60", content="作業")], normal),
        ("E015", [row("2026-07-01", "", start="09:00", end="18:00", rest="0", content="作業")], normal),
        ("E016", [row("2026-07-01", "遅刻", start="10:00", end="18:00", rest="60", content="作業")], normal),
        ("E017", [row("2026-07-01", "遅刻", start="10:00", end="18:00", rest="60", content="作業", late="15")], normal),
        ("E018", [row("2026-07-01", "不正", start="09:00", end="18:00", rest="60", content="作業")], normal),
    ]

    for expected_code, rows, settings in scenarios:
        results, _ = service.validate_submit(2026, 7, rows, settings, set(ACTIVE_WORK_TYPES))
        codes = {result["code"] for result in results}
        assert expected_code in codes
        assert "E012" not in codes

    assert service.validate_save(2026, 7, [row(32, "")], set(ACTIVE_WORK_TYPES)) == []
    assert {
        result["code"]
        for result in service.validate_save(
            2026,
            7,
            [row(32, "", content="入力あり")],
            set(ACTIVE_WORK_TYPES),
        )
    } == {"E002"}
    assert {result["code"] for result in service.validate_save(0, 13, [row("2026-07-01", "")], set(ACTIVE_WORK_TYPES))} == {"E019", "E020"}


def test_validation_service_e008_matches_vba_start_hour_rule_on_submit():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    cases = [
        ("欠勤", "09:00", "", "", True),
        ("振予", "09:00", "", "", True),
        ("休業", "09:00", "", "", True),
        ("欠勤", "", "18:00", "", False),
        ("欠勤", "", "", "0", False),
        ("欠勤", "", "", "", False),
        ("", "09:00", "18:00", "60", False),
    ]

    for work_type, start_time, end_time, break_minutes, expects_e008 in cases:
        results, _ = service.validate_submit(
            2026,
            7,
            [row(
                1,
                work_type,
                start=start_time,
                end=end_time,
                rest=break_minutes,
                content="作業" if work_type in {"振予", "休業"} or work_type == "" else "",
            )],
            normal,
            set(ACTIVE_WORK_TYPES),
        )

        e008_results = [result for result in results if result["code"] == "E008"]
        assert bool(e008_results) is expects_e008, (work_type, start_time, end_time, break_minutes)
        if expects_e008:
            assert e008_results[0]["field"] == "start_time"


def test_validation_service_applies_e015_to_vba_break_checked_work_types():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    break_checked_work_types = [
        "",
        WORK_TYPE_ROWS[0][0],
        WORK_TYPE_ROWS[1][0],
        WORK_TYPE_ROWS[2][0],
        WORK_TYPE_ROWS[3][0],
        WORK_TYPE_ROWS[4][0],
        WORK_TYPE_ROWS[8][0],
        WORK_TYPE_ROWS[9][0],
        WORK_TYPE_ROWS[10][0],
        WORK_TYPE_ROWS[11][0],
    ]

    for index, work_type in enumerate(break_checked_work_types, start=1):
        results, _ = service.validate_submit(
            2026,
            7,
            [row(index, work_type, start="09:00", end="18:01", rest="60", content="work")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )

        assert "E015" in {result["code"] for result in results}, work_type


def test_validation_service_uses_e017_warning_for_comp_leave_break_shortage_by_vba():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, calculated_rows = service.validate_submit(
        2026,
        7,
        [row(1, WORK_TYPE_ROWS[5][0], start="09:00", end="18:01", rest="60", content="work")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    e017 = [result for result in results if result["code"] == "E017"]
    assert len(e017) == 1
    assert {
        "severity": "warning",
        "attendance_day": 1,
        "field": "break_minutes",
        "message": "基準の休憩時間に達していません。",
    }.items() <= e017[0].items()
    assert "E015" not in {result["code"] for result in results}
    assert calculated_rows[0]["warning_flag"] is True


def test_validation_service_does_not_apply_e015_to_vba_non_break_checked_work_types():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    for index, work_type in enumerate(
        [WORK_TYPE_ROWS[6][0], WORK_TYPE_ROWS[7][0], WORK_TYPE_ROWS[12][0]],
        start=1,
    ):
        results, _ = service.validate_submit(
            2026,
            7,
            [row(index, work_type, start="09:00", end="18:01", rest="0", content="work")],
            normal,
            set(ACTIVE_WORK_TYPES),
        )

        assert "E015" not in {result["code"] for result in results}, work_type


def test_validation_service_checks_actual_work_minutes_five_minute_boundaries():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, calculated_rows = service.validate_submit(
        2026,
        7,
        [
            row(1, WORK_TYPE_ROWS[11][0], start="09:00", end="09:04", rest="0", content="work"),
            row(2, WORK_TYPE_ROWS[11][0], start="09:00", end="09:05", rest="0", content="work"),
            row(3, WORK_TYPE_ROWS[11][0], start="09:00", end="09:06", rest="0", content="work"),
        ],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    codes_by_day = {}
    for result in results:
        codes_by_day.setdefault(result["attendance_day"], set()).add(result["code"])
    rows_by_day = {row_data["attendance_day"]: row_data for row_data in calculated_rows}

    assert "E003" in codes_by_day[1]
    assert "E003" not in codes_by_day[2]
    assert "WARNING_15_MINUTES" in codes_by_day[2]
    assert rows_by_day[2]["warning_flag"] is True
    assert "E003" in codes_by_day[3]


@pytest.mark.parametrize(
    ("start_time", "end_time", "actual_minutes", "expected_results"),
    [
        pytest.param("09:00", "17:00", 420, [], id="E003-BE-P-001"),
        pytest.param("09:00", "17:05", 425, [("WARNING_15_MINUTES", "warning")], id="E003-BE-P-006"),
        pytest.param("09:00", "17:07", 427, [("E003", "error")], id="E003-BE-P-008"),
        pytest.param("09:00", "17:10", 430, [("WARNING_15_MINUTES", "warning")], id="E003-BE-P-011"),
        pytest.param("09:00", "17:13", 433, [("E003", "error")], id="E003-BE-P-014"),
        pytest.param("09:00", "17:15", 435, [], id="E003-BE-P-016"),
        pytest.param("09:02", "17:02", 420, [], id="E003-BE-P-021"),
    ],
)
def test_validation_service_preserves_submit_e003_required_cases(
    monkeypatch, start_time, end_time, actual_minutes, expected_results
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    shift = row(
        "2026-10-01", "ｼﾌﾄ", holiday=0, start=start_time, end=end_time, rest="60", content="開発"
    )
    shift["week_holiday_flag"] = True

    # Check Web's calculation and inject the H/I fixture specified for the rule test.
    assert service.work_time.actual_work_minutes(start_time, end_time, "60") == actual_minutes
    monkeypatch.setattr(
        service.work_time,
        "actual_work_minutes",
        lambda _start, _end, _break_minutes: actual_minutes,
    )
    results, calculated_rows = service.validate_submit(
        2026, 10, [shift], normal, set(ACTIVE_WORK_TYPES)
    )

    assert [record["actual_work_minutes"] for record in calculated_rows] == [actual_minutes]
    e003_results = [
        (result["code"], result["severity"])
        for result in results
        if result["code"] in {"E003", "WARNING_15_MINUTES"}
    ]
    assert e003_results == expected_results
    assert calculated_rows[0]["warning_flag"] is (
        ("WARNING_15_MINUTES", "warning") in expected_results
    )


@pytest.mark.parametrize(
    "excel_actual_minutes",
    [pytest.param(None, id="E003-BE-P-022")],
)
def test_validation_service_defers_submit_e003_when_end_time_is_missing(
    monkeypatch, excel_actual_minutes
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    incomplete_work = row(
        "2026-10-01", "", holiday=0, start="09:00", end=None, rest="60", content="開発"
    )
    incomplete_work["week_holiday_flag"] = True
    calculate_actual_minutes = service.work_time.actual_work_minutes

    def supply_excel_actual_minutes(start_time, end_time, break_minutes):
        assert (start_time, end_time, break_minutes) == ("09:00", None, "60")
        # Supply Excel's blank H/I after checking the real calculation for this input.
        assert calculate_actual_minutes(start_time, end_time, break_minutes) is excel_actual_minutes
        return excel_actual_minutes

    monkeypatch.setattr(service.work_time, "actual_work_minutes", supply_excel_actual_minutes)
    results, calculated_rows = service.validate_submit(
        2026, 10, [incomplete_work], normal, set(ACTIVE_WORK_TYPES)
    )

    assert [record["actual_work_minutes"] for record in calculated_rows] == [excel_actual_minutes]
    assert not {"E003", "WARNING_15_MINUTES"} & {result["code"] for result in results}
    assert calculated_rows[0]["warning_flag"] is False


@pytest.mark.parametrize(
    ("code", "validator_name", "expected_results"),
    [
        pytest.param(
            "E007", "_validate_normal_required_time_fields", [("error", "end_time")],
            id="E007-BE-P-004",
        ),
        pytest.param("E005", "_validate_end_not_before", [], id="E005-BE-P-061"),
    ],
)
def test_validation_service_checks_submit_rules_for_missing_end_time(
    monkeypatch, code, validator_name, expected_results
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    incomplete_work = row(
        "2026-10-01", "", holiday=0, start="09:00", end=None, rest="60", content="開発"
    )
    incomplete_work["week_holiday_flag"] = True

    # Excel supplies blank H/I for both rule tests.
    calculate_actual = Mock(return_value=None)
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate_actual)
    validator = Mock(wraps=getattr(service, validator_name))
    monkeypatch.setattr(service, validator_name, validator)

    results, calculated_rows = service.validate_submit(
        2026, 10, [incomplete_work], normal, set(ACTIVE_WORK_TYPES)
    )

    calculate_actual.assert_called_once_with("09:00", None, "60")
    validator.assert_called_once()
    assert [record["actual_work_minutes"] for record in calculated_rows] == [None]
    matching_results = [
        (result["severity"], result["field"])
        for result in results
        if result["code"] == code
    ]
    assert matching_results == expected_results


@pytest.mark.parametrize(
    ("start_time", "end_time", "required_fields"),
    [
        pytest.param("09:00", None, {"end_time"}, id="missing-end-time"),
    ],
)
def test_validation_service_checks_required_times_when_actual_work_cannot_be_calculated(
    start_time, end_time, required_fields
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    results, calculated_rows = service.validate_submit(
        2026,
        7,
        [row(1, "", start=start_time, end=end_time, rest="60", content="作業")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert [record["actual_work_minutes"] for record in calculated_rows] == [None]
    assert calculated_rows[0]["warning_flag"] is False
    assert not {"E003", "WARNING_15_MINUTES"} & {result["code"] for result in results}
    assert {
        (result["field"], result["severity"])
        for result in results
        if result["code"] == "E007"
    } == {(field, "error") for field in required_fields}


@pytest.mark.parametrize(
    ("end_time", "actual_minutes", "expected_result"),
    [
        pytest.param("15:55", 355, ("E013", "error"), id="E013-BE-P-001"),
        pytest.param("16:00", 360, ("E014", "warning"), id="E013-BE-P-002"),
        pytest.param("16:05", 365, ("E014", "warning"), id="E013-BE-P-003"),
    ],
)
def test_validation_service_checks_comp_leave_six_hour_boundaries(
    monkeypatch, end_time, actual_minutes, expected_result
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    comp_leave = row(
        "2026-10-01",
        "振休",
        holiday=0,
        start="09:00",
        end=end_time,
        rest="60",
        content="開発",
    )
    comp_leave["week_holiday_flag"] = True

    # Keep the original check through the calculation and inject Excel's H/I value.
    assert service.work_time.actual_work_minutes("09:00", end_time, "60") == actual_minutes
    monkeypatch.setattr(
        service.work_time,
        "actual_work_minutes",
        lambda _start, _end, _break_minutes: actual_minutes,
    )
    results, calculated_rows = service.validate_submit(
        2026,
        10,
        [comp_leave],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert [record["actual_work_minutes"] for record in calculated_rows] == [actual_minutes]
    comp_leave_results = [
        (result["code"], result["severity"])
        for result in results
        if result["code"] in {"E013", "E014"}
    ]
    assert comp_leave_results == [expected_result]


def test_validation_service_checks_comp_leave_eight_hour_warning_boundaries():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, calculated_rows = service.validate_submit(
        2026,
        7,
        [
            row(1, WORK_TYPE_ROWS[5][0], start="09:00", end="17:45", rest="60", content="work"),
            row(2, WORK_TYPE_ROWS[5][0], start="09:00", end="18:00", rest="60", content="work"),
            row(3, WORK_TYPE_ROWS[5][0], start="09:00", end="18:15", rest="60", content="work"),
        ],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    results_by_day = {}
    for result in results:
        results_by_day.setdefault(result["attendance_day"], []).append(result)
    rows_by_day = {row_data["attendance_day"]: row_data for row_data in calculated_rows}

    assert any(result["code"] == "E014" and result["severity"] == "warning" for result in results_by_day[1])
    assert rows_by_day[1]["warning_flag"] is True
    assert "E014" not in {result["code"] for result in results_by_day.get(2, [])}
    assert rows_by_day[2]["warning_flag"] is False
    assert "E014" not in {result["code"] for result in results_by_day.get(3, [])}
    assert any(result["code"] == "E017" and result["severity"] == "warning" for result in results_by_day[3])
    assert rows_by_day[3]["warning_flag"] is True


@pytest.mark.parametrize(
    ("end_time", "break_minutes", "actual_minutes", "code", "field"),
    [
        pytest.param(
            "17:55", "60", 475, "E014", "actual_work_minutes", id="E014-BE-P-001"
        ),
        pytest.param(
            "18:00", "55", 485, "E017", "break_minutes", id="E017-BE-P-027"
        ),
    ],
)
def test_validation_service_returns_comp_leave_warning_on_submit(
    monkeypatch, end_time, break_minutes, actual_minutes, code, field
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    comp_leave = row(
        "2026-10-01", "振休", holiday=0, start="09:00", end=end_time,
        rest=break_minutes, content="開発",
    )
    comp_leave["week_holiday_flag"] = True

    # Verify the real calculation, then supply Excel's H/I fixture.
    assert service.work_time.actual_work_minutes("09:00", end_time, break_minutes) == actual_minutes
    calculate_actual = Mock(return_value=actual_minutes)
    monkeypatch.setattr(service.work_time, "actual_work_minutes", calculate_actual)

    results, calculated_rows = service.validate_submit(
        2026, 10, [comp_leave], normal, set(ACTIVE_WORK_TYPES)
    )

    calculate_actual.assert_called_once_with("09:00", end_time, break_minutes)
    assert [record["actual_work_minutes"] for record in calculated_rows] == [actual_minutes]
    matching_results = [
        (result["severity"], result["field"])
        for result in results
        if result["code"] == code
    ]
    assert matching_results == [("warning", field)]


@pytest.mark.parametrize("target_year,error", [
    pytest.param(0, True, id="E019-BE-C-004"),
    pytest.param(1, False, id="E019-BE-C-005"),
    pytest.param(3000, False, id="E019-BE-C-008"),
    pytest.param(3001, True, id="E019-BE-C-009"),
])
def test_validation_service_accepts_target_year_min_max_boundaries(target_year, error):
    service = AttendanceValidationService()
    results = service.validate_save(target_year, 10, [], set(ACTIVE_WORK_TYPES))
    assert [(r["code"], r["field"]) for r in results] == (
        [("E019", "target_year")] if error else []
    )


def test_validation_service_accepts_attendance_day_min_max_boundaries():
    service = AttendanceValidationService()

    for day in (1, 2, 30, 31):
        results = service.validate_save(
            2026,
            7,
            [row(day, "", start="09:00", end="18:00", rest="60", content="work")],
            set(ACTIVE_WORK_TYPES),
        )

        assert "E002" not in {result["code"] for result in results}


def test_validation_service_rejects_attendance_day_outside_boundaries():
    service = AttendanceValidationService()

    for day in (0, 32):
        results = service.validate_save(
            2026,
            7,
            [row(day, "", start="09:00", end="18:00", rest="60", content="work")],
            set(ACTIVE_WORK_TYPES),
        )

        assert {result["code"] for result in results} == {"E002"}
        assert results[0]["field"] == "attendance_day"


def test_validation_service_checks_break_minutes_db_boundaries():
    service = AttendanceValidationService()

    for break_minutes in ("0", "1", "60"):
        results = service.validate_save(
            2026,
            7,
            [row(1, "", start="09:00", end="18:00", rest=break_minutes, content="work")],
            set(ACTIVE_WORK_TYPES),
        )
        assert not [result for result in results if result["field"] == "break_minutes"]

    for break_minutes in ("-1", "1.5", "text"):
        results = service.validate_save(
            2026,
            7,
            [row(1, "", start="09:00", end="18:00", rest=break_minutes, content="work")],
            set(ACTIVE_WORK_TYPES),
        )
        assert "FORMAT_BREAK" in {result["code"] for result in results}


def test_validation_service_checks_late_early_minutes_numeric_boundaries():
    service = AttendanceValidationService()

    for late_early_minutes in ("-999.5", "-30", "-1", "0", "1", "15", "30", "60", "90", "999.5"):
        results = service.validate_save(
            2026,
            7,
            [
                row(
                    1,
                    "",
                    start="09:00",
                    end="18:00",
                    rest="60",
                    content="work",
                    late=late_early_minutes,
                )
            ],
            set(ACTIVE_WORK_TYPES),
        )
        assert not [result for result in results if result["field"] == "late_early_minutes"]

    for late_early_minutes in ("-1000", "1000", "text"):
        results = service.validate_save(
            2026,
            7,
            [
                row(
                    1,
                    "",
                    start="09:00",
                    end="18:00",
                    rest="60",
                    content="work",
                    late=late_early_minutes,
                )
            ],
            set(ACTIVE_WORK_TYPES),
        )
        assert "FORMAT_LATE_EARLY" in {result["code"] for result in results}

    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]
    for late_early_minutes in ("-15", "1", "15", "45", "75", "999.5"):
        results, _ = service.validate_save_business(
            [
                row(
                    1,
                    "遅刻",
                    start="09:00",
                    end="18:00",
                    rest="60",
                    content="work",
                    late=late_early_minutes,
                )
            ],
            normal,
            set(ACTIVE_WORK_TYPES),
        )
        assert "E017" in {result["code"] for result in results}


def test_validation_service_rejects_non_integer_year_and_month_types():
    service = AttendanceValidationService()

    for target_year in ("2026", 2026.0, True, None):
        results = service.validate_save(target_year, 7, [], set(ACTIVE_WORK_TYPES))
        assert "E019" in {result["code"] for result in results}

    for target_month in ("7", 7.0, True, None):
        results = service.validate_save(2026, target_month, [], set(ACTIVE_WORK_TYPES))
        assert "E020" in {result["code"] for result in results}


def test_validation_service_keeps_work_type_whitespace_for_e018():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, _ = service.validate_save_business(
        [row(1, " 遅刻 ", start="09:00", end="18:00", rest="60", content="work", late="30")],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert "E018" in {result["code"] for result in results}


def test_validation_service_excludes_holiday_flag_four_from_e007():
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    results, _ = service.validate_submit(
        2026,
        7,
        [row(1, "", holiday=4)],
        normal,
        set(ACTIVE_WORK_TYPES),
    )

    assert "E007" not in {result["code"] for result in results}


def test_validation_service_collects_day_and_format_errors_for_same_row():
    service = AttendanceValidationService()

    results = service.validate_save(
        2026,
        7,
        [row(32, "", start="9:00", content="work")],
        set(ACTIVE_WORK_TYPES),
    )

    assert {result["code"] for result in results} == {"E002", "FORMAT_TIME"}


def test_validation_service_save_skips_e001_when_all_rows_are_blank():
    service = AttendanceValidationService()

    results, calculated_rows = service.validate_save_business(
        [row(1, "")],
        [],
        set(ACTIVE_WORK_TYPES),
    )

    assert results == []
    assert calculated_rows == []


@pytest.mark.parametrize(
    ("mode", "actual_hours", "week_holiday_flag", "expected_e010"),
    [
        pytest.param("save", 5, False, False, id="E010-BE-S-051"),
        pytest.param("submit", 5, False, False, id="E010-BE-P-051"),
        pytest.param("save", 5, True, False, id="E010-BE-S-052"),
        pytest.param("submit", 5, True, False, id="E010-BE-P-052"),
        pytest.param("save", 6, False, False, id="E010-BE-S-053"),
        pytest.param("submit", 6, False, False, id="E010-BE-P-053"),
        pytest.param("save", 6, True, True, id="E010-BE-S-054"),
        pytest.param("submit", 6, True, True, id="E010-BE-P-054"),
        pytest.param("save", 7, False, False, id="E010-BE-S-055"),
        pytest.param("submit", 7, False, False, id="E010-BE-P-055"),
        pytest.param("save", 7, True, True, id="E010-BE-S-056"),
        pytest.param("submit", 7, True, True, id="E010-BE-P-056"),
    ],
)
def test_validation_service_e010_normal_sunday_matches_vba_hour_and_week_flag_matrix(
    monkeypatch, mode, actual_hours, week_holiday_flag, expected_e010
):
    service = AttendanceValidationService()
    normal = [{
        "effective_from_day": 1,
        "effective_to_day": 31,
        "start_time": "09:00",
        "end_time": "18:00",
        "break_minutes": 60,
    }]

    sunday = row(
        "2026-10-01",
        "",
        holiday=2,
        start="09:00",
        end="18:00",
        rest="60",
        content="開発",
    )
    sunday["week_holiday_flag"] = week_holiday_flag

    # The Excel case injects H7/I7 independently of the entered times.
    actual_minutes = actual_hours * 60
    monkeypatch.setattr(
        service.work_time,
        "actual_work_minutes",
        lambda _start, _end, _break_minutes: actual_minutes,
    )

    if mode == "save":
        results, calculated_rows = service.validate_save_business([sunday], normal, set(ACTIVE_WORK_TYPES))
    else:
        results, calculated_rows = service.validate_submit(2026, 10, [sunday], normal, set(ACTIVE_WORK_TYPES))

    assert [record["actual_work_minutes"] for record in calculated_rows] == [actual_minutes]
    e010_severities = [result["severity"] for result in results if result["code"] == "E010"]
    assert e010_severities == (["error"] if expected_e010 else [])


def test_attendance_schema_declares_required_db_boundary_constraints():
    schema_path = Path(__file__).resolve().parents[1] / "db/schema/005_attendance.sql"
    schema = schema_path.read_text(encoding="utf-8").lower()

    assert "id character varying(20) not null" in schema
    assert "status character varying(20) not null" in schema
    assert "created_by character varying(20) not null" in schema
    assert "updated_by character varying(20) not null" in schema
    assert "start_time time" in schema
    assert "end_time time" in schema
    assert "work_description text" in schema
    assert "late_early_minutes numeric(4, 1)" in schema
    assert "total_work_days numeric(5, 1)" in schema
    assert "late_early_minutes numeric(6, 1)" in schema
    assert "constraint ck_normal_work_time_break_minutes" in schema
    assert "check (break_minutes >= 0)" in schema
    assert "effective_from_day between 1 and 31" in schema
    assert "effective_to_day between 1 and 31" in schema
    assert "break_intervals jsonb not null default '[]'::jsonb" in schema
    assert "add column if not exists break_intervals" in schema


def test_holiday_masters_schema_matches_attendance_calendar_contract():
    schema_path = Path(__file__).resolve().parents[1] / "db/schema/005_attendance.sql"
    migration_path = Path(__file__).resolve().parents[1] / "db/schema/006_holiday_masters_schema_alignment.sql"
    schema = schema_path.read_text(encoding="utf-8").lower()
    migration = migration_path.read_text(encoding="utf-8").lower()
    holiday_schema = schema.split("create table if not exists holiday_masters", 1)[1]
    holiday_schema = holiday_schema.split("create table if not exists workday_override_masters", 1)[0]

    assert "id character varying(20) not null" in holiday_schema
    assert "id uuid" not in holiday_schema
    assert "holiday_date date not null" in holiday_schema
    assert "holiday_name character varying(100) not null" in holiday_schema
    assert "holiday_flag integer not null default 2" in holiday_schema
    assert "is_holiday boolean not null default true" in holiday_schema
    assert "is_active boolean not null default true" in holiday_schema
    assert "created_by character varying(20) not null" in holiday_schema
    assert "updated_by character varying(20) not null" in holiday_schema
    assert "constraint holiday_masters_pkey primary key (id)" in holiday_schema
    assert "add column if not exists holiday_flag integer" in schema
    assert "alter column holiday_flag set not null" in migration
    assert "notify pgrst, 'reload schema'" in migration


def normal_setting_payload(**overrides):
    payload = {
        "effectiveFromDay": 1,
        "effectiveToDay": 31,
        "startTime": "09:00",
        "endTime": "18:00",
        "breakMinutes": 60,
    }
    payload.update(overrides)
    return payload


def row(
    attendance_day,
    work_type,
    holiday=0,
    start="",
    end="",
    rest="",
    content="",
    late="",
    break_intervals=None,
):
    return {
        "attendance_day": attendance_day,
        "day_of_week": "",
        "holiday_flag": holiday,
        "start_time": start,
        "end_time": end,
        "break_minutes": rest,
        "work_type_code": work_type,
        "work_description": content,
        "late_early_minutes": late,
        "break_intervals": break_intervals or [],
    }
