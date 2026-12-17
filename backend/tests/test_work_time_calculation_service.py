from services.midnight_work_service import MidnightWorkService
from services.work_time_calculation_service import WorkTimeCalculationService


def test_parse_time_accepts_hh_mm_and_hh_mm_ss_and_rejects_invalid_values():
    service = WorkTimeCalculationService()

    assert service.parse_time("09:30") == 570
    assert service.parse_time("09:30:00") == 570
    assert service.parse_time(None) is None
    assert service.parse_time("") is None
    assert service.parse_time("9:30") is None
    assert service.parse_time("24:00") is None
    assert service.parse_time("09:60") is None


def test_parse_time_accepts_start_and_end_of_day_boundaries():
    service = WorkTimeCalculationService()

    assert service.parse_time("00:00") == 0
    assert service.parse_time("23:59") == 1439


def test_format_time_wraps_minutes_within_one_day():
    service = WorkTimeCalculationService()

    assert service.format_time(None) is None
    assert service.format_time(0) == "00:00"
    assert service.format_time(24 * 60 + 15) == "00:15"


def test_format_time_preserves_hour_and_minute_boundaries():
    service = WorkTimeCalculationService()

    assert service.format_time(60) == "01:00"
    assert service.format_time(61) == "01:01"
    assert service.format_time(1439) == "23:59"
    assert service.format_time(25 * 60) == "01:00"


def test_actual_work_minutes_accepts_overnight_and_rejects_invalid_or_negative_actual():
    service = WorkTimeCalculationService()

    assert service.actual_work_minutes("22:00", "06:00", "60") == 420
    assert service.actual_work_minutes("09:00", "18:00", "60") == 480
    assert service.actual_work_minutes("bad", "18:00", "60") is None
    assert service.actual_work_minutes("09:00", "18:00", "bad") is None
    assert service.actual_work_minutes("09:00", "10:00", "120") is None


def test_actual_work_minutes_covers_zero_equal_and_invalid_end_boundaries():
    service = WorkTimeCalculationService()

    assert service.actual_work_minutes("09:00", "09:01", "1") == 1440
    assert service.actual_work_minutes("09:00", "10:00", "60") == 0
    assert service.actual_work_minutes("09:00", "09:00", "0") == 1440
    assert service.actual_work_minutes("09:00", "10:00", "61") is None
    assert service.actual_work_minutes("09:00", "bad", "60") is None


def test_same_day_requires_valid_start_before_end():
    service = WorkTimeCalculationService()

    assert service.is_same_day("09:00", "18:00") is True
    assert service.is_same_day("22:00", "06:00") is False
    assert service.is_same_day("bad", "18:00") is False


def test_same_day_rejects_equal_start_and_end():
    service = WorkTimeCalculationService()

    assert service.is_same_day("09:00", "09:00") is False


def test_required_break_minutes_uses_elapsed_and_normal_break_thresholds():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("09:00", "15:00", 60) == 0
    assert service.required_break_minutes("09:00", "18:00", 60) == 60
    assert service.required_break_minutes("09:00", "18:31", 60) == 90
    assert service.required_break_minutes("09:00", "22:01", 60) == 120
    assert service.required_break_minutes("22:00", "07:31", 60) == 90
    assert service.required_break_minutes("bad", "18:00", 60) == 0


def test_required_break_minutes_rejects_invalid_end_and_missing_normal_break():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("09:00", "bad", 60) == 0
    assert service.required_break_minutes("09:00", "18:00", None) == 0


def test_required_break_minutes_covers_six_hour_boundaries():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("09:00", "14:59", 60) == 0
    assert service.required_break_minutes("09:00", "15:01", 60) == 60
    assert service.required_break_minutes("22:00", "04:00", 60) == 0
    assert service.required_break_minutes("22:00", "04:01", 60) == 60


def test_required_break_minutes_covers_eight_and_twelve_hour_net_boundaries():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("09:00", "17:59", 60) == 60
    assert service.required_break_minutes("09:00", "18:01", 60) == 90
    assert service.required_break_minutes("09:00", "22:00", 60) == 90


def test_required_break_minutes_covers_vba_exact_boundaries_and_custom_normal_break():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("09:00", "15:00", 60) == 0
    assert service.required_break_minutes("09:00", "15:01", 60) == 60
    assert service.required_break_minutes("09:00", "18:00", 60) == 60
    assert service.required_break_minutes("09:00", "18:01", 60) == 90
    assert service.required_break_minutes("09:00", "22:00", 60) == 90
    assert service.required_break_minutes("09:00", "22:01", 60) == 120
    assert service.required_break_minutes("09:00", "17:45", 45) == 45
    assert service.required_break_minutes("09:00", "17:46", 45) == 75


def test_required_break_minutes_covers_vba_overnight_boundaries():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("22:00", "04:00", 60) == 0
    assert service.required_break_minutes("22:00", "04:01", 60) == 60
    assert service.required_break_minutes("22:00", "07:00", 60) == 60
    assert service.required_break_minutes("22:00", "07:01", 60) == 90
    assert service.required_break_minutes("22:00", "11:00", 60) == 90
    assert service.required_break_minutes("22:00", "11:01", 60) == 120


def test_required_break_minutes_treats_equal_start_end_as_overnight_full_day():
    service = WorkTimeCalculationService()

    assert service.required_break_minutes("09:00", "09:00", 60) == 120


