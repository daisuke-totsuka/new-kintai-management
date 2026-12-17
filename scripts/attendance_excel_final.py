"""Final attendance Excel adapters, preserving the prior 1,473 executions."""
from collections import Counter
from dataclasses import replace
import re

from attendance_excel_batch import (
    BLANK_TIME, ROOT, Unsupported, compile_case, expected_matrix, integer, load_workbook,
    matrix_input, require, time_value, read_json, write_json,
)
from attendance_excel_remaining import (
    CALENDAR_LIMIT, FIELD_NAMES, PARTIAL, WSV_COMP, WSV_HEADER, form_row, front_row,
    frontend_matrix, metadata_for, node_for, normal_form, title_for, wsv_exact,
)

PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID追加統合_20261126.xlsx"
BE_FILE = "backend/tests/test_attendance_excel_final.py"
BE_FIXTURE = ROOT / "backend/tests/fixtures/attendance_excel_final.json"
BE_META = ROOT / "backend/tests/metadata/attendance_excel_final.metadata.json"
FRONT_FIXTURE = ROOT / "frontend/tests/fixtures/attendance_excel_final.json"
FRONT_META = ROOT / "frontend/tests/metadata/AttendanceExcelFinal.metadata.json"
PRIOR_GROUPS = {
    PARTIAL: "A",
    "結合ケースの画面・API操作または正常月の個別アダプタが必要": "B",
    "無効な日付を画面に設定できる試験経路が必要": "C",
    "UIの選択肢に存在しない勤務区分を入力できる契約が必要": "D",
    "基準②の適用日がなく、Webの未適用入力の保存形式が必要": "E",
}
PARTS = re.compile(r"時=(未入力|\d{1,2})、分=(未入力|\d{1,2})（(時|分)だけ入力）")
ROW_FIELDS = {"勤務始業": "start_time", "勤務終業": "end_time"}
NORMAL = {"effective_from_day": 1, "effective_to_day": 31, "start_time": "09:00",
          "end_time": "18:00", "break_minutes": 60}
IT_EXPECTED_DRAFT = "E001で提出拒否"


def prior_records(cases, decisions):
    book = load_workbook(PRIOR, read_only=True, data_only=True)
    rows = list(book["追加統合・全1848件"].values)[1:]
    book.close()
    registry = {r[0]: {"stage": r[5], "result": r[7], "node": r[10], "scope": r[12],
                        "note": r[13], "sheet": r[3]} for r in rows}
    if len(registry) != len(rows) or registry.keys() != cases.keys():
        raise ValueError("The previous workbook and source have different formal IDs")
    counts = Counter()
    for key, prior in registry.items():
        decision = decisions[key]
        if prior["stage"] == "対象外":
            require(decision.get("excluded") and not prior["node"], f"{key}: exclusion discrepancy")
            counts["excluded"] += 1
        elif prior["node"]:
            require(decision["nodeid"] == prior["node"], f"{key}: registered execution unit differs")
            counts[prior["result"]] += 1
        else:
            require(not decision.get("nodeid"), f"{key}: unintended prior registration")
            prior["group"] = PRIOR_GROUPS.get(prior["note"], "F")
            counts[prior["group"]] += 1
    require(counts == {"excluded": 123, "PASS": 1451, "FAIL": 22,
                       "A": 126, "B": 31, "C": 18, "D": 14, "E": 10, "F": 53}, "Prior population differs")
    return registry


def raw_time(value):
    match = PARTS.fullmatch(value)
    if not match:
        return time_value(value)
    hour, minute = [None if x == "未入力" else int(x) for x in match.groups()[:2]]
    require((hour is None) != (minute is None), f"Unsupported partial time {value}")
    require((hour is not None) == (match[3] == "時"), f"Inconsistent partial time {value}")
    require((hour is None or 0 <= hour <= 23) and (minute is None or 0 <= minute <= 59),
            f"Out-of-range partial time {value}")
    return ("" if hour is None else f"{hour:02d}") + ":" + ("" if minute is None else f"{minute:02d}")


