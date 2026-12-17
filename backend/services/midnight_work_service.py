from services.work_time_calculation_service import WorkTimeCalculationService


DAY_MINUTES = 24 * 60
NIGHT_START = 22 * 60
NIGHT_END = 29 * 60


class MidnightWorkService:
    def __init__(self):
        self.work_time = WorkTimeCalculationService()

    def calculate_for_row(self, row, normal_work_times, actual):
        """Return minutes, with None representing VBA's empty return."""
        if actual is None:
            return None
        if row.get("break_intervals"):
            # Explicit Web intervals use the union of the entered overlaps.
            start = row.get("start_time")
            end = row.get("end_time")
            night = self.calculate_midnight_minutes(start, end, break_intervals=row["break_intervals"])
            return self.limit_to_actual(night, actual)

        shift = self.normalize_shift(row.get("start_time"), row.get("end_time"))
        if shift is None:
            return None
        start, end = shift
        night = self.midnight_range(start, end)
        if night[0] == 0:
            return None
        starts, limits = self.break_pattern(start, int(row["attendance_day"]), normal_work_times)
        lengths, _ = self.allocate_breaks(int(row.get("break_minutes") or 0), limits)
        deduction = sum(
            self.calc_midnight_rest(night, (begin, begin + length))
            for begin, length in zip(starts, lengths, strict=True)
        )
        return self.limit_to_actual(night[1] - night[0] - deduction, actual)

    def normalize_shift(self, start_time, end_time):
        start = self.work_time.parse_time(start_time)
        end = self.work_time.parse_time(end_time)
        if start is None or end is None:
            return None
        if start < end:
            return (DAY_MINUTES, end + DAY_MINUTES) if start == 0 else (start, end)
        return start, end + DAY_MINUTES if end <= 9 * 60 else end

    def midnight_range(self, start, end):
        # Branch order matters when an unconverted end precedes the start.
        if start <= NIGHT_START and NIGHT_END <= end:
            return NIGHT_START, NIGHT_END
        if start <= NIGHT_START <= end:
            return NIGHT_START, end
        if start <= NIGHT_END <= end:
            return start, NIGHT_END
        if NIGHT_START <= start and end <= NIGHT_END:
            return start, end
        return 0, 0

    def break_pattern(self, start, day, settings):
        # A43 is the last day of block 1. A44 is the first day of block 2.
        # Use the surrounding Web periods if the employee has more than two.
        ordered = sorted(settings or (), key=lambda item: int(_value(item, "effective_from_day", "effectiveFromDay") or 0))
        first = ordered[0] if ordered else {}
        subsequent = ordered[1:]
        second = next((item for item in subsequent
                       if day <= int(_value(item, "effective_to_day", "effectiveToDay") or 31)),
                      subsequent[-1] if subsequent else None)
        first_end_day = _value(first, "effective_to_day", "effectiveToDay")
        second_start_day = _value(second or {}, "effective_from_day", "effectiveFromDay")
        first_break = int(_value(first, "break_minutes", "breakMinutes") or 0)
        if second is None or (first_end_day in (None, "") and second_start_day in (None, "")):
            selected = first
        elif day <= int(first_end_day or 0):
            selected = first
        elif day >= int(second_start_day or 0):
            selected = second
        else:
            selected = None

        second_break_start = start + first_break + 8 * 60
        first_limit = 60
        if selected is not None:
            selected_start = self.work_time.parse_time(_value(selected, "start_time", "startTime"))
            selected_end = self.work_time.parse_time(_value(selected, "end_time", "endTime"))
            first_limit = int(_value(selected, "break_minutes", "breakMinutes") or 0)
            if start == (DAY_MINUTES if selected_start == 0 else selected_start) and selected_end is not None:
                second_break_start = selected_end + DAY_MINUTES if selected_end <= 12 * 60 else selected_end
        return (start + 3 * 60, second_break_start, second_break_start + 4 * 60), (first_limit, 30, 30)

    def allocate_breaks(self, total, limits):
        lengths = []
        for limit in limits:
            length = min(total, limit)
            lengths.append(length)
            total -= length
        return tuple(lengths), total

    def calc_midnight_rest(self, night, rest):
        start, end = night
        rest_start, rest_end = rest
        if start == end:
            return 0
        if start <= rest_start and rest_end <= end:
            return rest_end - rest_start
        if rest_start <= start <= rest_end:
            return rest_end - start
        if rest_start <= end <= rest_end:
            return end - rest_start
        return 0

    def limit_to_actual(self, night, actual):
        return min(night, actual) if night != 0 else None

    def return_hours(self, night, actual):
        """Represent VBA's string return when inspecting function-level results."""
        minutes = self.limit_to_actual(night, actual)
        return "" if minutes is None else format(minutes / 60, ".15g")

    def calculate_midnight_minutes(
        self,
        start_time,
        end_time,
        break_minutes=0,
        break_intervals=None,
        actual_work_minutes=None,
    ):
        start = self.work_time.parse_time(start_time)
        end = self.work_time.parse_time(end_time)
        if start is None or end is None:
            return 0

        if end <= start:
            end += 24 * 60

        midnight_bands = [(22 * 60, 29 * 60)]
        if start < 5 * 60:
            midnight_bands.append((0, 5 * 60))

        midnight = 0
        for band_start, band_end in midnight_bands:
            midnight += self._overlap_minutes((start, end), (band_start, band_end))

        break_overlaps = []
        for break_interval in break_intervals or []:
            for normalized_break in self._break_intervals_on_shift(break_interval, (start, end)):
                for band in midnight_bands:
                    overlap = self._overlap_interval((start, end), normalized_break, band)
                    if overlap is not None:
                        break_overlaps.append(overlap)

        midnight = max(0, midnight - self._interval_minutes(self._merge_intervals(break_overlaps)))

        try:
            actual = int(actual_work_minutes)
        except (TypeError, ValueError):
            return midnight

        if actual < 0:
            return 0
        return min(midnight, actual)

    def _break_intervals_on_shift(self, value, shift):
        if not isinstance(value, dict):
            return []

        start_value = value.get("start_time", value.get("startTime"))
        end_value = value.get("end_time", value.get("endTime"))
        start = self.work_time.parse_time(start_value)
        end = self.work_time.parse_time(end_value)
        if start is None or end is None:
            return []
        if end == start:
            return []
        if end < start:
            end += 24 * 60

        intervals = []
        for offset in (-24 * 60, 0, 24 * 60):
            candidate = (start + offset, end + offset)
            if candidate[0] == candidate[1]:
                continue
            if self._overlap_minutes(candidate, shift) > 0:
                intervals.append(candidate)
        return intervals

    def _merge_intervals(self, intervals):
        merged = []
        for start, end in sorted(intervals):
            if start >= end:
                continue
            if not merged or start > merged[-1][1]:
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)
        return [(start, end) for start, end in merged]

    def _interval_minutes(self, intervals):
        return sum(end - start for start, end in intervals)

    def _overlap_minutes(self, left, right):
        return max(0, min(left[1], right[1]) - max(left[0], right[0]))

    def _overlap_interval(self, *intervals):
        start = max(interval[0] for interval in intervals)
        end = min(interval[1] for interval in intervals)
        if start >= end:
            return None
        return start, end


def _value(setting, snake_case, camel_case):
    return setting.get(snake_case, setting.get(camel_case))
