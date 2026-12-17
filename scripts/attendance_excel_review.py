"""Review the 149 remaining official IDs against the current UI and service entry points."""
from collections import Counter

from attendance_excel_batch import (
    BLANK_TIME, MATRIX_STEP, ROOT, expected_matrix, load_workbook, matrix_input,
    read_json, require, write_json,
)
from attendance_excel_final import raw_time, source_parts
from attendance_excel_remaining import (
    CALENDAR_LIMIT, FE_STEP, form_row, front_row, matrix_variant, metadata_for,
    node_for, normal_form, title_for, wsv_exact,
)

PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID最終整理_20261126.xlsx"
BE_TEST = "backend/tests/test_attendance_excel_review.py::test_attendance_excel_review"
BE_FIXTURE = ROOT / "backend/tests/fixtures/attendance_excel_review.json"
BE_META = ROOT / "backend/tests/metadata/attendance_excel_review.metadata.json"
FE_FIXTURE = ROOT / "frontend/tests/fixtures/attendance_excel_review.json"
FE_META = ROOT / "frontend/tests/metadata/AttendanceExcelReview.metadata.json"
GROUPS = {"A": 67, "B": 20, "C": 18, "D": 14, "E": 2, "F": 28}


def reviewed_population(cases, decisions):
    book = load_workbook(PRIOR, read_only=True, data_only=True)
    try:
        rows = list(book["最終整理・全1848件"].values)[1:]
        held = list(book["未統合・正式ID一覧"].values)[1:]
    finally:
        book.close()
    assert len(rows) == 1848 and {r[0] for r in rows} == cases.keys()
    assert len(held) == len({r[0] for r in held}) == 149
    assert Counter(r[4] for r in held) == GROUPS
    assert {r[0] for r in held} == {r[0] for r in rows if r[5] == "対象内・未統合"}
    results = Counter()
    for r in rows:
        key, decision = r[0], decisions[r[0]]
        assert r[10] == decision.get("nodeid"), key
        if r[5] == "対象外":
            assert decision.get("excluded"), key
            results["excluded"] += 1
        elif r[10]:
            decision.update(previous_result=r[7], previous_note=r[13])
            results[r[7]] += 1
    assert results == {"PASS": 1515, "FAIL": 61, "excluded": 123}
    for key, layer, spec, position, group, operation, _, _, inputs, expected, reason, *_ in held:
        case = cases[key]
        assert (layer, spec, position, operation, inputs, expected) == (
            case.layer, case.spec_id, f"{case.sheet} {case.row}行", case.operation, case.inputs, case.expected,
        ), key
        yield case, group, reason


def backend_case(case, group):
    undated = group == "E"
    verify = matrix_variant(case)
    require(verify.procedure == MATRIX_STEP.format(case.operation), "Backend操作・検証範囲が異なる")
    year, month, row, normal, actual = matrix_input(case, raw_time, allow_undated_second=undated)
    expected = expected_matrix(case, row)
    require(expected == [], "対象エラーなしの条件が異なる")
    settings = [normal]
    if undated:
        parts = {k: v for k, _, v in (line.partition("：") for line in case.inputs.splitlines())}
        require(case.spec_id == "E001" and parts["基準②・設定日（A44）"] == "未入力"
                and parts["基準②・始業（C44/D44）"] == "時=10、分=未入力（時だけ入力）"
                and parts["基準②・終業（E44/F44）"] == BLANK_TIME
                and parts["基準②・休憩（G44）"] == "未入力分", "適用日未入力の基準②の条件が異なる")
        settings.append({"effective_from_day": None, "effective_to_day": None,
                         "start_time": raw_time(parts["基準②・始業（C44/D44）"]),
                         "end_time": None, "break_minutes": None})
    else:
        require(case.spec_id in {"E007", "E008"} and case.operation == "提出(P)" and source_parts(case.inputs),
                "提出の片側時刻条件が異なる")
    return {"mode": "submit" if case.operation == "提出(P)" else "save",
            "year": year, "month": month, "row": row, "settings": settings,
            "actual": actual, "expected": expected}


