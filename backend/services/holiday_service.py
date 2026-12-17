import calendar
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4


WEEKDAYS_JA = ["月", "火", "水", "木", "金", "土", "日"]
SYSTEM_OPERATOR_ID = "SYSTEM"


class HolidayCalendarService:
    def __init__(self, repo=None):
        self.repo = repo

    def validate_year_month(self, target_year, target_month):
        try:
            target_year = int(target_year)
            target_month = int(target_month)
        except (TypeError, ValueError):
            return None, None

        if target_year < 1 or target_year > 3000 or target_month < 1 or target_month > 12:
            return None, None
        return target_year, target_month

    def days_for_month(self, target_year, target_month):
        target_year, target_month = self.validate_year_month(target_year, target_month)
        if target_year is None:
            return []

        self._ensure_default_holidays(target_year)
        holiday_map = self._holiday_map(target_year)
        substitute_holidays = self._substitute_holidays(holiday_map)
        override_map = self._override_map()
        days = []
        _, last_day = calendar.monthrange(target_year, target_month)

        for day in range(1, last_day + 1):
            current = date(target_year, target_month, day)
            iso = current.isoformat()
            weekday = current.weekday()
            holiday_flag = 0

            if weekday == 5:
                holiday_flag = 1
            elif weekday == 6:
                holiday_flag = 3

            if iso in holiday_map:
                holiday_flag = _holiday_flag_for_row(holiday_map[iso])
            elif iso in substitute_holidays:
                holiday_flag = 2

            if iso in override_map:
                holiday_flag = int(override_map[iso].get("holiday_flag") or 4)

            days.append({
                "attendance_day": day,
                "day_of_week": WEEKDAYS_JA[weekday],
                "holiday_flag": holiday_flag,
            })

        return days

    def is_holiday(self, row):
        try:
            return int(row.get("holiday_flag") or 0) in {1, 2, 3}
        except (TypeError, ValueError):
            return False

    def holidays_for_year(self, target_year):
        target_year = int(target_year)
        self._ensure_default_holidays(target_year)
        return [
            _holiday_for_response(row)
            for row in sorted(
                self._holiday_rows_for_year(target_year),
                key=lambda row: str(row.get("holiday_date") or row.get("date") or ""),
            )
        ]

    def save_holiday(self, data):
        holiday_date = _parse_iso_date(data.get("holidayDate") or data.get("holiday_date"))
        if holiday_date is None:
            return {"error": "holidayDate is invalid"}, 400

        holiday_name = str(data.get("holidayName") or data.get("holiday_name") or "").strip()
        if not holiday_name:
            return {"error": "holidayName is required"}, 400

        try:
            holiday_flag = int(data.get("holidayFlag", data.get("holiday_flag", 2)))
        except (TypeError, ValueError):
            return {"error": "holidayFlag is invalid"}, 400
        if holiday_flag not in {1, 2, 3, 4}:
            return {"error": "holidayFlag is invalid"}, 400

        stored = self._upsert_holiday({
            "holiday_date": holiday_date.isoformat(),
            "holiday_name": holiday_name,
            "holiday_flag": holiday_flag,
            "is_holiday": holiday_flag in {1, 2, 3},
            "is_active": True,
            "updated_at": _now(),
            "updated_by": SYSTEM_OPERATOR_ID,
        })
        return {"success": True, "holiday": _holiday_for_response(stored)}, 200

    def delete_holiday(self, holiday_date):
        parsed = _parse_iso_date(holiday_date)
        if parsed is None:
            return {"error": "holidayDate is invalid"}, 400
        if not self.repo or not hasattr(self.repo, "delete_holiday_by_date"):
            return {"error": "holiday repository is not available"}, 500
        deleted = self.repo.delete_holiday_by_date(parsed.isoformat())
        if not deleted:
            return {"error": "Not found"}, 404
        return {"success": True}, 200

    def _holiday_map(self, target_year=None):
        rows = self._holiday_rows_for_year(target_year) if target_year else self._all_holiday_rows()
        return {
            str(row.get("holiday_date") or row.get("date"))[:10]: row
            for row in rows
            if (row.get("holiday_date") or row.get("date")) and _is_enabled_holiday(row)
        }

    def _holiday_rows_for_year(self, target_year):
        if not self.repo:
            return _default_holiday_rows(target_year)
        if hasattr(self.repo, "find_holidays_by_year"):
            return self.repo.find_holidays_by_year(target_year)
        prefix = f"{int(target_year):04d}-"
        return [
            row
            for row in self._all_holiday_rows()
            if str(row.get("holiday_date") or row.get("date") or "").startswith(prefix)
        ]

    def _all_holiday_rows(self):
        if not self.repo or not hasattr(self.repo, "find_holidays"):
            return []
        return self.repo.find_holidays()

    def _ensure_default_holidays(self, target_year):
        if not self.repo or not hasattr(self.repo, "create_holiday"):
            return
        if any(_is_enabled_holiday(row) for row in self._holiday_rows_for_year(target_year)):
            return
        for holiday in _default_holiday_rows(target_year):
            self.repo.create_holiday(holiday)

    def _upsert_holiday(self, holiday):
        if not self.repo:
            return holiday
        holiday_date = holiday["holiday_date"]
        existing = None
        if hasattr(self.repo, "find_holiday_by_date"):
            existing = self.repo.find_holiday_by_date(holiday_date)
        else:
            existing = next(
                (
                    row
                    for row in self._all_holiday_rows()
                    if str(row.get("holiday_date") or row.get("date") or "")[:10] == holiday_date
                ),
                None,
            )

        if existing and hasattr(self.repo, "update_holiday_by_date"):
            return self.repo.update_holiday_by_date(holiday_date, holiday) or {**existing, **holiday}
        if hasattr(self.repo, "create_holiday"):
            create_row = dict(holiday)
            create_row.setdefault("id", _new_holiday_id())
            create_row.setdefault("created_at", _now())
            create_row.setdefault("created_by", SYSTEM_OPERATOR_ID)
            return self.repo.create_holiday(create_row) or create_row
        return holiday

    def _substitute_holidays(self, holiday_map):
        substitute_dates = set()
        known = set(holiday_map)
        for iso in holiday_map:
            try:
                holiday = date.fromisoformat(str(iso)[:10])
            except ValueError:
                continue
            if holiday.weekday() != 6:
                continue
            if _has_existing_substitute_holiday(holiday, holiday_map):
                continue
            substitute = holiday + timedelta(days=1)
            while substitute.isoformat() in known or substitute.isoformat() in substitute_dates:
                substitute += timedelta(days=1)
            substitute_dates.add(substitute.isoformat())
        return substitute_dates

    def _override_map(self):
        if not self.repo or not hasattr(self.repo, "find_workday_overrides"):
            return {}
        return {
            str(row.get("work_date") or row.get("date"))[:10]: row
            for row in self.repo.find_workday_overrides()
        }