def source_parts(inputs):
    detail = []
    for line in inputs.splitlines():
        if short := re.fullmatch(r"(始業|終業)の時=(\d{1,2})", line):
            detail.append({"field": short[1], "hour": int(short[2]), "minute": None,
                           "web_draft": f"{int(short[2]):02d}:"})
            continue
        label, _, raw = line.partition("：")
        if match := PARTS.fullmatch(raw):
            h, m = [None if v == "未入力" else int(v) for v in match.groups()[:2]]
            detail.append({"field": label, "hour": h, "minute": m, "web_draft": raw_time(raw)})
    return detail


def partial_matrix(case):
    # Decode the established matrix with its original scope, then restore the exact
    # two components as text. The temporary HH:mm is used by the parser only.
    parsed = []
    settings_raw = {}
    row_raw = {}
    for line in case.inputs.splitlines():
        title, sep, value = line.partition("：")
        if sep and PARTS.fullmatch(value):
            key = next((v for k, v in ROW_FIELDS.items() if title.startswith(k)), None)
            if key:
                row_raw[key] = raw_time(value)
            else:
                require(title.startswith(("基準①", "基準②")), "Unsupported split field")
                settings_raw[title] = raw_time(value)
            parsed.append(title + sep + "00:00")
        else:
            parsed.append(line)
    if case.spec_id == "E001":
        return setting_matrix(case, parsed, settings_raw)
    # E007 has a narrower procedure label than the existing parser accepts.
    if case.spec_id == "E007" and case.procedure.endswith("対象必須ルール単体"):
        case = replace(case, procedure=case.procedure.removesuffix("必須ルール単体") + "ルール単体")
    if case.spec_id == "E002" and case.expected.startswith("E002の入力違反を保存時に検出する。"):
        case = replace(case, expected="E002の業務ルール違反を保存時に検出する。")
    data = compile_case(replace(case, inputs="\n".join(parsed)))
    require(row_raw, "Partial time is not in the editable work row")
    data["row"].update(row_raw)
    data["partial_fields"] = row_raw
    if case.operation == "提出(P)" and not data["expected"]:
        raise Unsupported("提出形式検査で止まり、対象業務ルールの不発生を検証できない")
    return data


def setting_matrix(case, lines, raw_settings):
    if len(lines) != 19:
        raise Unsupported("基準時刻の元データを再現できない")
    day = lines[6].split("：", 1)[1]
    if day == "未入力" and any(label.startswith("基準②") for label in raw_settings):
        raise Unsupported("適用日が未入力の基準②は設定APIの必須制約で登録できない")
    normal2 = None
    if day != "未入力":
        require(day == "16日（2026-10-16）", "基準②の適用日が確定できない")
        start, end, rest = (line.split("：", 1)[1] for line in lines[7:10])
        normal2 = {"effective_from_day": 16, "effective_to_day": 31,
                   "start_time": raw_settings.get("基準②・始業（C44/D44）", time_value(start)),
                   "end_time": raw_settings.get("基準②・終業（E44/F44）", time_value(end)),
                   "break_minutes": None if rest == "未入力分" else integer(rest, r"(\d+)分")}
        for i, value in zip(range(6, 10), ("未入力", BLANK_TIME, BLANK_TIME, "未入力分"), strict=True):
            lines[i] = lines[i].split("：", 1)[0] + "：" + value
    data = compile_case(replace(case, inputs="\n".join(lines)))
    for label, field in (("基準①・始業（C43/D43）", "start_time"), ("基準①・終業（E43/F43）", "end_time")):
        if label in raw_settings:
            data["normal"][field] = raw_settings[label]
    data["settings"] = [data["normal"]]
    if normal2:
        data["settings"] = [{**data["normal"], "effective_to_day": 15}, normal2]
    return data


