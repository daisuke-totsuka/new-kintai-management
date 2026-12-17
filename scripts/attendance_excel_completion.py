"""Compile confirmed cases and disposition each of the previous 113 holds."""
from collections import Counter
import re

from attendance_excel_batch import (
    ROOT, MATRIX_STEP, expected_matrix, load_workbook, matrix_input, read_json, require, write_json,
)
from attendance_excel_final import raw_time, source_parts
from attendance_excel_remaining import FE_STEP, front_row, metadata_for, node_for, title_for

PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID残り149件検証_20261128.xlsx"
BE_NODE = "backend/tests/test_attendance_excel_completion.py::test_attendance_excel_completion"
BE_FIXTURE = ROOT / "backend/tests/fixtures/attendance_excel_completion.json"
BE_META = ROOT / "backend/tests/metadata/attendance_excel_completion.metadata.json"
FE_FIXTURE = ROOT / "frontend/tests/fixtures/attendance_excel_completion.json"
FE_META = ROOT / "frontend/tests/metadata/AttendanceExcelCompletion.metadata.json"
REASONS = {"Webの入力・応答経路": "A", "対象判定に未到達": "B", "Excelの条件・期待結果の確定": "C",
           "対象機能がWebに未移植": "D", "作業範囲外": "E"}
WARNING_FE = {"E014-FE-P-001", "E017-FE-P-027", "E017-FE-P-029", "E017-FE-P-031"}


def population(cases, decisions):
    book = load_workbook(PRIOR, read_only=True, data_only=True)
    try:
        rows = list(book["149件追加対応・全1848件"].values)[1:]
        holds = list(book["今回の未統合・正式ID"].values)[1:]
    finally:
        book.close()
    assert len(rows) == 1848 and {r[0] for r in rows} == cases.keys()
    assert len(holds) == len({r[0] for r in holds}) == 113
    assert {r[0] for r in holds} == {r[0] for r in rows if r[6] == "対象内・未統合"}
    assert Counter(REASONS[r[14]] for r in holds) == dict(A=69, B=18, C=21, D=2, E=3)
    registered = Counter()
    for row in rows:
        d = decisions[row[0]]
        assert d.get("nodeid") == row[10], row[0]
        if row[6] == "対象外":
            assert d.get("excluded"), row[0]
            registered["excluded"] += 1
        elif row[10]:
            d.update(previous_result=row[7], previous_note=row[15])
            registered[row[7]] += 1
    assert registered == {"PASS": 1518, "FAIL": 94, "excluded": 123}
    for row in holds:
        case = cases[row[0]]
        assert (case.sheet, case.row, case.layer, case.spec_id, case.precondition,
                case.inputs, case.operation, case.procedure, case.expected) == (
            row[1], row[2], row[3], row[4], row[20], row[21], row[23], row[24], row[25],
        ), case.test_id
        yield case, REASONS[row[14]], row[15:18]


def warning_case(case):
    submitting = "提出(P)"
    frontend = case.layer == "FE"
    template = FE_STEP if frontend else MATRIX_STEP
    require(case.operation == submitting and case.procedure == template.format(submitting),
            "警告の単体検証範囲が異なる")
    year, month, row, normal, actual = matrix_input(case)
    require(case.expected.startswith(f"{case.spec_id}の警告（VBAは続行）。") and
            "状態・確認操作はQ03の確定待ち" in case.expected and row["work_type_code"] == "振休",
            "警告と未確定の状態遷移を分離できない")
    if not frontend:
        # Official Excel links D=545/R=30 to multiple stages. Module1 has two
        # independent warning branches here: 545>360, then 545-60>480.
        require(case.precondition == "振休休憩：D=545,R=30"
                and "複数段階の警告発生も照合対象" in case.expected
                and (row["start_time"], row["end_time"], row["break_minutes"], normal["break_minutes"], actual)
                == ("09:00", "18:05", "30", 60, 515), "複数段階の元条件が異なる")
        return {"mode": "warning_stages", "year": year, "month": month, "row": row, "settings": [normal],
                "actual": actual, "targets": [["E017", "warning", "break_minutes"]] * 2}
    target_field = {"E014": "actualWorkMinutes", "E017": "breakMinutes"}[case.spec_id]
    return {"mode": "warning_presentation", "year": year, "month": month, "settings": [normal],
            "rows": [front_row({"row": row, "actual": actual})],
            "targets": [[case.spec_id, "warning", target_field, 1]]}


