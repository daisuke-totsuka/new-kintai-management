"""Compile supported attendance workbook cases and preserve a row-by-row audit.

Run from the repository with Python and openpyxl:
    python scripts/attendance_excel_batch.py --output test-results/attendance-excel
Add --write-tests to refresh the checked-in pytest fixture and metadata.
"""
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reference/勤務実績_TDD仕様_E010_E013_E015_VBA原本照合修正版.xlsx"
PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID統合第8回_20261125.xlsx"
FIXTURE = ROOT / "backend/tests/fixtures/attendance_excel_cases.json"
METADATA = ROOT / "backend/tests/metadata/attendance_excel.metadata.json"
NODE = "backend/tests/test_attendance_excel.py::test_attendance_excel[{}]"
ID = re.compile(r"(?:E\d{3}|[XW]\d{2}|WSV)-(?:FE|BE|IT)-(?:[A-Z]-)?\d{3}")
SHEETS = {"03": 586, "04": 1102, "05": 56, "07": 66, "17": 38}
REVIEWED_DIFFERENCES = {
    "E003-FE-S-006": ("ATT_UI048", "画面テストは7月の模擬レスポンス。Excelの10月・H/Iスタブ・送信可否がそろわない。"),
    "E003-FE-P-006": ("LIB_ATT017", "計算ヘルパーは17:05の☆を判定するが、提出操作と送信可否を検証しない。"),
    "E003-FE-P-011": ("LIB_ATT017", "計算ヘルパーは17:10の☆を判定するが、提出操作と送信可否を検証しない。"),
    "E008-IT-S-001": ("ATT_UI053", "7月の模擬保存で、時だけ入力する条件とDB未変更の一連の確認がない。"),
    "E008-IT-S-002": ("ATT_UI053", "始業は09:00。Excelの0時入力とBackendまでの連携がない。"),
    "E008-IT-P-001": ("ATT_API032", "Backend APIだけを実行。Excelの時だけ入力と画面連携がない。"),
    "E008-IT-P-002": ("ATT_API032", "Backend APIだけを実行。始業は09:00で、Excelの0時入力と異なる。"),
    "E016-IT-S-001": ("ATT_API034", "遅刻Q未入力を含むが、別行のE014との混在。画面操作からの連携がない。"),
    "E016-IT-S-002": ("ATT_API034", "遅刻Q未入力であり、早退ではない。画面操作からの連携がない。"),
}
BLANK_TIME = "未入力（時・分とも）"
MATRIX_STEP = (
    "1. 基準設定/休日/行データをfixtureで注入。\n"
    "2. {}のモードで対象ルールを実行。\n"
    "3. コード・警告種別・補正値を確認。\n"
    "4. 前段の別エラーによる中断を合格と数えない。\n検証範囲：対象ルール単体"
)
WORK_TYPES = {"休出", "有休", "前休", "後休", "特休", "振休", "振予", "欠勤",
              "遅刻", "早退", "遅延", "ｼﾌﾄ", "休業"}
ERROR_FIELDS = {
    "E001": "normal_work_time", "E002": "attendance_day",
    "E003": "actual_work_minutes", "E004": "start_time", "E005": "end_time",
    "E006": "work_description", "E007": "start_time", "E008": "start_time",
    "E009": "work_type_code", "E010": "work_type_code", "E011": "work_type_code",
    "E013": "actual_work_minutes", "E014": "actual_work_minutes", "E015": "break_minutes",
    "E016": "late_early_minutes", "E017": "late_early_minutes", "E018": "work_type_code",
    "E019": "target_year", "E020": "target_month",
}


@dataclass
class Case:
    test_id: str
    spec_id: str
    layer: str
    sheet: str
    row: int
    operation: str
    precondition: str
    inputs: str
    procedure: str
    expected: str
    certainty: str | None
    questions: str | None
    notes: str | None