def backend_case(case, group):
    code = case.spec_id
    if group in ("A", "E") and code in {"E001", "E002", "E004", "E007", "E008"}:
        return partial_matrix(case)
    if case.test_id == "WSV-BE-S-010":
        require(case.inputs == "前回：E007エラー\n今回：終業18:00"
                and case.expected == "現在値の判定のみを返す\nエラー文自体をDB保存しない", "再判定条件が異なる")
        return {"mode": "recheck"}
    if case.test_id == "WSV-BE-S-004":
        wsv_exact(case, ("10月1日：終業未入力", "10月2日：作業内容未入力", "10月3日：振休7時間30分"),
                  "日付・項目・コード・種別を含む全件を返す\nDBへエラー文は登録しない")
        return {"mode": "collect", "rows": [normal_form(endTime=""), normal_form(day=2, workDescription=""),
                 normal_form(day=3, endTime="17:30", workTypeCode="振休")]}
    if case.test_id == "WSV-BE-S-007":
        require("保存不能なデータ型" in case.inputs and "技術的な入力形式エラー" in case.expected, "不正型条件を確認")
        return {"mode": "bad_type", "rows": [normal_form(startTime={"hour": 9})]}
    if case.test_id == "X02-BE-001" or case.test_id == "X02-BE-002" or case.test_id == "X02-BE-003":
        raise Unsupported("基準①／②の切替後に適用するVBAの比較演算子が未確定")
    if case.test_id == "W01-BE-001":
        raise Unsupported("数値0は確認可能だが、未送信とnullの更新契約がExcelで未確定")
    raise Unsupported("入力・期待値・実行層がそろう共通アダプタを確定できない")


def frontend_case(case, group):
    if group in {"A", "E"} and case.spec_id == "E001":
        # The date/second-setting pair must be saved before this UI can read it.
        # Native time inputs cannot carry either half of an incomplete setting.
        raise Unsupported("通常出勤時間の設定画面はtype=time。片側入力を保存済み基準として取得できない")
    if group == "A":
        raise Unsupported("勤務実績の時刻欄は片側の文字を保持できるがHH:mm検査で止まり、対象業務チェックへ送れない")
    if group == "C":
        raise Unsupported("勤務日は対象年月とAPIの日番号から描画する固定セル。無効な年月日を入力する画面経路がない")
    if group == "D":
        raise Unsupported("勤務区分はマスタ由来のselect。Excel指定の空白表記・定義外値を選択できない")
    if case.spec_id == "E016" and ("Q=0" in case.precondition or "Q=1" in case.precondition):
        require("この入力はE016違反なし" in case.expected and case.operation == "保存(S)", "E016の入力・期待値が異なる")
        data = matrix_input(case)
        year, month, row, normal, actual = data
        return {"mode": "matrix_save", "year": year, "month": month,
                "rows": [front_row({"row": row, "actual": actual})], "settings": [normal], "targets": []}
    if case.spec_id == "E016" and "画面空欄（BEへの値はNone）" in case.inputs:
        require("E016" in case.expected, "Q空欄の期待結果が特定できない")
        be = replace(case, inputs=case.inputs.replace("画面空欄（BEへの値はNone）", "None（null、未入力）"))
        year, month, row, normal, actual = matrix_input(be)
        expected = (["E016", "error", "lateEarlyMinutes", 1] if row["work_type_code"] in {"遅刻", "早退"} else None)
        require(row["late_early_minutes"] is None and ("E016を返さない" in case.expected or bool(expected)
                or "E016違反なし" in case.expected), "Q空欄の条件と期待値が一致しない")
        return {"mode": "empty_q_submit" if case.operation == "提出(P)" else "empty_q_save",
                "year": year, "month": month, "rows": [front_row({"row": row, "actual": actual})],
                "settings": [normal], "targets": [expected] if expected else []}
    if case.spec_id == "E017" and case.expected.startswith("対象のE017違反なし。"):
        adapted = replace(case, expected=case.expected.splitlines()[0])
        return frontend_matrix(adapted)
    if case.test_id == "W02-FE-001":
        require(case.inputs == "現入力は正しい\n読込応答に旧E003エラー文が残っているfixture"
                and "現入力" in case.inputs and "そのまま表示しない" in case.expected, "旧検証結果の条件が異なる")
        return {"mode": "legacy_read", "year": 2026, "month": 10, "rows": [normal_form()], "targets": []}
    return wsv_front(case)


