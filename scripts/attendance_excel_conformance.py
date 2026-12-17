"""Compile the approved conformance scope from the 113-case workbook."""
from collections import Counter
from dataclasses import replace

from attendance_excel_batch import ROOT, MATRIX_STEP, load_workbook, matrix_input, read_json, require, write_json
from attendance_excel_final import partial_matrix, raw_time
from attendance_excel_remaining import FE_STEP, form_row, front_row, metadata_for, node_for, normal_form, title_for
from attendance_excel_review import backend_case as undated_setting

PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID残り113件検証_20261128.xlsx"
FIXTURE = ROOT / "frontend/tests/fixtures/attendance_excel_conformance.json"
META = ROOT / "frontend/tests/metadata/AttendanceExcelConformance.metadata.json"
FRONT_FILE = "frontend/tests/components/attendance/AttendanceExcelConformance.test.tsx"
GROUP = {"A": "A", "B": "B", "D": "C", "E": "D"}


def population(cases, decisions):
    work = load_workbook(PRIOR, read_only=True, data_only=True)
    try:
        previous = list(work["113件全件対応・全1848件"].values)[1:]
        held = list(work["今回保留の正式ID"].values)[1:]
    finally:
        work.close()
    assert len(previous) == 1848 and {r[0] for r in previous} == cases.keys()
    assert len(held) == len({r[0] for r in held}) == 103
    assert Counter(r[31] for r in held) == {"A": 69, "B": 18, "C": 11, "D": 2, "E": 3}
    assert {r[0] for r in held} == {r[0] for r in previous if r[6] == "対象内・未統合"}
    counts = Counter()
    for r in previous:
        decision = decisions[r[0]]
        assert r[10] == decision.get("nodeid"), r[0]
        if r[6] == "対象外":
            assert decision.get("excluded")
            counts["excluded"] += 1
        elif r[10]:
            counts[r[7]] += 1
            decision.update(previous_result=r[7], previous_note=r[15])
    assert counts == {"PASS": 1527, "FAIL": 95, "excluded": 123}
    for r in held:
        case = cases[r[0]]
        assert (case.sheet, case.row, case.layer, case.precondition, case.inputs, case.operation,
                case.procedure, case.expected) == (r[1], r[2], r[3], r[20], r[21], r[23], r[24], r[25]), r[0]
        yield case, r[31], r[15], r[33]


def frontend_settings(case):
    if case.test_id == "WSV-FE-S-016":
        require(case.operation == "保存" and case.inputs.splitlines() == [
            "基準①・始業：09:00", "基準①・終業：未入力", "基準①・休憩：未入力",
            "勤務実績の1行：利用者入力すべて未入力",
        ] and case.expected == "E001警告一覧を表示\n確認後のみ下書き保存", "空欄行の前提が異なる")
        return {"mode": "settings_save", "seed": "empty", "year": 2026, "month": 10,
                "rows": [form_row()], "targets": [["E001", "error", "normalWorkTime", None]],
                "settings": [{"effective_from_day": 1, "effective_to_day": 31,
                              "start_time": "09:00", "end_time": None, "break_minutes": None}]}
    require(case.procedure == FE_STEP.format(case.operation), "基準のFE単体手順に一致しない")
    be = replace(case, layer="BE", sheet="04_BEテスト", procedure=MATRIX_STEP.format(case.operation))
    data = undated_setting(be, "E") if case.test_id.endswith("-022") else partial_matrix(be)
    return {"mode": "settings_submit" if case.operation == "提出(P)" else "settings_save",
            "seed": "normal" if case.operation == "提出(P)" else "empty",
            "year": data["year"], "month": data["month"], "rows": [front_row(data)],
            "targets": [["E001", "error", "normalWorkTime", 1]] if data["expected"] else [], "settings": data["settings"]}


def frontend_matrix(case):
    require(case.procedure == FE_STEP.format(case.operation), "FEの操作条件が異なる")
    year, month, row, normal, actual = matrix_input(case, raw_time)
    work_row = front_row({"row": row, "actual": actual})
    action = "submit" if case.operation == "提出(P)" else "save"
    common = {"year": year, "month": month, "settings": [normal], "seed": "empty"}
    if case.spec_id == "E002":
        require(row["attendance_day"] == "2026-02-30", "無効日付を入力する条件が異なる")
        positive = case.expected.startswith(("E002の入力違反", "E002の業務ルール違反", "E002の停止エラー"))
        require(positive or case.test_id.endswith("-009"), "E002の日別行除外が異なる")
        return {**common, "mode": f"date_{action}", "rows": [{**work_row, "attendanceDay": 1, "workDate": row["attendance_day"]}],
                "targets": [["E002", "error", "attendanceDay", 1]] if positive else []}
    if case.spec_id == "E018":
        blank = row["work_type_code"] == "\u3000\u3000"
        require(case.expected.startswith("対象のE018違反なし。" if blank else ("E018の業務ルール違反" if action == "save"
                else "E018の停止エラー")), "勤務区分の期待結果が異なる")
        return {**common, "mode": f"work_type_{action}", "seed": "normal", "rows": [work_row],
                "targets": [] if blank else [["E018", "error", "workTypeCode", 1]]}
    require(case.spec_id == "E008" and case.expected.startswith("対象のE008違反なし。"),
            "時刻形式とE008の期待結果が異なる")
    return {**common, "mode": f"partial_{action}", "rows": [work_row], "targets": []}