def setting_case(case):
    require(case.inputs.splitlines() == ["基準①：09:00–18:00", "休憩60", "A44=16",
                                        "基準②10:00–19:00", "休憩45", "1日から順にループ"]
            and case.procedure == case.inputs, "基準切替の日順・設定が異なる")
    day = int(re.search(r"(15|16|17)日$", case.precondition)[1])
    expected = [540, 1080, 60] if "基準①09:00–18:00/60分" in case.expected else [600, 1140, 45]
    require(("基準②10:00–19:00/45分" in case.expected) == (day >= 16) and "原本照合が必要" in case.expected,
            "適用される基準の指定が異なる")
    return {"mode": "setting_switch", "day": day, "expected": expected,
            "settings": [
                {"effective_from_day": 1, "effective_to_day": 15, "start_time": "09:00", "end_time": "18:00", "break_minutes": 60},
                {"effective_from_day": 16, "effective_to_day": 31, "start_time": "10:00", "end_time": "19:00", "break_minutes": 45},
            ]}


def adapter(case):
    if case.test_id in WARNING_FE or case.test_id == "E017-BE-P-033":
        return warning_case(case)
    if case.spec_id == "X02":
        return setting_case(case)
    if case.test_id == "X10-BE-010":
        require(case.inputs.splitlines() == ["深夜開始1320", "深夜終了1320", "休憩開始1300", "休憩終了1400"]
                and case.procedure == case.inputs and case.expected == "同時刻分岐の返却候補0。", "深夜区間の条件が異なる")
        # 06_E番号外処理 explicitly specifies zero for this endpoint equality.
        # Module1 calc_midnight_rest lines 2211–2213 confirm it independently.
        return {"mode": "midnight_overlap", "night": [1320, 1320], "break_interval": [1300, 1400], "expected": 0}
    if case.test_id == "W01-BE-001":
        require(case.inputs == '空欄表現=null/空文字/未送信\n入力値=数値0/文字列"0"'
                and case.procedure == case.inputs and case.expected.startswith("数値0は入力あり。")
                and "未送信時の既存値マージはAPI契約を確認" in case.expected, "未入力、0、更新の検証範囲が異なる")
        return {"mode": "zero_and_missing", "sent_variants": [None, "", 0, "0"]}
    return None


def unresolved(case, group):
    key, spec = case.test_id, case.spec_id
    if group == "E":
        return ("④", "正式IDと保留状態のみ管理", "作業範囲の指定が必要。")
    if group == "D":
        return ("③", "AttendanceValidationService.validate_submit", "月初Trueと土曜・日曜をまたぐ状態の必要性を確認。"
                "必要ならVBA互換の状態をWeb E011と独立させる。")
    if group == "B":
        return ("③", "勤務実績画面 saveCurrentRows → collectDetailedFormatErrors → 月次保存／提出",
                "対象E008の不発生は明記済み。他ルールで止まってよいが、対象を判定した証跡を取得できる経路が必要。")
    if group == "A":
        route, question = {
            "E001": ("通常勤務設定画面 → PUT /api/attendance/normal-work-time → 月次GET → 勤務実績画面",
                     "空欄側と数値0を区別して保持し、勤務実績に渡せる設定・API表現を定義。"),
            "E002": ("勤務実績画面の日付固定セル → 月次保存・提出",
                     "固定セルに代わる編集・取込で元の無効年月日を渡すか、画面試験の適用範囲を確定。"),
            "E018": ("勤務実績画面のマスタ由来select → POST /api/attendance/monthly の確認／取消",
                     "定義外値を入力可能にするか、直接送信時の応答・確認と画面操作をどう結ぶか確定。"),
            "E008": ("勤務実績画面 → POST /api/attendance/monthly/submit（保存済み行）",
                     "時だけの行を保持し、提出APIがその行を検証できる入力・保存契約を決める。"),
        }[spec]
        if key.endswith("-022"):
            question = "基準②の適用日なしと時だけの設定を取得できる表現を確定。"
        if key == "WSV-FE-S-016":
            question = "終業・休憩の全欠落を表す設定条件と空欄行を越えてE001判定する責務を確認。"
        return ("③", route, question)
    route, question = {
        "E016": ("保存時の validate_save／validate_save_business または勤務実績画面 → 月次保存",
                 "Q空欄をE016として表示・確認するか、非検出で未入力のまま再読込するかを正式Excelで統一。"),
        "E017": ("勤務実績画面 → 月次提出 → 警告一覧",
                 "同一文言のE017が複数段階で発生したとき、画面に各段階を表示するか集約するか、および提出後の状態を確定。"),
        "W01": ("勤務実績画面 → 月次保存／提出と再取得",
                "「始業9」の分を空欄とするか0とするか、正常行を部分コミットするかを確定。"),
        "X01": ("勤務実績画面の再検証・前回結果の表示",
                "Q3/T3/R7/S7/A40の各表示をWeb上に対応させるか、Excel専用とするかを確定。"),
        "X12": ("勤務実績画面の深夜時間表示と月次集計",
                "Rの○・Sの文字列6・月フラグの単位、表示位置とWebでの有無を確定。"),
        "X16": ("勤務実績画面 → 月次提出、編集可否",
                "A40消去・セル範囲保護・Q3移動のうちWebが保障する表示と編集禁止範囲を確定。"),
        "X17": ("勤務実績画面 → POST /api/attendance/monthly/unlock → 再表示",
                "再編集で初期化する完了・警告・集計と、保持するA40/R/Sおよび選択肢再設定の対応を確定。"),
    }[spec]
    return ("④", route, question)