def wsv_front(case):
    cases = {
        "WSV-FE-S-013": (("勤務区分：振休", "勤務始業：09:00", "勤務終業：18:00", "勤務休憩：60分", "実働：8時間"),
                         "E014警告なし\n他のエラーがなければ通常保存",
                         "matrix_save", [form_row(startTime="09:00", endTime="18:00", breakMinutes="60",
                                                  workTypeCode="振休", actualWorkMinutes=480)], []),
        "WSV-FE-S-014": (("10月1日：勤務区分：振休 / 勤務始業：09:00 / 勤務終業：17:30 / 勤務休憩：60分 / 作業内容：開発 / 実働：7時間30分", "10月2日：終業未入力"),
                         "E014・E007を区別して全件表示\n承認後のみ下書き保存", "matrix_save",
                         [normal_form(endTime="17:30", workTypeCode="振休", actualWorkMinutes=450),
                          normal_form(day=2, endTime="")],
                         [["E014", "warning", "actualWorkMinutes", 1], ["E007", "error", "endTime", 2]]),
        "WSV-FE-S-015": (("勤務区分：通常勤務（空欄）", "勤務始業：00:00（0時は数値入力）", "勤務終業：未入力"),
                         "チェック対象に含め、該当未入力エラーを表示\n確認後のみ下書き保存",
                         "matrix_save", [form_row(startTime="00:00")], [["E007", "error", "endTime", 1]]),
        "WSV-FE-S-018": (("前回：終業未入力", "今回：終業18:00"),
                         "修正済みエラーを一覧に残さない\nエラーなしなら通常保存", "recheck_end",
                         [normal_form()], [["E007", "error", "endTime", 1]]),
    }
    if case.test_id in cases:
        lines, wanted, mode, rows, targets = cases[case.test_id]
        wsv_exact(case, lines, wanted)
        return {"mode": mode, "year": 2026, "month": 10, "rows": rows, "targets": targets}
    raise Unsupported("画面の開始状態・判定点・入力値をExcelから一意に再現する追加情報が必要")


def normal_settings_for_it(case):
    text = case.inputs
    if "C43=9,D43=0,E43/F43/G43=空" in text:
        return [{**NORMAL, "end_time": None, "break_minutes": None}], 1, True, None
    parts = re.search(r"未入力項目（([A-Z]\d{2})）：未入力", text)
    require(parts and "他の4項目は入力" in text, "基準設定の未入力項目が特定できない")
    slot = parts[1]
    missing = {
        "C": ("start_time", ":00"), "D": ("start_time", "09:"),
        "E": ("end_time", ":00"), "F": ("end_time", "18:"), "G": ("break_minutes", None),
    }
    field, value = missing[slot[0]]
    # Q07 permits a repository fixture for the normal-work-time precondition.
    # Keep the entered component as text so a blank cannot turn into zero.
    partial_cell = slot if value is not None else None
    if slot.endswith("43"):
        return [{**NORMAL, field: value}], 1, False, partial_cell
    require(slot.endswith("44") and "基準②・設定日（A44）：16日" in text, "基準②の適用日が特定できない")
    return [{**NORMAL, "effective_to_day": 15}, {**NORMAL, "effective_from_day": 16, field: value}], 16, False, partial_cell


def integration_case(case):
    key = case.test_id
    if key.startswith("E001-IT-"):
        settings, day, multi, partial_cell = normal_settings_for_it(case)
        require(case.expected.startswith(("E001の該当する入力エラー", IT_EXPECTED_DRAFT)),
                "基準設定の確認・提出結果を特定できない")
        fixture = {"mode": "normal_config_save" if case.operation == "保存(S)" else "normal_config_submit",
                   "seed": "normal", "year": 2026, "month": 10, "settings": settings, "multi_fields": multi,
                   "rows": [normal_form(day)], "targets": [["E001", "error", "normalWorkTime", day]]}
        if partial_cell:
            fixture["partialSettingCell"] = partial_cell
        return fixture
    if key in {"W01-IT-S-001", "W01-IT-P-001"}:
        require("2日=平日通常すべて空欄" in case.inputs and "1日=通常09:00–18:00/60/開発" in case.inputs
                and "他日は正常" in case.inputs, "月内空行の前提が異なる")
        require(case.expected.startswith(("1行全項目未入力はチェック対象外", "2日の必須検査で拒否")),
                "空行の操作・期待値が異なる")
        return {"mode": "blank_day_save" if case.operation == "保存(S)" else "blank_day_submit",
                "seed": "normal", "year": 2026, "month": 10, "rows": [normal_form(), form_row(day=2)], "targets": []}
    if key in {"W02-IT-S-001", "W02-IT-P-001"}:
        require("DBには旧E003文" in case.inputs and "画面再表示→保存" in case.inputs and "現入力は5分単位で正しい" in case.inputs
                and "現在の勤怠値から判定" in case.expected, "旧警告の再判定条件を特定できない")
        return {"mode": "legacy_save" if case.operation == "保存(S)" else "legacy_submit",
                "seed": "normal", "year": 2026, "month": 10, "rows": [normal_form()], "targets": []}
    if key == "WSV-IT-S-005":
        require(case.inputs == "通常出勤時間①・始業：09:00\n終業：未入力\n休憩：未入力"
                and case.expected == "設定画面の従来必須入力エラー\n保存禁止（確認付き一時保存は出さない）",
                "設定画面の条件が異なる")
        return {"mode": "settings_screen_block", "seed": "normal", "year": 2026, "month": 10,
                "rows": [normal_form()], "targets": []}
    if key.startswith("E018-IT-"):
        raise Unsupported("Excel指定の不正勤務区分のAPI直送は可能。選択不可の値を画面から送信する連携経路はない")
    if key.startswith("E008-IT-"):
        raise Unsupported("不完全な始業時刻は画面の形式検査で止まり、同じ操作でE008のAPI応答まで到達できない")
    if key in {"W01-IT-S-002", "W01-IT-P-002"}:
        raise Unsupported("『始業9』の分値と、月次保存の部分コミット契約がExcelで未確定")
    raise Unsupported("Excelの画面・API経路を同一入力で再現できない")