def _default_holiday_rows(target_year):
    holidays = {
        date(target_year, 1, 1): "元日",
        _nth_weekday(target_year, 1, 0, 2): "成人の日",
        date(target_year, 2, 11): "建国記念の日",
        date(target_year, 2, 23): "天皇誕生日",
        date(target_year, 3, _spring_equinox_day(target_year)): "春分の日",
        date(target_year, 4, 29): "昭和の日",
        date(target_year, 5, 3): "憲法記念日",
        date(target_year, 5, 4): "みどりの日",
        date(target_year, 5, 5): "こどもの日",
        _nth_weekday(target_year, 7, 0, 3): "海の日",
        date(target_year, 8, 11): "山の日",
        _nth_weekday(target_year, 9, 0, 3): "敬老の日",
        date(target_year, 9, _autumn_equinox_day(target_year)): "秋分の日",
        _nth_weekday(target_year, 10, 0, 2): "スポーツの日",
        date(target_year, 11, 3): "文化の日",
        date(target_year, 11, 23): "勤労感謝の日",
    }
    _add_substitute_holidays(holidays)
    _add_citizens_holidays(holidays, target_year)
    now = _now()
    return [
        {
            "id": _new_holiday_id(),
            "holiday_date": holiday_date.isoformat(),
            "holiday_name": holidays[holiday_date],
            "holiday_flag": 2,
            "is_holiday": True,
            "is_active": True,
            "created_at": now,
            "created_by": SYSTEM_OPERATOR_ID,
            "updated_at": now,
            "updated_by": SYSTEM_OPERATOR_ID,
        }
        for holiday_date in sorted(holidays)
    ]


def _nth_weekday(target_year, target_month, weekday, nth):
    current = date(target_year, target_month, 1)
    delta = (weekday - current.weekday()) % 7
    return current + timedelta(days=delta + 7 * (nth - 1))


def _spring_equinox_day(target_year):
    if 1980 <= target_year <= 2099:
        return int(20.8431 + 0.242194 * (target_year - 1980) - ((target_year - 1980) // 4))
    return 20


def _autumn_equinox_day(target_year):
    if 1980 <= target_year <= 2099:
        return int(23.2488 + 0.242194 * (target_year - 1980) - ((target_year - 1980) // 4))
    return 23


def _add_substitute_holidays(holidays):
    for holiday_date in sorted(list(holidays)):
        if holiday_date.weekday() != 6:
            continue
        substitute = holiday_date + timedelta(days=1)
        while substitute in holidays:
            substitute += timedelta(days=1)
        holidays[substitute] = "振替休日"


def _has_existing_substitute_holiday(sunday_holiday, holiday_map):
    current = sunday_holiday + timedelta(days=1)
    while current.isoformat() in holiday_map:
        row = holiday_map[current.isoformat()]
        holiday_name = str(row.get("holiday_name") or row.get("name") or "")
        if "振替休日" in holiday_name:
            return True
        current += timedelta(days=1)
    return False


def _add_citizens_holidays(holidays, target_year):
    current = date(target_year, 1, 2)
    last = date(target_year, 12, 30)
    while current <= last:
        if current not in holidays and (current - timedelta(days=1)) in holidays and (current + timedelta(days=1)) in holidays:
            holidays[current] = "国民の休日"
        current += timedelta(days=1)


def _holiday_for_response(row):
    return {
        "holidayDate": str(row.get("holiday_date") or row.get("date"))[:10],
        "holidayName": row.get("holiday_name") or row.get("name") or "",
        "holidayFlag": _holiday_flag_for_row(row),
    }


def _is_enabled_holiday(row):
    return row.get("is_active", True) is not False and row.get("is_holiday", True) is not False


def _holiday_flag_for_row(row):
    value = row.get("holiday_flag", row.get("holidayFlag"))
    if value not in (None, ""):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 2
    return 2 if _is_enabled_holiday(row) else 0


def _parse_iso_date(value):
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _now():
    return datetime.now(timezone.utc).isoformat()


def _new_holiday_id():
    return f"H{uuid4().hex[:19]}".upper()