class Unsupported(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Unsupported(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def extract():
    workbook = load_workbook(SOURCE, read_only=True, data_only=True)
    cases = {}
    for sheet in workbook:
        family = sheet.title[:2]
        if family not in SHEETS:
            continue
        for index, cells in enumerate(sheet.values, 1):
            if not isinstance(cells[0], str) or not ID.fullmatch(cells[0]):
                continue
            test_id = cells[0]
            if test_id in cases:
                raise ValueError(f"Duplicate Excel ID {test_id}")
            layer = test_id.split("-")[1]
            if family in ("03", "04"):
                spec, operation, pre, inputs, procedure, expected, certainty, questions = (
                    cells[1], *cells[4:11]
                )
                notes = cells[13]
            elif family == "05":
                spec, operation, pre, inputs, procedure, outcome, state, certainty, questions = cells[1:10]
                expected = "\n".join((outcome, state))
                notes = cells[11]
            elif family == "07":
                spec, pre, inputs, expected, certainty = cells[1], *cells[3:7]
                operation, procedure = ("Excel記載の操作（入力欄参照）", inputs)
                questions, notes = None, cells[9]
            else:
                operation, pre, inputs, procedure, display, state, spec = cells[3:10]
                expected = "\n".join((display, state))
                certainty, questions, notes = None, cells[11], cells[12]
            cases[test_id] = Case(test_id, spec, layer, sheet.title, index, operation, pre, inputs,
                                  procedure, expected, certainty, questions, notes)
    workbook.close()
    if Counter(c.sheet[:2] for c in cases.values()) != SHEETS:
        raise ValueError("Excel case counts changed; review the source before generating tests")
    return cases


def held(case):
    if case.certainty and case.certainty.startswith("C"):
        return case.certainty
    for field in (case.expected.splitlines()[0], case.questions or ""):
        if any(word in field for word in ("期待結果は保留", "確認待ち", "実測要確認", "期待結果未確定")):
            return field
    return None


def integer(text, pattern):
    match = re.fullmatch(pattern, text)
    require(match, f"入力形式未対応 [{text}]")
    return int(match[1])


def time_value(text):
    if text == BLANK_TIME:
        return None
    require(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", text), f"時・分の入力表現未対応 [{text}]")
    return text


def excel_minutes(text):
    suffix = "（スタブ・原本数式ではない）"
    require(text.endswith(suffix), f"実働スタブ表現未対応 [{text}]")
    value = text.removesuffix(suffix)
    if value == BLANK_TIME:
        return None
    match = re.fullmatch(r"(\d{2}):([0-5]\d)", value)
    require(match, f"実働H/Iの単位・型変換未対応 [{text}]")
    return int(match[1]) * 60 + int(match[2])


def late_early(text):
    special = {"未入力時間": None, "None（null、未入力）": None}
    if text in special:
        return special[text]
    match = re.fullmatch(r"\d+(?:\.\d+)?時間（分なら(\d+(?:\.\d+)?)）", text)
    require(match, f"遅刻早退の入力表現未対応 [{text}]")
    return match[1]


def matrix_input(case, parse_time=time_value, *, allow_undated_second=False):
    fields = (
        "対象年月", "勤務実績日（A7）", "基準①・始業（C43/D43）", "基準①・終業（E43/F43）",
        "基準①・休憩（G43）", "基準①・設定日（A43）", "基準②・設定日（A44）",
        "基準②・始業（C44/D44）", "基準②・終業（E44/F44）", "基準②・休憩（G44）",
        "休日判定フラグ（「データ」シートG列）", "週フラグ（テスト用）", "勤務区分（J7）",
        "作業内容（K7）", "勤務始業（C7/D7）", "勤務終業（E7/F7）", "勤務休憩（G7）",
        "遅刻・早退時間（Q7）", "実働テスト値（H7/I7）",
    )
    parts = [line.partition("：") for line in case.inputs.splitlines()]
    if case.spec_id == "E002":
        # The date cases use different row numbers and symbolic cell references.
        date_fields = {
            "勤務実績日（A日次行／A列）": fields[1], "勤務区分（J日次行）": fields[12],
            "作業内容（K日次行）": fields[13], "勤務始業（C日次行=時、D日次行=分）": fields[14],
            "勤務終業（E日次行=時、F日次行=分）": fields[15], "勤務休憩（G日次行）": fields[16],
            "遅刻・早退時間（Q日次行）": fields[17], "実働テスト値（H日次行=時、I日次行=分）": fields[18],
        }
        parts = [(date_fields.get(k, re.sub(r"(?<=[A-Z])\d{1,2}(?=[/）])", "7", k))
                  if i == 1 or i >= 12 else k, sep, v)
                 for i, (k, sep, v) in enumerate(parts)]
    require(tuple(k for k, _, _ in parts) == fields, "Excel入力欄が標準の19項目と異なる")
    (period, work_date, base_start, base_end, base_break, base_day, second_day,
     second_start, second_end, second_break, flag, week, work_type, content, start,
     end, rest, late, actual) = [v for _, _, v in parts]
    month = re.fullmatch(r"(\d{4})年(\d{1,2})月", period)
    require(month, f"対象年月の表現未対応 [{period}]")
    year, month = map(int, month.groups())
    if case.spec_id == "E002":
        require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", work_date), "日付入力形式が未対応")
    else:
        day = date.fromisoformat(work_date)
        require((year, month) == (day.year, day.month), "日付と対象年月が不一致")
    require((base_day, second_day) == ("未入力", "未入力") and
            (allow_undated_second or (second_start, second_end, second_break) == (BLANK_TIME, BLANK_TIME, "未入力分")),
            "複数の基準設定が必要")
    require(work_type in WORK_TYPES or work_type == "空欄（通常勤務）" or case.spec_id == "E018",
            f"勤務区分表現未対応 [{work_type}]")
    require(week in ("True", "False"), "週フラグが真偽値でない")
    work_type = {
        "空欄（通常勤務）": "", "空白区分（全角スペース2文字：『　　』）": "　　",
        r"バックスラッシュ（\）＋英字t（文字列2文字、表記「\t」）": r"\t",
    }.get(work_type, work_type)
    normal = {"effective_from_day": 1, "effective_to_day": 31, "start_time": parse_time(base_start),
              "end_time": parse_time(base_end),
              "break_minutes": None if base_break == "未入力分" else integer(base_break, r"(\d+)分")}
    row = {
        "attendance_day": work_date,
        "holiday_flag": integer(flag, r"([0-4])（(?:平日|土曜日|日曜日|祝日|休日の平日化)）"),
        "week_holiday_flag": week == "True", "work_type_code": work_type,
        "work_description": "" if content == '空文字("")' else content,
        "start_time": parse_time(start), "end_time": parse_time(end),
        "break_minutes": None if rest == "未入力分" else str(integer(rest, r"(\d+)分")),
        "late_early_minutes": late_early(late),
    }
    return year, month, row, normal, excel_minutes(actual)


def expected_matrix(case, row):
    code = case.spec_id
    head = case.expected.splitlines()[0]
    field = ERROR_FIELDS[code]
    if code == "E001" and head.startswith("E001の必須入力不足を検出し"):
        return [[code, "error", field]]
    if code == "E002" and head.startswith(("対象の未入力必須チェック、または計算不能な依存チェックを行わない。",
                                         "勤務実績の日別行が利用者入力すべて空欄")):
        return []
    if code == "E003":
        if head.startswith(("実働時間の分は5分単位", "☆相当の注意表示")):
            return [["WARNING_15_MINUTES", "warning", field]]
        if head.startswith(("対象の計算に必要な値が不足", "対象の未入力必須チェック")):
            require("判定" in head or "計算不能な依存チェックを行わない" in head,
                    "空欄時の期待結果が特定できない")
            return []
    if code == "E007" and head.startswith("勤務実績の日別行が利用者入力すべて空欄"):
        require(case.operation == "保存(S)", "保存時の空行除外以外")
        return []
    if head.startswith((f"対象の{code}違反なし。", f"【{code}エラーなし】", f"{code}エラーなし。")):
        return []
    if code == "E014" and (head.startswith("E014の警告") or "E014警告を検出" in head):
        return [[code, "warning", field]]
    if code == "E017":
        if "警告は発生しない" in head:
            return []
        if "警告" in head and not head.startswith("E017の業務ルール違反"):
            require("複数段階" not in case.expected or "D=545" not in case.precondition,
                    "同日の複数警告を個別に照合する必要がある")
            return [[code, "warning", "break_minutes"]]
    if code == "E016":
        if "E016を返さない" in head:
            return []
        require(case.operation == "提出(P)" and "E016を返す" in head, "E016の保存時承認・状態を別検証する必要がある")
        return [[code, "error", field]]
    if head.startswith((f"【{code}エラーあり】", f"{code}エラーあり。", f"{code}の停止エラー。",
                        f"{code}の業務ルール違反を保存時に検出",
                        f"{code}の必須項目未入力を保存時にも検出")):
        if code == "E007":
            field = "end_time" if row["end_time"] is None and row["start_time"] is not None else "start_time"
        return [[code, "error", field]]
    raise Unsupported("Excelの期待結果を対応テンプレートへ曖昧さなく変換できない")


def holiday_work_expectation(row, actual, expected):
    # 02_条件対応のE011-WEB-DAYとE011-WEB-6Hは独立した検査。
    fields = []
    if row["holiday_flag"] not in (1, 2, 3):
        fields.append("work_type_code")
    if actual is not None and actual < 360:
        fields.append("actual_work_minutes")
    require(bool(fields) == bool(expected), "E011の期待欄と休日・実働の条件が一致しない")
    return [["E011", "error", field] for field in fields]


def wsv_save_case(case):
    # Both cases explicitly specify save confirmation and do not depend on a calendar master.
    work_types = {
        "E016": ("遅刻", "09:30", "18:00", "E016が検出される\n確認前は保存させない",
                 "error", "lateEarlyMinutes", 450),
        "E014": ("振休", "09:00", "17:30", "E014・種別=警告\n明示承認後のみ下書き保存許可",
                 "warning", "actualWorkMinutes", 450),
    }
    require(case.operation == "保存検証" and case.spec_id in work_types, "横断ケース専用の実行処理が必要")
    work_type, start, end, expected, severity, field, actual = work_types[case.spec_id]
    entries = ["対象年月：2026年10月", "基準①・始業：09:00", "基準①・終業：18:00", "基準①・休憩：60分",
               "基準②・設定日：未入力", f"勤務区分：{work_type}", f"勤務始業：{start}",
               f"勤務終業：{end}", "勤務休憩：60分"]
    if case.spec_id == "E016":
        entries.extend(("遅刻・早退時間：未入力", "作業内容：開発"))
    else:
        entries.extend(("作業内容：開発", "実働：7時間30分"))
    require(case.inputs.splitlines() == entries and case.expected == expected, "横断ケースの保存条件が未対応")
    return {"mode": "confirm", "year": 2026, "month": 10, "actual": actual,
            "row": {"attendanceDay": 1, "startTime": start, "endTime": end, "breakMinutes": "60",
                    "workTypeCode": work_type, "lateEarlyMinutes": None, "workDescription": "開発"},
            "expected": [[case.spec_id, severity, field]]}


def normalized_q_case(case):
    keys = ("対象年月", "勤務実績日（A列）", "基準時間", "休憩60分", "勤務区分（J列）",
            "勤務時間", "作業内容（K列）", "遅刻・早退時間（Q列）")
    parts = [line.partition("：") for line in case.inputs.splitlines()]
    require(tuple(k for k, _, _ in parts) == keys, "Excel入力欄がQ正規化の8項目と異なる")
    period, work_date, base, _, work_type, work, content, q = [v for _, _, v in parts]
    require(period == "2026年10月" and work_date == "2026-10-01（平日）" and base == "09:00–18:00",
            "Q正規化ケースの基準が未対応")
    start, end = map(time_value, work.split("–"))
    branch = {"遅刻": "_validate_late", "早退": "_validate_early"}.get(work_type)
    suffix = "（Backend受信値、正規化処理も検証）"
    require(branch and branch in case.procedure and q.endswith(suffix), "Q正規化の操作が未対応")
    q = json.loads(q.removesuffix(suffix))
    require(q in ("", "   ", "0"), "Q正規化の入力値が未対応")
    missing = case.expected.startswith("正規化後Q=Noneとなり、提出E016エラー。")
    require(missing or case.expected.startswith('文字列"0"は入力済みの0分として扱われ、E016を返さない。'),
            "Q正規化の期待結果が未対応")
    return {"mode": "submit", "year": 2026, "month": 10, "branch": branch,
            "normalized_q": None if missing else "0",
            "normal": {"effective_from_day": 1, "effective_to_day": 31, "start_time": "09:00",
                       "end_time": "18:00", "break_minutes": 60},
            "row": {"attendance_day": "2026-10-01", "holiday_flag": 0, "start_time": start,
                    "end_time": end, "break_minutes": "60", "work_type_code": work_type,
                    "work_description": content, "late_early_minutes": q},
            "expected": [["E016", "error", "late_early_minutes"]] if missing else []}


E016_BRANCHES = {
    '""（通常勤務）': "_validate_normal_work", "休出": "_validate_holiday_work",
    "有休": "_validate_full_day_leave", "前休": "_validate_front_half_leave",
    "後休": "_validate_full_day_leave", "特休": "_validate_full_day_leave",
    "振休": "_validate_comp_leave", "振予": "_validate_comp_plan", "欠勤": "_validate_absence",
    "遅延": "_validate_delay", "休業": "_validate_closure",
}


def e016_branch_case(case):
    lines = case.inputs.splitlines()
    keys = ("対象年月", "勤務実績日（A列）", "基準①・始業（C43/D43）", "基準①・終業（E43/F43）",
            "基準①・休憩（G43）", "勤務区分（J列）", "遅刻・早退時間（Q列）",
            "勤務始業（C/D）", "勤務終業（E/F）", "勤務休憩（G列）", "作業内容（K列）", "実働テスト値（H/I）")
    parts = [line.partition("：") for line in [*lines[:2], *lines[3:-1]]]
    require(tuple(k for k, _, _ in parts) == keys, "Excelの勤務区分別入力欄が異なる")
    period, work_date, base_start, base_end, base_rest, work_type, late, start, end, rest, content, actual = [
        v for _, _, v in parts
    ]
    branch = E016_BRANCHES.get(work_type)
    flag = {"休日属性=平日": 0, "休日属性=休日（Sunday）": 2}.get(lines[2])
    require(period == "2026年10月" and branch and flag is not None and late == "None（null、未入力）",
            "勤務区分別の前提が未対応")
    require("該当勤務区分の検証関数への到達" in case.procedure and "E016を返さない" in case.expected,
            "勤務区分別の検証手順または期待結果が未対応")
    return {"mode": "submit", "year": 2026, "month": 10, "branch": branch, "normalized_q": None,
            "actual": excel_minutes(f"{actual}（スタブ・原本数式ではない）"),
            "normal": {"effective_from_day": 1, "effective_to_day": 31, "start_time": time_value(base_start),
                       "end_time": time_value(base_end), "break_minutes": integer(base_rest, r"(\d+)分（基準②未使用）")},
            "row": {"attendance_day": work_date.split("（", 1)[0], "holiday_flag": flag,
                    "start_time": None if start == "未入力" else time_value(start),
                    "end_time": None if end == "未入力" else time_value(end),
                    "break_minutes": None if rest == "未入力" else str(integer(rest, r"(\d+)分")),
                    "work_type_code": "" if work_type == '""（通常勤務）' else work_type,
                    "work_description": None if content == "未入力" else content,
                    "late_early_minutes": None},
            "expected": []}


def year_month_case(case):
    keys = ("対象年（year）", "対象月（month）")
    values = []
    for k, line in zip(keys, case.inputs.splitlines()[:2], strict=True):
        key, _, value = line.partition("：")
        require(key == k, "年月検証の入力欄が異なる")
        raw = value.split("（", 1)[0]
        values.append("" if raw == "''" else "abc" if raw == "'abc'" else json.loads(raw))
    expected = case.expected.splitlines()[0]
    require(expected.startswith(("正常：", "異常：", "E019の停止エラー", "E019エラー：")), "年月検証の合否が未対応")
    errors = [] if expected.startswith("正常：") else [[case.spec_id, "error", ERROR_FIELDS[case.spec_id]]]
    return {"mode": "period", "year": values[0], "month": values[1], "expected": errors}


def compile_case(case):
    if case.layer == "BE" and case.sheet.startswith("17"):
        return wsv_save_case(case)
    require(case.layer == "BE" and case.sheet.startswith("04"), "画面・結合・横断専用の実行処理が必要")
    if case.spec_id in {"E019", "E020"}:
        return year_month_case(case)
    require(case.spec_id in ERROR_FIELDS, "仕様専用の検証処理が必要")
    require(case.operation in ("保存(S)", "提出(P)"), "保存／提出の単体ルール以外")
    if case.spec_id == "E016" and case.operation == "提出(P)":
        if "正規化後の値とE016の有無" in case.procedure:
            return normalized_q_case(case)
        if "該当勤務区分の検証関数への到達" in case.procedure:
            return e016_branch_case(case)
    require(case.procedure == MATRIX_STEP.format(case.operation) or
            (case.spec_id == "E016" and case.operation == "提出(P)" and "validate_submit" in case.procedure),
            "Excel操作・検証範囲に専用処理が必要")
    year, month, row, normal, actual = matrix_input(case)
    expected = expected_matrix(case, row)
    if case.spec_id == "E011":
        expected = holiday_work_expectation(row, actual, expected)
    mode = "save_date" if case.operation == "保存(S)" and case.spec_id == "E002" else (
        "save" if case.operation == "保存(S)" else "submit"
    )
    return {"mode": mode,
            "year": year, "month": month, "row": row, "normal": normal, "actual": actual, "expected": expected}


def inherited():
    workbook = load_workbook(PRIOR, read_only=True, data_only=True)
    records = {r[0]: {"nodeid": r[4], "legacy": r[7]} for r in
               list(workbook["第8回・現在の実行結果"].values)[3:]}
    workbook.close()
    metadata = {item.get("testId"): item for item in
                read_json(ROOT / "backend/tests/metadata/attendance.metadata.json")}
    if len(records) != 27 or any(metadata[key]["nodeid"] != value["nodeid"] for key, value in records.items()):
        raise ValueError("The 27 previously registered IDs no longer match the verified mapping")
    return records


def generate(cases, prior):
    batch = {}
    decisions = {}
    for key, case in cases.items():
        if key in prior:
            decisions[key] = {"class": "A", "why": "第8回までの照合済み対応", **prior[key]}
            continue
        if open_question := held(case):
            decisions[key] = {"class": "E", "why": open_question}
            continue
        try:
            batch[key] = {"spec": case.spec_id, **compile_case(case)}
        except Unsupported as exc:
            if key in REVIEWED_DIFFERENCES:
                related, difference = REVIEWED_DIFFERENCES[key]
                decisions[key] = {"class": "C", "why": difference, "related_id": related}
            else:
                decisions[key] = {"class": "D", "why": str(exc)}
        else:
            decisions[key] = {"class": "B", "why": "Excel入力・対象操作・結果を共通pytestで個別検証",
                              "nodeid": NODE.format(key)}
    return batch, decisions


def metadata_for(cases, batch):
    metadata = []
    for key, data in batch.items():
        case = cases[key]
        metadata.append({
            "testId": key, "type": "Backend", "screenName": "勤務実績",
            "testName": f"Excel仕様照合 {key} {case.precondition}", "specId": data["spec"],
            "testKinds": ["abnormal" if data["expected"] else "normal", "boundary"],
            "nodeid": NODE.format(key), "input": case.inputs, "expected": case.expected,
        })
    return metadata


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--write-tests", action="store_true")
    cli.add_argument("--remaining", action="store_true", help="Extend the prior 915-ID integration")
    cli.add_argument("--final", action="store_true", help="Extend the prior 1,473-ID integration")
    cli.add_argument("--review", action="store_true", help="Review the 149 cases left after the 1,576-ID integration")
    cli.add_argument("--completion", action="store_true", help="Review the 113 cases left after the 1,612-ID integration")
    cli.add_argument("--conformance", action="store_true", help="Compile the 92 cases selected for app conformance")
    cli.add_argument("--management", action="store_true", help="Register all official IDs without executing tests")
    args = cli.parse_args()
    if args.management:
        if any((args.write_tests, args.remaining, args.final, args.review, args.completion, args.conformance)):
            cli.error("--management cannot be combined with test generation options")
        from attendance_excel_management import build_registry
        build_registry(args.output.resolve())
        return
    args.completion = args.completion or args.conformance
    args.review = args.review or args.completion
    args.final = args.final or args.review
    cases = extract()
    prior = inherited()
    batch, decisions = generate(cases, prior)
    metadata = metadata_for(cases, batch)
    if args.write_tests and not (args.remaining or args.final):
        write_json(FIXTURE, batch)
        write_json(METADATA, metadata)
    elif read_json(FIXTURE) != batch or read_json(METADATA) != metadata:
        cli.error("生成物とExcelが不一致。差異を確認してから --write-tests で更新してください。")
    extension = {}
    if args.remaining or args.final:
        from attendance_excel_remaining import extend
        extension = extend(cases, decisions, args.write_tests and not args.final)
    if args.final:
        from attendance_excel_final import extend as extend_final
        extension.update(extend_final(cases, decisions, args.write_tests and not args.review))
    if args.review:
        from attendance_excel_review import extend as extend_review
        extension.update(extend_review(cases, decisions, args.write_tests and not args.completion))
    if args.completion:
        from attendance_excel_completion import extend as extend_completion
        extension.update(extend_completion(cases, decisions, args.write_tests and not args.conformance))
    if args.conformance:
        from attendance_excel_conformance import extend as extend_conformance
        extension.update(extend_conformance(cases, decisions, args.write_tests))
    write_json(args.output / "excel-index.json", {
        "workbook_sha256": digest(SOURCE), "cases": {k: asdict(v) for k, v in cases.items()},
        "decisions": decisions,
        **extension,
    })
    print("Excel", len(cases), "classes", dict(Counter(v["class"] for v in decisions.values())))
    print("Generated", dict(Counter(cases[k].spec_id for k in batch)))


if __name__ == "__main__":
    main()