def pending_reason(case, group, original, error):
    if original == CALENDAR_LIMIT:
        return original
    if "相反" in original or "Q03" in original or "複数段階" in original:
        return original
    if case.spec_id in {"X01", "X12", "X16", "X17"}:
        return "Excelセル固有の表示・保護・解除操作とWebの対応仕様が未確定"
    if case.spec_id == "X05":
        return "VBA内部の週フラグの時系列。現行Webの対象となるフラグ更新処理がない"
    if case.spec_id == "X10":
        return "Excelは候補値。深夜同時刻の正式な期待値とWebの対象関数を確認"
    if case.spec_id == "E017" and "警告" in original:
        return original
    return str(error)


def extend(cases, decisions, write_tests):
    prior = prior_records(cases, decisions)
    be, front, bm, fm = {}, {}, [], []
    for key, reference in prior.items():
        row = decisions[key]
        case = cases[key]
        if reference["node"]:
            row.update(previous_result=reference["result"], scope=reference["scope"])
            continue
        if reference["stage"] == "対象外":
            continue
        group = reference["group"]
        row.update(final_group=group, prior_issue=reference["note"], source_parts=source_parts(case.inputs))
        try:
            if reference["note"] == CALENDAR_LIMIT or "相反" in reference["note"]:
                raise Unsupported(reference["note"])
            if case.layer == "BE":
                data = backend_case(case, group)
            elif case.layer == "FE":
                data = frontend_case(case, group)
            else:
                data = integration_case(case)
        except Unsupported as error:
            row["remaining_reason"] = pending_reason(case, group, reference["note"], error)
        else:
            node = f"{BE_FILE}::test_attendance_excel_final[{key}]" if case.layer == "BE" else node_for(case)
            scope = {"BE": "Backend実装・入力値を保持したテスト用fixture", "FE": "勤務実績画面・応答fixture",
                     "IT": "画面・Flask・偽リポジトリ"}[case.layer]
            row.update({"class": "B", "nodeid": node, "scope": scope, "why": "第3回の入力・操作アダプタで再現"})
            if case.layer == "BE":
                be[key] = {"spec": case.spec_id, **data}
                bm.append(metadata_for(case, node))
            else:
                front[key] = {"layer": case.layer, "title": title_for(case), "spec": case.spec_id, **data}
                fm.append(metadata_for(case, node))
    for path, value in ((BE_FIXTURE, be), (BE_META, bm), (FRONT_FIXTURE, front), (FRONT_META, fm)):
        if write_tests:
            write_json(path, value)
        elif not path.is_file() or read_json(path) != value:
            raise ValueError(f"Generated files do not match {path}")
    return {
        "final_prior": {key: r for key, r in prior.items() if r.get("group")},
        "generated": dict(Counter(["BE"] * len(be) + [r["layer"] for r in front.values()])),
    }