def frontend_partial(case):
    require(case.procedure == FE_STEP.format(case.operation), "画面操作・検証範囲が異なる")
    year, month, row, normal, actual = matrix_input(case, raw_time)
    targets = expected_matrix(case, row)
    if not targets:
        return None
    require(targets == [["E008", "error", "start_time"]] and row["start_time"] in {"09:", "00:"},
            "始業・時だけ入力のE008と一致しない")
    require("始業の時欄にE008を表示" in case.expected, "E008の表示対象が異なる")
    return {"mode": "partial_e008_submit" if case.operation == "提出(P)" else "partial_e008_save",
            "year": year, "month": month, "rows": [front_row({"row": row, "actual": actual})],
            "settings": [normal], "targets": [["E008", "error", "startTime", 1]]}


def integration_save(case):
    require(case.operation == "保存(S)" and case.inputs ==
            "前提：明記のない項目は正常値を使用\n平日・欠勤\n始業の時=9\nその他時間空欄"
            and "FEで始業欄を指示。FEを迂回してAPIへ送ってもBEで拒否。" in case.expected,
            "画面とAPI直送の再現条件が異なる")
    return {"mode": "partial_e008_save", "seed": "normal", "year": 2026, "month": 10,
            "rows": [form_row(startTime="09:", workTypeCode="欠勤")],
            "targets": [["E008", "error", "startTime", 1]]}


def integration_invalid_type_submit(case):
    require(case.operation == "提出(P)" and "API直送ケースは画面検査を迂回。" in case.procedure
            and case.inputs == "前提：明記のない項目は正常値を使用\nAPIに勤務区分=不明を直接送信\n基準時刻正常"
            and case.expected.startswith("BEでE018拒否\n") and "返却と非更新" in case.expected,
            "API直送を前提とした勤務区分と提出結果が異なる")
    # The submit endpoint reads stored rows. The shared approved seed uses the
    # real save route to set the one changed value in the prescribed month fixture.
    return {"mode": "reject_submit_direct_seed", "seed": "approved", "year": 2026, "month": 10,
            "rows": [normal_form(workTypeCode="不明")], "targets": [["E018", "error", "workTypeCode", 1]]}


def display_case(case):
    require(case.operation == "保存" and case.procedure == "複数日のエラーを途中で打ち切らず表示する",
            "全件一覧の画面操作が異なる")
    wsv_exact(case, ("10月1日：終業時刻未入力", "10月2日：作業内容未入力",
                    "10月3日：休憩時間不足"), "各日付・項目・コードを含む全エラーを一覧表示\nまだ未保存")
    # The FE case specifies the input condition, leaving the shortage amount open.
    return {"mode": "display_codes", "year": 2026, "month": 10,
            "rows": [normal_form(endTime=""), normal_form(day=2, workDescription=""),
                     normal_form(day=3, breakMinutes="30")],
            "targets": [["E007", "error", "endTime", 1], ["E006", "error", "workDescription", 2],
                        ["E015", "error", "breakMinutes", 3]]}


def adapter(case, group):
    if case.layer == "BE" and group in {"A", "E"}:
        return backend_case(case, group)
    if case.layer == "FE" and case.spec_id == "E008" and group == "A":
        return frontend_partial(case)
    if case.test_id == "E008-IT-S-001":
        return integration_save(case)
    if case.test_id == "E018-IT-P-001":
        return integration_invalid_type_submit(case)
    if case.test_id == "WSV-FE-S-006":
        return display_case(case)
    return None