def resolved_details(case, data):
    mode = data["mode"]
    if mode == "warning_presentation":
        return ("①", "勤務実績画面 → POST /api/attendance/monthly/submit → 警告一覧",
                "Excelが明記した警告種別と対象項目を画面で検証。Q03の提出後の状態・承認操作は引き続き要確定。")
    if mode == "warning_stages":
        return ("②", "AttendanceValidationService.validate_submit → 振休の休憩判定",
                "Excel 02のREST1/REST2とModule1 1006～1023行で2段階。Q03提出状態はこのBE単体の対象外。")
    if mode == "setting_switch":
        return ("①", "AttendanceValidationService.validate_submit → 日別の比較基準",
                "Excel 06とModule1 345～365行で日がA44に一致すると切替。15/16/17日の実際の比較基準を観測。")
    if mode == "midnight_overlap":
        return ("①", "MidnightWorkService._overlap_minutes（深夜区間に重なる休憩の単体）",
                "Excel 06と原本calc_midnight_rest 2211～2213行の同時刻=0で確定。日跨ぎの勤務全体は別仕様。")
    return ("①", "日別入力正規化とPOST /api/attendance/monthly／GET再取得",
            "数値0と文字列0の入力扱いを検証し、null・空文字・未送信は別々に実測。既存値を保持すべきかはExcelで未規定。")


def extend(cases, decisions, write_tests):
    inventory, probes, be, fe = {}, {}, {}, {}
    bm, fm = [], []
    for case, group, (prior, next_step, web) in population(cases, decisions):
        key, d = case.test_id, decisions[case.test_id]
        data = adapter(case)
        if data is None:
            category, route, judgment = unresolved(case, group)
            if group == "B":
                year, month, row, normal, actual = matrix_input(case, raw_time)
                require(expected_matrix(case, row) == [] and source_parts(case.inputs), "E008不発生の入力が異なる")
                probes[key] = {"title": key, "layer": "FE", "spec": case.spec_id,
                               "mode": "format_probe_submit" if case.operation == "提出(P)" else "format_probe_save",
                               "year": year, "month": month, "settings": [normal], "targets": [],
                               "rows": [front_row({"row": row, "actual": actual})]}
        else:
            category, route, judgment = resolved_details(case, data)
            node = f"{BE_NODE}[{key}]" if case.layer == "BE" else node_for(case)
            scope = ("Backend業務処理またはFlaskテストクライアント。必要な設定のみfixture化。"
                     if case.layer == "BE" else "実画面・jsdom。Excel指定の取得・実働値・API警告応答はfixture。")
            d.update({"class": "B", "nodeid": node, "scope": scope, "why": judgment})
            meta = metadata_for(case, node)
            meta.update(excelSheet=case.sheet, excelRow=case.row, precondition=case.precondition,
                        procedure=case.procedure, verificationScope=scope)
            if case.layer == "BE":
                be[key] = {**data, "spec": case.spec_id}
                bm.append(meta)
            else:
                fe[key] = {**data, "layer": case.layer, "spec": case.spec_id, "title": title_for(case)}
                fm.append(meta)
        inventory[key] = {"completion_group": group, "category": category, "route": route, "judgment": judgment,
                          "previous_hold": prior, "proposed_change": web if not data else None,
                          "next_step": next_step if not data else None}
    for path, value in ((BE_FIXTURE, be), (BE_META, bm), (FE_FIXTURE, fe), (FE_META, fm)):
        if write_tests:
            write_json(path, value)
        elif read_json(path) != value:
            raise ValueError(f"Fixture or metadata differs from Excel: {path}")
    return {"completion": inventory, "completion_probes": probes,
            "completion_generated": dict(Counter(["BE"] * len(be) + [r["layer"] for r in fe.values()]))}
