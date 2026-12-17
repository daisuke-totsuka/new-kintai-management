"""JSON-lines transport for jsdom tests of the real Flask attendance API."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from time import sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(RUN_BACKEND_INTEGRATION_TESTS="0", DB_TYPE="supabase",
                  SUPABASE_URL="http://127.0.0.1:1", SUPABASE_KEY="unused-test-placeholder",
                  CORS_ORIGINS="http://localhost:3000")

from pytest import MonkeyPatch

from services.holiday_service import HolidayCalendarService
from test_attendance import EMPLOYEE_ID, USER_ID, FakeAttendanceRepository, _client_with_repo

YEAR, MONTH = 2026, 10
MONTHLY = "/api/attendance/monthly"
ALLOWED = {MONTHLY, MONTHLY + "/submit", "/api/attendance/work-types", "/api/attendance/normal-work-time"}


class Bridge:
    def __init__(self, fixture_file):
        self.patch = MonkeyPatch()
        self.fixture_file = fixture_file
        self.disk_fixture = False

    def reset(self, case):
        self.patch.undo()
        self.disk_fixture = bool(case.get("partialSettingCell"))
        self.repo = FakeAttendanceRepository()
        self.client, _ = _client_with_repo(self.patch, self.repo)
        if "settings" in case:
            template = self.repo.normal[0]
            self.repo.normal = [{**template, **setting, "id": f"n{i}"}
                                for i, setting in enumerate(case["settings"], 1)]
        if case["seed"] in {"normal", "approved"}:
            header = self.repo.create_header({"user_id": USER_ID, "employee_no": EMPLOYEE_ID,
                                              "targetYear": YEAR, "targetMonth": MONTH, "status": "draft"})
            for day in HolidayCalendarService(self.repo).days_for_month(YEAR, MONTH):
                if day["holiday_flag"]:
                    continue
                self.repo.create_daily_record({
                    **day, "monthly_header_id": header["id"], "start_time": "09:00", "end_time": "18:00",
                    "break_minutes": 60, "work_type_code": "",
                    "work_description": "保存前の作業" if case["mode"].startswith("legacy_")
                    and day["attendance_day"] == 1 else "開発",
                    "late_early_minutes": None, "actual_work_minutes": 480, "midnight_minutes": 0,
                })
        if case["mode"].startswith("legacy_"):
            self.repo.validation_results[header["id"]] = [{
                "code": "E003", "severity": "error", "attendance_day": 1,
                "field": "actual_work_minutes", "message": "旧E003の検証メッセージ",
            }]
        if self.disk_fixture:
            self.save_fixture()
        if case["seed"] == "approved":
            header = self.repo.find_header(USER_ID, YEAR, MONTH)
            result = self.client.post(MONTHLY, json={
                "userId": USER_ID, "targetYear": YEAR, "targetMonth": MONTH, "baseUpdatedAt": header["updated_at"],
                "changedRows": case["rows"], "confirmBusinessErrors": True,
            })
            return {"http": result.status_code, "validation": result.get_json().get("validationResults", [])}
        return {}

    def load_fixture(self):
        if self.disk_fixture:
            data = json.loads(self.fixture_file.read_text(encoding="utf-8"))
            self.repo.headers = data["headers"]
            self.repo.records = data["records"]
            self.repo.summaries = data["summaries"]
            self.repo.validation_results = data["validation"]
            self.repo.normal = data["settings"]

    def save_fixture(self):
        data = {
            "headers": self.repo.headers,
            "records": self.repo.records,
            "summaries": self.repo.summaries,
            "validation": self.repo.validation_results,
            "settings": self.repo.normal,
        }
        draft = self.fixture_file.with_suffix(".tmp")
        draft.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        draft.replace(self.fixture_file)

    def state(self):
        self.load_fixture()
        return deepcopy({"header": self.repo.find_header(USER_ID, YEAR, MONTH), "rows": self.repo.records,
                         "summaries": self.repo.summaries, "validation": self.repo.validation_results,
                         "settings": self.repo.normal})

    def request(self, item):
        path, method = item["path"], item["method"]
        route = path.split("?", 1)[0]
        if route not in ALLOWED or (
            method not in {"GET", "POST"} and (route, method) != ("/api/attendance/normal-work-time", "PUT")
        ):
            raise ValueError("Unexpected test route")
        self.load_fixture()
        res = self.client.open(path, method=method, json=item.get("body"))
        if self.disk_fixture and method != "GET":
            # Record the repository after rejected requests too, so the next GET
            # exposes any unintended write by the application.
            self.save_fixture()
        return {"http": res.status_code, "body": res.get_json()}

    def dispatch(self, item):
        if item["action"] == "reset":
            return self.reset(item["case"])
        if item["action"] == "state":
            return self.state()
        if item["action"] == "request":
            return self.request(item)
        raise ValueError("Unexpected test action")


if __name__ == "__main__":
    exchange = Path(sys.argv[1]).resolve(strict=True)
    runner = Bridge(exchange / "normal-work-time-fixture.json")
    try:
        counter = 1
        while not (exchange / "stop").exists():
            incoming = exchange / f"request-{counter}.json"
            if not incoming.exists():
                sleep(0.01)
                continue
            try:
                payload = incoming.read_text(encoding="utf-8")
            except PermissionError:
                # Windows may still hold a share lock briefly after the producer's rename.
                # Keep the request pending; the caller has an explicit transport timeout.
                sleep(0.01)
                continue
            try:
                answer = {"value": runner.dispatch(json.loads(payload))}
            except Exception as error:
                answer = {"error": f"{type(error).__name__}: {error}"}
            temporary = exchange / f"response-{counter}.tmp"
            temporary.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
            temporary.replace(exchange / f"response-{counter}.json")
            counter += 1
    finally:
        runner.patch.undo()
