"""Compile cases added after the first bulk integration, without rewriting prior fixtures."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
import re

from attendance_excel_batch import (
    ROOT, MATRIX_STEP, Unsupported, compile_case, expected_matrix, matrix_input, require,
    WORK_TYPES, BLANK_TIME, excel_minutes, load_workbook, read_json, write_json,
)

BULK_PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID一括統合_20261125.xlsx"
BACKEND_FILE = "backend/tests/test_attendance_excel_remaining.py"
BE_FIXTURE = ROOT / "backend/tests/fixtures/attendance_excel_remaining.json"
BE_META = ROOT / "backend/tests/metadata/attendance_excel_remaining.metadata.json"
FRONT_FILE = "frontend/tests/components/attendance/AttendanceExcelPage.test.tsx"
IT_FILE = "frontend/tests/components/attendance/AttendanceExcelIntegration.test.tsx"
FRONT_FIXTURE = ROOT / "frontend/tests/fixtures/attendance_excel_remaining.json"
FRONT_META = ROOT / "frontend/tests/metadata/AttendanceExcelRemaining.metadata.json"
OLD_RESULTS = {"PASS": 901, "FAIL": 14}

WORK_TYPE_LABELS = tuple(sorted(WORK_TYPES))

FIELD_NAMES = {
    "normal_work_time": "normalWorkTime", "attendance_day": "attendanceDay", "start_time": "startTime",
    "end_time": "endTime", "break_minutes": "breakMinutes", "work_type_code": "workTypeCode",
    "work_description": "workDescription", "late_early_minutes": "lateEarlyMinutes",
    "actual_work_minutes": "actualWorkMinutes",
}

FE_STEP = (
    "1. 基準設定取得・休日属性・APIをテスト用に用意。\n"
    "2. 入力値を判定関数/画面へ設定。\n"
    "3. {}を実行。\n"
    "4. 対象エラー、対象項目、送信可否を確認。\n"
    "検証範囲：対象ルール単体"
)
Q_CONFLICT = "手順・期待欄でE016の検出結果が相反するため、Excel上の解消が必要"
PARTIAL = "時・分の分離入力に対応するWeb画面／API項目が必要"
CALENDAR_LIMIT = "祝日マスタ関連のため作業対象外"


def baseline(cases, decisions):
    work = load_workbook(BULK_PRIOR, read_only=True, data_only=True)
    sheet = work["一括統合・全1848件"]
    rows = list(sheet.values)[1:]
    work.close()
    records = {r[0]: {"class": r[2], "result": r[5], "node": r[10]} for r in rows}
    if len(rows) != len(records) or records.keys() != cases.keys():
        raise ValueError("Prior workbook IDs differ from formal workbook")
    if Counter(row["class"] for row in records.values()) != {"A": 27, "B": 888, "C": 9, "D": 801, "E": 123}:
        raise ValueError("Prior workbook classification counts differ")
    if Counter(r["result"] for r in records.values() if r["class"] in "AB") != OLD_RESULTS:
        raise ValueError("Prior workbook official result counts differ")
    for key, value in records.items():
        current = decisions[key]
        if current["class"] != value["class"] or current.get("nodeid") != value["node"]:
            raise ValueError(f"Prior workbook classification or node does not match: {key}")
    return records


def matrix_variant(case):
    if case.spec_id == "E007" and case.procedure.endswith("対象必須ルール単体"):
        return replace(case, procedure=case.procedure.removesuffix("必須ルール単体") + "ルール単体")
    return case


def negative_e005(case):
    line = case.inputs.splitlines()[-1]
    match = re.fullmatch(r"実働テスト値（H7/I7）：(-\d+)時(\d+)分（元の値）（スタブ・原本数式ではない）", line)
    require(match, "負の実働時間スタブのH/I表現が未対応")
    stub = int(match[1]) * 60 + int(match[2])
    require(0 <= int(match[2]) < 60, "実働Iの分が範囲外")
    substituted = case.inputs.removesuffix(line) + "実働テスト値（H7/I7）：00:00（スタブ・原本数式ではない）"
    # Only the parser gets a placeholder. The executable row receives the original signed H/I.
    data = compile_case(replace(case, inputs=substituted))
    return {**data, "actual": stub, "excel_h_i": [int(match[1]), int(match[2])]}


def two_settings(case):
    entries = case.inputs.splitlines()
    require(len(entries) == 19, "基準①・②の入力欄が標準と異なる")
    labels = ("基準②・設定日（A44）", "基準②・始業（C44/D44）", "基準②・終業（E44/F44）", "基準②・休憩（G44）")
    parts = [line.split("：", 1) for line in entries[6:10]]
    require(tuple(part[0] for part in parts) == labels, "基準②の入力欄が標準と異なる")
    day, start, end, rest = (p[1] for p in parts)
    require(day == "16日（2026-10-16）", "基準②の適用日がなく、Webの未適用入力の保存形式が必要")
    from attendance_excel_batch import time_value, integer
    setting = {"effective_from_day": 16, "effective_to_day": 31, "start_time": time_value(start),
               "end_time": time_value(end), "break_minutes": None if rest == "未入力分" else integer(rest, r"(\d+)分")}
    entries[6:10] = [f"{label}：{value}" for label, value in zip(
        labels, ("未入力", BLANK_TIME, BLANK_TIME, "未入力分"), strict=True
    )]
    data = compile_case(replace(case, inputs="\n".join(entries)))
    return {**data, "settings": [{**data["normal"], "effective_to_day": 15}, setting]}


def e016_save(case):
    year, month, row, normal, actual = matrix_input(case)
    require("E016なし。" in case.expected, Q_CONFLICT)
    require(case.procedure.startswith("1. AttendanceValidationService.validate_saveへ"), "E016保存手順が未対応")
    return {"mode": "save_rule_chain", "year": year, "month": month, "row": row, "normal": normal,
            "actual": actual, "expected": []}


WSV_HEADER = ("対象年月：2026年10月", "基準①・始業：09:00", "基準①・終業：18:00", "基準①・休憩：60分",
              "基準②・設定日：未入力")
WSV_LATENESS = ("勤務区分：遅刻", "勤務始業：09:30", "勤務終業：18:00", "勤務休憩：60分",
                "遅刻・早退時間：未入力", "作業内容：開発")
WSV_COMP = ("勤務区分：振休", "勤務始業：09:00", "勤務終業：17:30", "勤務休憩：60分",
            "作業内容：開発", "実働：7時間30分")
WSV_STANDARD = ("10月1日：勤務区分：通常勤務（空欄） / 勤務始業：09:00 / 勤務終業：18:00 / "
                "勤務休憩：60分 / 作業内容：開発")


def form_row(day=1, **values):
    return {"attendanceDay": day, "startTime": "", "endTime": "", "breakMinutes": "", "workTypeCode": "",
            "workDescription": "", "lateEarlyMinutes": "", **values}


def normal_form(day=1, **values):
    return form_row(day, **{**{"startTime": "09:00", "endTime": "18:00", "breakMinutes": "60",
                              "workDescription": "開発"}, **values})


def wsv_exact(case, lines, expected):
    require(tuple(case.inputs.splitlines()) == (*WSV_HEADER, *lines) and case.expected == expected,
            "一時保存の個別条件を再照合する必要がある")


def wsv_backend(case):
    key = case.test_id
    late = normal_form(startTime="09:30", workTypeCode="遅刻")
    if key == "WSV-BE-S-001":
        wsv_exact(case, ("勤務始業：09:00", "勤務終業：未入力"),
                  "E007等を警告一覧用の結果として返す\nDB保存成否は別試験")
        return {"mode": "validate_only", "rows": [form_row(startTime="09:00")],
                "target": ["E007", "error", "endTime", 1]}
    if key == "WSV-BE-S-008":
        wsv_exact(case, ("対象行：C/D/E/F/G/J/K/Qがすべて未入力", "基準①：正常"),
                  "対象行の日別エラーなし\n他行は通常どおり評価")
        return {"mode": "empty_row", "rows": [form_row()]}
    if key == "WSV-BE-S-005":
        wsv_exact(case, (*WSV_LATENESS, "利用者確認：未承認"),
                  "E016等の警告内容を返す\n未承認のまま下書き変更を許可しない")
        return {"mode": "block_save", "rows": [late], "target": ["E016", "error", "lateEarlyMinutes", 1]}
    if key == "WSV-BE-S-006":
        wsv_exact(case, (*WSV_LATENESS, "利用者確認：承認済み"), "入力違反は保存禁止にしない\n下書きとしてデータを保持")
        return {"mode": "approved_save", "rows": [late], "target": ["E016", "error", "lateEarlyMinutes", 1]}
    if key == "WSV-BE-S-009":
        wsv_exact(case, (*WSV_LATENESS, "保存時：承認済み"), "E016の未入力エラーを改めて検出\nエラーがあれば提出状態にしない")
        return {"mode": "reject_submit", "rows": [late], "target": ["E016", "error", "lateEarlyMinutes", 1]}
    raise Unsupported("一時保存の不足値・保存不能な型・保存前状態について再現可能なフィクスチャが必要")


def non_numbered_backend(case):
    if case.test_id == "X13-BE-001":
        require(case.inputs == "適用済み行：休出2\n有休1\n前休1\n後休1\n欠勤1\n特休1\n各行は前段検査を通過するfixture"
                and case.expected == "休日出勤2、欠勤1、有休2.0。特休を有休数へ足さない。", "日数集計の確認条件が異なる")
        return {"mode": "aggregate", "rows": [{"work_type_code": v} for v in
                ("休出", "休出", "有休", "前休", "後休", "欠勤", "特休")],
                "expected": {"holiday_work_days": 2, "absence_days": 1, "paid_leave_days": 2}}
    if case.test_id == "X14-BE-001":
        require(case.inputs == "C列に値あり5行（うち休出1行）\nC空欄の休業1行\nC空欄の欠勤1行"
                and case.expected == "総勤務日数6、通常出勤4。休業は通常出勤のC列件数には加えない。", "日数集計の確認条件が異なる")
        return {"mode": "aggregate", "rows": [{"start_time": "09:00", "work_type_code": "休出"}]
                + [{"start_time": "09:00"} for _ in range(4)]
                + [{"work_type_code": "休業"}, {"work_type_code": "欠勤"}],
                "expected": {"total_work_days": 6, "normal_work_days": 4}}
    raise Unsupported("番号外仕様の比較対象と、Webで実行できる関数の照合が必要")


def backend_case(case):
    if case.sheet.startswith("17"):
        return wsv_backend(case)
    if case.sheet.startswith("07"):
        require(case.spec_id not in {"X18", "X20"}, CALENDAR_LIMIT)
        return non_numbered_backend(case)
    if case.spec_id == "E016":
        return e016_save(case)
    if case.spec_id == "E005":
        return negative_e005(case)
    if case.spec_id == "E001":
        return two_settings(case)
    if case.spec_id == "E011":
        return compile_case(replace(case, expected="対象のE011違反なし。\n" + case.expected))
    if case.test_id == "E017-BE-P-029":
        require(case.precondition == "振休休憩：D=545,R=60" and "E017の警告" in case.expected, "E017の警告条件が異なる")
        year, month, row, normal, actual = matrix_input(case)
        return {"mode": "submit", "year": year, "month": month, "row": row, "normal": normal, "actual": actual,
                "expected": [["E017", "warning", "break_minutes"]]}
    if case.test_id == "E017-BE-P-033":
        raise Unsupported("同日の複数段階の警告について期待件数・内容の明示が必要")
    return compile_case(matrix_variant(case))


def front_row(data):
    row = data["row"]
    return form_row(
        int(str(row["attendance_day"])[-2:]),
        startTime=row["start_time"] or "", endTime=row["end_time"] or "",
        breakMinutes=row["break_minutes"] or "", workTypeCode=row["work_type_code"],
        workDescription=row["work_description"] or "", lateEarlyMinutes=row["late_early_minutes"] or "",
        holidayFlag=row.get("holiday_flag", 0), weekHolidayFlag=row.get("week_holiday_flag", False),
        actualWorkMinutes=data.get("actual"),
    )


def frontend_matrix(case):
    supported_step = case.procedure in (
        FE_STEP.format(case.operation), FE_STEP.format(case.operation).replace("対象ルール単体", "対象必須ルール単体")
    )
    if case.spec_id == "E016":
        supported_step = ("提出APIが返したE016" in case.expected or "E016" in case.procedure) and "validate_" not in case.procedure
    require(supported_step and case.operation in {"保存(S)", "提出(P)"}, "画面操作または検証範囲の個別確認が必要")
    require(case.spec_id != "E002", "無効な日付を画面に設定できる試験経路が必要")
    require(not (case.spec_id == "E014" and "状態・確認操作はQ03" in case.expected), "提出時の画面状態にQ03が残る")
    require(not (case.spec_id == "E017" and
                 (case.operation == "提出(P)" and "状態・確認操作はQ03" in case.expected or "複数段階" in case.expected)),
            "E017の画面上の警告・状態または件数が未確定")
    be_case = replace(case, layer="BE", sheet="04_BEテスト", procedure=MATRIX_STEP.format(case.operation))
    if case.spec_id == "E005" and "（元の値）" in case.inputs:
        data = negative_e005(be_case)
    elif case.spec_id == "E001" and "16日（2026-10-16）" in case.inputs:
        # The UI displays both fixture settings.
        data = two_settings(be_case)
    elif case.spec_id == "E016":
        year, month, row, normal, actual = matrix_input(be_case)
        explicit = case.expected
        if "E016を表示しない" in explicit or "E016を発生させない" in explicit or "E016なし" in explicit or "E016を返さない" in explicit:
            expected = []
        else:
            require(
                ("提出APIが返したE016" in explicit or "保存時もE016を検出" in explicit)
                and row["late_early_minutes"] is None, "E016の対象画面・期待結果が特定できない")
            expected = [["E016", "error", "late_early_minutes"]]
        data = {"year": year, "month": month, "row": row, "normal": normal, "actual": actual, "expected": expected}
    elif case.spec_id == "E011" and case.expected.startswith("対象の計算に必要な値が不足"):
        data = backend_case(be_case)
    else:
        data = compile_case(be_case)
    row = front_row(data)
    require(row["workTypeCode"] in {*WORK_TYPES, ""}, "UIの選択肢に存在しない勤務区分を入力できる契約が必要")
    return {"mode": "matrix_submit" if case.operation == "提出(P)" else "matrix_save", "year": data["year"],
            "month": data["month"], "rows": [row], "settings": data.get("settings", [data["normal"]]),
            "targets": [[code, level, FIELD_NAMES[field], row["attendanceDay"]] for code, level, field in data["expected"]]}


def wsv_frontend(case):
    e007 = ["E007", "error", "endTime", 1]
    e016 = ["E016", "error", "lateEarlyMinutes", 1]
    e014 = ["E014", "warning", "actualWorkMinutes", 1]
    e006 = ["E006", "error", "workDescription", 1]
    e003 = ["E003", "error", "actualWorkMinutes", 1]
    late = normal_form(startTime="09:30", workTypeCode="遅刻")
    comp = normal_form(endTime="17:30", workTypeCode="振休", actualWorkMinutes=450)
    key = case.test_id
    fixtures = {
        "WSV-FE-S-001": ((WSV_STANDARD, "10月2日：利用者入力の全項目が未入力"), "未入力行だけでは警告画面なし\n下書き保存可能",
                         "matrix_save", [normal_form()], []),
        "WSV-FE-S-002": (("10月1日～31日：勤務実績の利用者入力がすべて空欄",),
                         "日別行由来のエラー/警告なし\n保存可能（別の月次条件は対象外）",
                         "matrix_save", [form_row()], []),
        "WSV-FE-S-003": (("勤務区分：通常勤務（空欄）", "勤務始業：09:00", "勤務終業：未入力", "作業内容：開発"),
                         "E007を含む対象必須警告を一覧表示\n承認前は保存しない",
                         "pending", [form_row(startTime="09:00", workDescription="開発")], [e007]),
        "WSV-FE-S-004": (("勤務区分：通常勤務（空欄）", "勤務始業：09:00", "勤務終業：18:00", "勤務休憩：60分", "作業内容：未入力"),
                         "E006の未入力エラーを一覧表示\n確認後のみ下書き保存", "matrix_save",
                         [normal_form(workDescription="")], [e006]),
        "WSV-FE-S-005": (("勤務区分：通常勤務（空欄）", "勤務始業：09:00", "勤務終業：18:01", "勤務休憩：60分", "作業内容：開発"),
                         "E003など該当する判定可能なエラーを一覧表示\n確認後のみ下書き保存",
                         "matrix_save", [normal_form(endTime="18:01")], [e003]),
        "WSV-FE-S-007": (WSV_LATENESS, "ダイアログを閉じ入力は画面に残る\n保存APIを呼ばず、以前のDB状態を維持",
                         "cancel", [late], [e016]),
        "WSV-FE-S-008": (WSV_LATENESS, "E016を含む一覧を表示し承認操作可能\n下書き保存処理に進む",
                         "matrix_save", [late], [e016]),
        "WSV-FE-S-009": (WSV_LATENESS, "Q欄に紐付くE016の警告あり\n確認後のみ下書き保存",
                         "matrix_save", [late], [["E016", "warning", "lateEarlyMinutes", 1]]),
        "WSV-FE-S-010": (("勤務区分：早退", "勤務始業：09:00", "勤務終業：17:00", "遅刻・早退時間：未入力", "作業内容：開発"),
                          "E016の警告あり\n確認後のみ下書き保存", "matrix_save",
                          [form_row(startTime="09:00", endTime="17:00", workTypeCode="早退", workDescription="開発")],
                          [["E016", "warning", "lateEarlyMinutes", 1]]),
        "WSV-FE-S-011": (WSV_COMP, "E014警告が表示される\n承認前は未保存", "pending", [comp], [e014]),
        "WSV-FE-S-012": (WSV_COMP, "警告1件でもダイアログ表示\n承認後のみ下書き保存", "matrix_save", [comp], [e014]),
        "WSV-FE-S-017": (WSV_LATENESS, "「1行すべて未入力は保存時のチェック対象外」と表示\n表示だけでは未保存",
                          "notice", [late], [e016]),
    }
    require(key in fixtures, "一時保存の画面での個別操作・不足値・再入力を再現する処理が必要")
    lines, expected, mode, rows, targets = fixtures[key]
    wsv_exact(case, lines, expected)
    return {"mode": mode, "year": 2026, "month": 10, "rows": rows, "targets": targets}


def integration_case(case):
    key = case.test_id
    incomplete = normal_form(endTime="")
    missing_note = normal_form(day=2, workDescription="")
    late = normal_form(startTime="09:30", workTypeCode="遅刻")
    comp = normal_form(endTime="17:30", workTypeCode="振休")
    e007 = ["E007", "error", "endTime", 1]
    e006 = ["E006", "error", "workDescription", 2]
    e014 = ["E014", "warning", "actualWorkMinutes", 1]
    e016 = ["E016", "error", "lateEarlyMinutes", 1]
    mixed = ("10月1日：終業未入力", "10月2日：作業内容未入力")
    cases = {
        "WSV-IT-S-001": (mixed, "検出した全件をダイアログ表示\n画面入力は残り、DBの前回保存値は維持",
                         "cancel", [incomplete, missing_note], [e007, e006], "normal"),
        "WSV-IT-S-002": (mixed, "全件を表示し承認できる\n両行のデータを保持、下書きのまま",
                         "approve", [incomplete, missing_note], [e007, e006], "normal"),
        "WSV-IT-S-004": (("勤務始業：09:00", "勤務終業：未入力", "保存時：承認済み"),
                         "E007などの提出エラーを表示\n提出済みにせず下書きを保持", "reject_submit",
                         [incomplete], [e007], "approved"),
        "WSV-IT-S-007": (WSV_LATENESS, "再読込時に旧警告文が自動表示されない\n入力データだけ保持。次の保存/提出で再判定",
                         "reload", [late], [e016], "empty"),
        "WSV-IT-S-008": (("10月1日：勤務区分：振休 / 勤務始業：09:00 / 勤務終業：17:30 / 勤務休憩：60分 / 作業内容：開発 / 実働：7時間30分",
                          "10月2日：始業09:00、終業未入力"),
                         "E014警告とE007エラーを全件表示\n一度の確認操作で下書き保存",
                         "approve", [comp, form_row(day=2, startTime="09:00")],
                         [e014, ["E007", "error", "endTime", 2]], "empty"),
        "WSV-IT-S-009": ((WSV_STANDARD, "10月2日：すべて未入力"),
                         "空欄行だけではエラーを作らない\nエラーなしなら直接保存",
                         "save", [normal_form()], [], "empty"),
        "WSV-IT-S-010": (WSV_COMP, "警告一覧を表示\n未承認の保存要求でDB更新しない",
                          "pending", [comp], [e014], "empty"),
    }
    if key in cases:
        lines, expected, mode, rows, targets, seed = cases[key]
        wsv_exact(case, lines, expected)
    elif key == "WSV-IT-S-006":
        require(tuple(case.inputs.splitlines()) == (*WSV_HEADER[:4], "勤務区分：通常勤務（空欄）", "勤務始業：09:00",
                "勤務終業：18:00", "勤務休憩：60分", "遅刻・早退時間：0時間", "作業内容：開発")
                and case.expected == "E016/E017を含め、0の未入力誤判定がない。他のルールも正常なら確認画面なし\n業務エラーがなければ直接下書き保存",
                "0時間の画面入力条件が異なる")
        mode, rows, targets, seed = "save", [normal_form(lateEarlyMinutes="0")], [], "empty"
    elif key in {"E008-IT-S-002", "E008-IT-P-002"}:
        require(case.inputs == "前提：明記のない項目は正常値を使用\n平日・欠勤\n始業=00:00\n終業/休憩空欄"
                and "E008" in case.expected, "0時の結合条件が異なる")
        mode = "save_confirm" if case.operation == "保存(S)" else "reject_submit_edited"
        rows, targets, seed = [form_row(startTime="00:00", workTypeCode="欠勤")], [["E008", "error", "startTime", 1]], "normal"
    elif key in {"E006-IT-S-001", "E006-IT-P-001", "E015-IT-S-001", "E015-IT-P-001"}:
        patterns = {
            "E006": "前提：明記のない項目は正常値を使用\n平日・通常\n09:00–18:00/60\n作業内容空欄\n基準09:00–18:00/60\n他の日は正常",
            "E015": "前提：明記のない項目は正常値を使用\n通常・平日\n09:00–18:00\n休憩55\n作業内容：開発\n基準09:00–18:00/60",
        }
        require(case.inputs == patterns[case.spec_id] and case.spec_id in case.expected, "結合ケースの前提が異なる")
        mode = "save_confirm" if case.operation == "保存(S)" else "reject_submit_edited"
        row = normal_form(workDescription="") if case.spec_id == "E006" else normal_form(breakMinutes="55")
        rows = [row]
        targets = [[case.spec_id, "error", "workDescription" if case.spec_id == "E006" else "breakMinutes", 1]]
        seed = "normal"
    elif key in {"E011-IT-S-001", "E011-IT-P-001"}:
        require(case.inputs == "前提：明記のない項目は正常値を使用\n土曜・休出\n09:00–16:00\n休憩60\n作業内容：開発"
                and "週フラグがFalseでもE011を追加しない" in case.expected, "土曜の休出条件が異なる")
        mode = "code_absent_save" if case.operation == "保存(S)" else "code_absent_submit"
        rows, targets, seed = [normal_form(day=3, endTime="16:00", workTypeCode="休出")], [], "normal"
    elif key in {"E011-IT-S-002", "E011-IT-P-002"}:
        require(case.inputs == "前提：明記のない項目は正常値を使用\n平日・休出\n始業/終業/休憩空欄"
                and "区分と日付だけで確定" in case.expected, "平日の休出条件が異なる")
        mode = "save_confirm" if case.operation == "保存(S)" else "reject_submit_edited"
        rows, targets, seed = [form_row(workTypeCode="休出", workDescription="開発")], [["E011", "error", "workTypeCode", 1]], "normal"
    elif key in {"E016-IT-P-001", "E016-IT-P-002"}:
        require(case.expected.startswith(("保存は通るが、提出APIがE016", "提出APIがE016を返し")) and "Q" in case.inputs,
                "E016提出の期待条件が異なる")
        if key.endswith("001"):
            require(case.inputs == "前提：明記のない項目は正常値を使用\n平日・遅刻\n始業09:30\n終業18:00\n休憩60\n作業内容：開発\nQ空欄",
                    "遅刻の提出条件が異なる")
            row = late
        else:
            require(case.inputs == "前提：明記のない項目は正常値を使用\n2026-10-01（平日）：\n勤務区分=早退\n始業09:00\n終業17:30\n休憩60\n作業内容：開発\nQ=None（未入力）\n他行正常fixture",
                    "早退の提出条件が異なる")
            row = normal_form(endTime="17:30", workTypeCode="早退")
        mode, rows, targets, seed = "reject_submit_edited", [row], [e016], "normal"
    elif key in {"E017-IT-S-001", "E017-IT-P-001"}:
        require(case.inputs == "前提：明記のない項目は正常値を使用\n勤務区分：遅刻\nQ=0.30時間（18分）\nその他値は対象判定に影響しないfixture"
                and "UIが分なら18分" in case.expected, "E017の入力単位が異なる")
        # The Excel allows normal values in fields unrelated to the declared Q-unit check.
        mode = "save_confirm" if case.operation == "保存(S)" else "reject_submit_edited"
        rows, targets, seed = [normal_form(workTypeCode="遅刻", lateEarlyMinutes="18")], [["E017", "error", "lateEarlyMinutes", 1]], "normal"
    else:
        require("E016" not in key or "BE保存もE016なし" not in case.expected and "保存APIもE016を返さない" not in case.expected,
                Q_CONFLICT)
        if "時=9" in case.inputs:
            raise Unsupported(PARTIAL)
        raise Unsupported("結合ケースの画面・API操作または正常月の個別アダプタが必要")
    return {"mode": mode, "year": 2026, "month": 10, "rows": rows, "targets": targets, "seed": seed}


def layer_group(case):
    if case.sheet.startswith("07"):
        return "番号外・その他"
    if case.sheet.startswith("17"):
        return "一時保存・画面状態"
    return "提出" if "提出" in case.operation else "保存"


def node_for(case):
    if case.layer == "BE":
        return f"{BACKEND_FILE}::test_attendance_excel_remaining[{case.test_id}]"
    file = FRONT_FILE if case.layer == "FE" else IT_FILE
    return f"{file}::{title_for(case)}"


def title_for(case):
    return f"勤務実績 Excel照合 {case.test_id}"


def metadata_for(case, node):
    item = {"testId": case.test_id, "type": "Backend" if case.layer == "BE" else "Frontend",
            "testLayer": case.layer, "screenName": "勤務実績", "testName": title_for(case), "nodeid": node,
            "input": case.inputs, "expected": case.expected}
    if re.fullmatch(r"[EW]\d{2,3}", case.spec_id):
        item["specId"] = case.spec_id
    return item


def extend(cases, decisions, write_tests):
    prior = baseline(cases, decisions)
    be, front, bm, fm = {}, {}, [], []
    for key, original in prior.items():
        case = cases[key]
        decision = decisions[key]
        decision["previous_class"] = original["class"]
        if original["class"] == "E":
            decision["excluded"] = True
            continue
        if original["class"] in ("A", "B"):
            decision["previous_result"] = original["result"]
            continue
        if original["class"] == "C":
            decision["original_why"] = decision["why"]
        compiler = {"BE": backend_case, "FE": frontend_matrix, "IT": integration_case}[case.layer]
        if case.layer == "FE" and case.sheet.startswith("17"):
            compiler = wsv_frontend
        if case.layer == "FE" and case.sheet.startswith("07"):
            compiler = lambda case: require(False, "番号外のUI操作・表示は専用処理が必要")
        decision["group"] = layer_group(case)
        try:
            data = compiler(case)
        except Unsupported as issue:
            reason = str(issue)
            if "時・分の入力表現未対応" in reason:
                reason = PARTIAL
            decision["remaining_reason"] = reason
        else:
            node = node_for(case)
            decision.update({"class": "B", "why": "今回の追加アダプタでExcel条件を検証", "nodeid": node,
                             "scope": {"FE": "画面＋模擬API", "BE": "Backend実装", "IT": "画面＋Flask＋偽リポジトリ"}[case.layer]})
            if case.layer == "BE":
                be[key] = {"spec": case.spec_id, **data}
                bm.append(metadata_for(case, node))
            else:
                front[key] = {"layer": case.layer, "title": title_for(case), "spec": case.spec_id, **data}
                fm.append(metadata_for(case, node))
    for path, content in ((BE_FIXTURE, be), (BE_META, bm), (FRONT_FIXTURE, front), (FRONT_META, fm)):
        if write_tests:
            write_json(path, content)
        elif not path.exists() or read_json(path) != content:
            raise ValueError(f"Generated tests differ from {path}. Recheck the Excel inputs and use --write-tests.")
    return {"baseline": prior, "generated": dict(Counter(["BE"] * len(be) + [item["layer"] for item in front.values()]))}