def hold(case, group, reason):
    """Give each remaining row an actionable reason while preserving its original group."""
    if reason == CALENDAR_LIMIT:
        return ("作業範囲外", reason, "対象範囲が変更された後に検討する。", "対象外")
    if case.test_id == "WSV-FE-S-016":
        return ("Webの入力・応答経路", "終業・休憩が空欄の基準を登録できない。設定をテスト用に与える補足確認では空欄行の保存がHTTP 200・判定なし。",
                "基準不足の表現と、空欄行の保存時にもE001を判定する責務を確認する。", "設定取得と空欄時の判定契約の確認が必要")
    if case.spec_id == "E001":
        if case.test_id.endswith("-022"):
            return ("Webの入力・応答経路", "適用日なし・始業10時だけの基準②を画面が取得できない。",
                    "適用日未入力の基準を画面とAPIで表せる契約を確定する。", "入力・応答契約の変更が必要")
        return ("Webの入力・応答経路", reason, "基準時刻の片側を保持し、月次画面への取得まで通せる契約を確定する。",
                "設定画面・設定APIの対応が必要")
    if group == "C":
        return ("Webの入力・応答経路", reason, "無効な日付を日別行へ渡せる画面か取込経路を定義する。",
                "日別入力または取込経路の対応が必要")
    if group == "D":
        return ("Webの入力・応答経路", reason, "指定値を扱う取込・入力経路か、現行の選択制約をExcelで確認する。",
                "同一条件には入力経路の対応が必要")
    if case.spec_id == "E008" and group == "A":
        if case.layer == "IT":
            return ("Webの入力・応答経路", "画面は形式で停止。提出APIには日次行がなく、時だけの行を先行保存できない。",
                    "不完全な日次行を提出操作の対象にできる契約を確認する。", "保存・提出経路の対応が必要")
        return ("対象判定に未到達", "時刻の片側は保持できるが、HH:mm形式で停止。E008不発生を業務判定後に観測できない。",
                "対象判定まで到達できる入力経路を用意し、E008なしを再検証する。", "入力形式と判定経路の対応が必要")
    if case.spec_id == "E018" and group == "B":
        return ("Webの入力・応答経路", "API直送はE018・HTTP 409で未更新。指定値を画面で選べず、直送応答も画面に表示されない。",
                "画面反映の検証範囲と不正値を渡す経路をExcel・API契約で確定する。", "現行範囲を確認後に判断")
    if case.spec_id == "X05":
        return ("対象機能がWebに未移植", reason, "Webの対象にするか確定後、週フラグを観測できるテストを設計する。", "移植範囲の確定が必要")
    return ("Excelの条件・期待結果の確定", reason, "記載の相違・未確定事項をExcelで確定し、同じ層でテストする。", "仕様確定後に判断")


def extend(cases, decisions, write_tests):
    review, be, frontend = {}, {}, {}
    be_metadata, frontend_metadata = [], []
    for case, group, prior_reason in reviewed_population(cases, decisions):
        key = case.test_id
        decision = decisions[key]
        parts = [] if prior_reason == CALENDAR_LIMIT else source_parts(case.inputs)
        if case.spec_id == "E001" and case.layer == "IT":
            # The setup names only the missing cell; the other component is explicit in the normal values.
            cell = case.inputs.split("未入力項目（", 1)[1].split("）", 1)[0]
            time_line = next(line for line in case.inputs.splitlines() if "通常値：" in line)
            start, end = time_line.split("：")[-1].split("-", 1)
            if cell[0] in "CDEF":
                hour, minute = map(int, (start if cell[0] in "CD" else end).split(":"))
                parts = [{"field": cell, "hour": None if cell[0] in "CE" else hour,
                          "minute": None if cell[0] in "DF" else minute,
                          "web_draft": f":{minute:02d}" if cell[0] in "CE" else f"{hour:02d}:"}]
        review[key] = {"group": group, "prior_reason": prior_reason, "time_parts": parts}
        data = None if prior_reason == CALENDAR_LIMIT else adapter(case, group)
        if data is None:
            reason_type, note, action, web = hold(case, group, prior_reason)
            decision["remaining_reason"] = note
            review[key].update(reason_type=reason_type, note=note, action=action, web=web)
            continue
        node = f"{BE_TEST}[{key}]" if case.layer == "BE" else node_for(case)
        scope = {"BE": "Backend検証サービス。Excel指定の基準設定と実働値をfixture化。",
                 "FE": "実勤務実績画面・jsdom。取得とAPI応答はfixture。",
                 "IT": "実勤務実績画面・jsdomとFlask。本番認証とDBをテスト用に代替。"}[case.layer]
        decision.update({"class": "B", "nodeid": node, "scope": scope, "why": "正式Excelの入力と操作を再現"})
        record = {**data, "spec": case.spec_id}
        metadata = metadata_for(case, node)
        metadata.update(excelSheet=case.sheet, excelRow=case.row, precondition=case.precondition,
                        procedure=case.procedure, verificationScope=scope)
        if case.layer == "BE":
            be[key] = record
            be_metadata.append(metadata)
        else:
            frontend[key] = {**record, "layer": case.layer, "title": title_for(case)}
            frontend_metadata.append(metadata)
    for path, value in ((BE_FIXTURE, be), (BE_META, be_metadata), (FE_FIXTURE, frontend), (FE_META, frontend_metadata)):
        if write_tests:
            write_json(path, value)
        elif read_json(path) != value:
            raise ValueError(f"Generated files do not match {path}")
    return {"review": review, "review_generated": dict(Counter(["BE"] * len(be) + [r["layer"] for r in frontend.values()]))}