def integration(case):
    if case.test_id == "E008-IT-P-001":
        require(case.operation == "提出(P)" and case.expected.startswith("E008で拒否")
                and case.inputs.splitlines()[1:] == ["平日・欠勤", "始業の時=9", "その他時間空欄"], "結合の部分時刻が異なる")
        return {"mode": "conformance_partial_submit", "seed": "normal", "year": 2026, "month": 10,
                "rows": [form_row(startTime="09:", workTypeCode="欠勤")],
                "targets": [["E008", "error", "startTime", 1]]}
    if case.test_id == "E018-IT-S-001":
        require(case.operation == "保存(S)" and "APIに勤務区分=不明を直接送信" in case.inputs
                and "API直送ケースは画面検査を迂回" in case.procedure
                and "キャンセルなら保存せず" in case.expected, "勤務区分の結合操作が異なる")
        return {"mode": "save_confirm", "directType": True, "seed": "normal", "year": 2026, "month": 10,
                "rows": [normal_form(workTypeCode="不明")], "targets": [["E018", "error", "workTypeCode", 1]]}
    return None


def extend(cases, decisions, write_tests):
    records, fixtures, metadata = {}, {}, []
    for case, group, prior, judgment in population(cases, decisions):
        key = case.test_id
        d = decisions[key]
        if group == "C":
            continue
        group = GROUP[group]
        data = None
        if group == "A" and case.layer == "FE" and case.spec_id == "E001":
            data = frontend_settings(case)
            detail = "取得した基準時刻の欠落をE001として検出。日次の空欄除外と独立。"
        elif group in {"A", "B"} and case.layer == "FE":
            data = frontend_matrix(case)
            detail = {
                "E002": "日付の直接入力、E002の表示、対象外日付の保存拒否と空欄行の除外。",
                "E008": "時のみでE008を判定し、分のみ・終業のみの値は形式エラーとして残す。",
                "E018": "勤務区分の直接入力。Excelの全角空白2文字は通常勤務、定義外はE018。",
            }[case.spec_id]
        elif group == "A" and (data := integration(case)):
            detail = "画面とAPI直送の両方の判定を検証。承認前または提出拒否時の保存状態を確認。"
        else:
            detail = prior
            if group == "A":
                judgment = "基準時刻の片側を保存済み設定として保持するには、DBに適合する表現または未保存設定の承認・適用契約が必要。"
            elif group == "C":
                judgment = "ExcelはVBAの週状態を記録しWebのE011へ再導入しないと指定。独立した月・週状態の用途と適用範囲が未確定。"
            else:
                judgment = "祝日マスタの調査・変更・追加テストは対象外。保留状態を維持。"
        records[key] = {"conformance_group": group, "app_change": detail if data else None,
                        "hold_detail": detail if not data else None, "action": judgment if not data else None}
        if not data:
            continue
        node = f"{FRONT_FILE}::{title_for(case)}" if case.layer == "FE" else node_for(case)
        scope = ("実勤務実績画面・jsdom。Flaskの実ハンドラ、認証と保存先はfixture。"
                 if case.layer == "FE" else "勤務実績画面・Flaskの実ルート、本番認証とDBはfixture。")
        if case.layer == "FE" and case.spec_id == "E001":
            scope += " Excel指定に従い、基準設定の取得データに欠落を設定。基準設定DBへの登録は別検証。"
        d.update({"class": "B", "nodeid": node, "scope": scope, "why": detail})
        fixtures[key] = {**data, "title": title_for(case), "layer": case.layer, "spec": case.spec_id}
        item = metadata_for(case, node)
        item.update(excelSheet=case.sheet, excelRow=case.row, precondition=case.precondition,
                    procedure=case.procedure, verificationScope=scope)
        metadata.append(item)
    assert Counter(r["conformance_group"] for r in records.values()) == {"A": 69, "B": 18, "C": 2, "D": 3}
    for path, value in ((FIXTURE, fixtures), (META, metadata)):
        if write_tests:
            write_json(path, value)
        elif read_json(path) != value:
            raise ValueError(f"Fixture or metadata differs from Excel: {path}")
    return {"conformance": records, "conformance_generated": dict(Counter(r["layer"] for r in fixtures.values()))}