def test_break_shortage_detects_missing_invalid_and_short_break_values():
    service = WorkTimeCalculationService()

    assert service.has_break_shortage("09:00", "18:31", None, 60) is True
    assert service.has_break_shortage("09:00", "18:31", "bad", 60) is True
    assert service.has_break_shortage("09:00", "18:31", "60", 60) is True
    assert service.has_break_shortage("09:00", "18:31", "90", 60) is False
    assert service.has_break_shortage("", "18:31", None, 60) is False


def test_break_shortage_allows_break_longer_than_required():
    service = WorkTimeCalculationService()

    assert service.has_break_shortage("09:00", "18:31", "120", 60) is False


def test_midnight_minutes_do_not_subtract_total_break_without_break_intervals():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes("21:00", "06:00", "60", [], 480) == 420


def test_midnight_minutes_subtract_only_break_overlap_with_midnight_band():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [{"startTime": "23:00", "endTime": "00:00"}],
        480,
    ) == 360
    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [{"startTime": "18:00", "endTime": "19:00"}],
        480,
    ) == 420
    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [{"startTime": "04:30", "endTime": "05:30"}],
        480,
    ) == 390


def test_midnight_minutes_covers_midnight_start_and_end_boundaries():
    service = MidnightWorkService()

    cases = [
        ("21:59", "22:00", 0),
        ("21:59", "22:01", 1),
        ("22:00", "22:01", 1),
        ("04:59", "05:00", 1),
        ("04:59", "05:01", 1),
        ("05:00", "05:01", 0),
    ]
    for start_time, end_time, expected in cases:
        assert service.calculate_midnight_minutes(start_time, end_time, "0", [], None) == expected


def test_midnight_minutes_counts_early_morning_as_previous_midnight_band():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes("04:00", "06:00", "0", [], None) == 60
    assert service.calculate_midnight_minutes(
        "04:00",
        "06:00",
        "60",
        [{"startTime": "04:30", "endTime": "05:30"}],
        None,
    ) == 30


def test_midnight_minutes_break_overlap_edges_do_not_over_or_under_subtract():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [{"startTime": "21:00", "endTime": "22:00"}],
        480,
    ) == 420
    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [{"startTime": "05:00", "endTime": "06:00"}],
        480,
    ) == 420
    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [{"startTime": "21:30", "endTime": "22:30"}],
        480,
    ) == 390


def test_midnight_minutes_handles_invalid_inputs_and_actual_work_bounds():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes("bad", "06:00", "0", [], None) == 0
    assert service.calculate_midnight_minutes("21:00", "bad", "0", [], None) == 0
    assert service.calculate_midnight_minutes("22:00", "22:00", "0", [], None) == 420
    assert service.calculate_midnight_minutes("22:00", "22:00", "0", [], "bad") == 420
    assert service.calculate_midnight_minutes("22:00", "22:00", "0", [], -1) == 0


def test_midnight_minutes_skips_invalid_and_zero_length_break_intervals():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "60",
        [
            "23:00-00:00",
            {"startTime": "bad", "endTime": "00:00"},
            {"startTime": "23:00", "endTime": "23:00"},
            {"startTime": "23:00", "endTime": "00:00"},
        ],
        480,
    ) == 360


def test_midnight_minutes_merges_overlapping_multiple_break_intervals_and_clamps_to_actual():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "120",
        [
            {"startTime": "23:00", "endTime": "00:00"},
            {"startTime": "23:30", "endTime": "00:30"},
        ],
        480,
    ) == 330
    assert service.calculate_midnight_minutes("22:00", "05:00", "0", [], 100) == 100
    assert service.calculate_midnight_minutes(
        "22:00",
        "05:00",
        "420",
        [{"startTime": "21:00", "endTime": "06:00"}],
        420,
    ) == 0


def test_midnight_minutes_counts_overnight_shift_ending_before_five_am():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes("22:00", "04:59", "0", [], None) == 419
    assert service.calculate_midnight_minutes("22:00", "05:00", "0", [], None) == 420
    assert service.calculate_midnight_minutes("22:00", "05:01", "0", [], None) == 420


def test_midnight_minutes_subtracts_break_crossing_shift_start_from_previous_day():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "00:00",
        "04:00",
        "30",
        [{"startTime": "23:30", "endTime": "00:30"}],
        None,
    ) == 210


def test_midnight_minutes_does_not_increase_for_non_adjacent_non_midnight_breaks():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "30",
        [{"startTime": "21:00", "endTime": "21:30"}],
        480,
    ) == 420
    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "30",
        [{"startTime": "05:30", "endTime": "06:00"}],
        480,
    ) == 420


def test_midnight_minutes_merges_later_overlapping_breaks_after_separate_break():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "90",
        [
            {"startTime": "23:00", "endTime": "23:30"},
            {"startTime": "01:00", "endTime": "01:30"},
            {"startTime": "01:15", "endTime": "02:00"},
        ],
        450,
    ) == 330


def test_midnight_minutes_keeps_contained_later_break_from_shrinking_merge():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "90",
        [
            {"startTime": "23:00", "endTime": "23:30"},
            {"startTime": "01:00", "endTime": "02:00"},
            {"startTime": "01:15", "endTime": "01:30"},
        ],
        450,
    ) == 330


def test_midnight_minutes_treats_touching_breaks_as_continuous_deduction():
    service = MidnightWorkService()

    assert service.calculate_midnight_minutes(
        "21:00",
        "06:00",
        "120",
        [
            {"startTime": "23:00", "endTime": "00:00"},
            {"startTime": "00:00", "endTime": "01:00"},
        ],
        420,
    ) == 300
