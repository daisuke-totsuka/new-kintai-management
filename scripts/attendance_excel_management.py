"""Register all official attendance IDs and publish inherited execution facts."""
from collections import Counter
from hashlib import sha256
from itertools import zip_longest
import json
import re

from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill
from openpyxl.utils import get_column_letter

from attendance_excel_batch import ROOT, SOURCE, digest, extract, read_json, write_json
from attendance_excel_final_report import item_link
from attendance_excel_report import add_table, execution_index, metadata_index

PRIOR = ROOT / "docs/analysis/勤務実績_テスト仕様実施状況一覧_ExcelID92件準拠_20261128.xlsx"
HISTORY = ROOT / "test-results/attendance-id-conformance92-20261128/confirmed"
OLD_TABLE = "92件準拠・全1848件"
ALL_TABLE = "全1848件・正式ID管理"
FOLLOWUP_TABLE = "FAIL・後続対応一覧"
ADDED_TABLE = "今回登録155件"
EXECUTION_STATES = ("PASS", "FAIL", "SKIP", "未実行", "実行不可", "未実装", "仕様確認待ち")
SCOPES = {"BE": "backend", "FE": "frontend", "IT": "integration"}
FE_BE = (4, 5, 6, 7, 8, None)
# Zero-based source columns for operation, precondition, input, procedure, and the two expectation cells.
LAYOUTS = {
    "03": (4, FE_BE), "04": (4, FE_BE),
    "05": (4, (2, 3, 4, 5, 6, 7)),
    "07": (4, (None, 3, 4, None, 5, None)),
    "17": (5, (3, 4, 5, 6, 7, 8)),
}


def source_fields(cases):
    by_sheet = {}
    for case in cases.values():
        by_sheet.setdefault(case.sheet, []).append(case)
    raw, questions = {}, {}
    book = load_workbook(SOURCE, read_only=True, data_only=False)
    try:
        for name, rows in by_sheet.items():
            header_line, positions = LAYOUTS[name[:2]]
            cells = list(book[name].values)
            headers = cells[header_line - 1]
            for case in rows:
                record = cells[case.row - 1]
                assert record[0] == case.test_id, case.test_id
                location = {}
                for label, pos in zip(("operation", "precondition", "inputs", "procedure", "expected", "expected_state"),
                                      positions, strict=True):
                    location[label] = None if pos is None else {
                        "cell": f"{get_column_letter(pos + 1)}{case.row}", "heading": headers[pos], "text": record[pos],
                    }
                expected = location["expected"]["text"]
                if location["expected_state"] is not None:
                    expected = "\n".join((expected, location["expected_state"]["text"]))
                assert (location["precondition"]["text"], location["inputs"]["text"], expected) == (
                    case.precondition, case.inputs, case.expected), case.test_id
                for key in ("operation", "procedure"):
                    assert location[key] is None or location[key]["text"] == getattr(case, key), case.test_id
                raw[case.test_id] = location
        for id_, title, scope, evidence, required, decision in book["08_確認事項"].values:
            if isinstance(id_, str) and re.fullmatch(r"Q\d{2}", id_):
                questions[id_] = {"id": id_, "title": title, "scope": scope, "evidence": evidence,
                                  "required": required, "decision": decision}
    finally:
        book.close()
    return raw, questions


def archived_runs():
    runs, workers = {}, {}
    for name in SCOPES.values():
        run = read_json(HISTORY / f"{name}-execution.json")
        evidence = HISTORY / f"{name}.json"
        hashes = json.dumps(run["files_sha256"], separators=(",", ":"), ensure_ascii=False).encode()
        assert sha256(hashes).hexdigest() == run["source_sha256"], name
        assert evidence == ROOT / run["result_path"] and digest(evidence) == run["result_sha256"], name
        assert run["files_sha256"][SOURCE.relative_to(ROOT).as_posix()] == digest(SOURCE), name
        runs[name] = run
        workers[name] = read_json(evidence)
    # Execution state comes from the actual worker result for the registered layer.
    indexes = {
        "backend": execution_index(workers["backend"], {"testResults": []}),
        **{name: execution_index({"tests": []}, workers[name]) for name in ("frontend", "integration")},
    }
    return runs, indexes


def prior_population(cases, source_hash, prior_hash):
    verify = read_json(HISTORY / "verification.json")
    index = read_json(HISTORY / "excel-index.json")
    old = read_json(HISTORY / "status-by-id.json")
    assert verify["workbook_sha256"] == prior_hash and index["workbook_sha256"] == source_hash
    assert old.keys() == cases.keys() and len(old) == 1848
    book = load_workbook(PRIOR, read_only=True, data_only=True)
    try:
        rows = list(book[OLD_TABLE].values)[1:]
    finally:
        book.close()
    assert len(rows) == 1848 and {r[0] for r in rows} == cases.keys()
    for row in rows:
        key = row[0]
        c, prev = cases[key], old[key]
        assert row[1:5] == (c.sheet, c.row, c.layer, c.spec_id), key
        assert row[6:8] == (prev["stage"], prev["result"]), key
        assert tuple(row[i] for i in (9, 10, 11, 28)) == tuple(
            prev[k] for k in ("executed", "node", "sha256", "evidence")), key
        assert (c.precondition, c.inputs, c.operation, c.procedure, c.expected) == (
            prev["precondition"], prev["inputs"], prev["operation"], prev["procedure"], prev["expected"]), key
    assert Counter(r["result"] for r in old.values() if r["node"]) == {"PASS": 1677, "FAIL": 16}
    assert Counter(r["stage"] for r in old.values() if not r["node"]) == {"対象外": 123, "対象内・未統合": 32}
    return old


def verified_links(cases, previous, runs, indexes):
    # Metadata outside the historical attendance file prefixes is also checked
    # for explicit use of an official ID.
    links = {}
    for layer in ("backend", "frontend"):
        for p in sorted((ROOT / layer / "tests/metadata").glob("*.metadata.json")):
            items = read_json(p)
            for item in items if isinstance(items, list) else [items]:
                key = item.get("testId")
                if key not in cases:
                    continue
                assert key not in links, key
                links[key] = item.get("nodeid", "").replace("\\", "/")
    known = {k: r["node"] for k, r in previous.items() if r["node"]}
    assert links == known, "Official execution mappings must agree with current metadata"
    metadata_by_scope = {scope: metadata_index(indexes[scope])[0] for scope in indexes}
    history = {}
    for key, node in links.items():
        case, old = cases[key], previous[key]
        scope = SCOPES[case.layer]
        actual = metadata_by_scope[scope][key]
        run = runs[scope]
        assert actual["nodeid"] == node and actual["exists"] and actual["status"] == old["result"], key
        assert (old["sha256"], old["executed"], old["evidence"]) == (
            run["source_sha256"], run["finished_at"], run["result_path"]), key
        history[key] = {
            "status": old["result"], "test_code": node, "executed_at": old["executed"],
            "source_sha256": old["sha256"], "result_sha256": run["result_sha256"],
            "evidence": old["evidence"], "head": run["git_head"], "origin": "前回実行から引継ぎ",
        }
    return links, history


def followup_for(case, previous, last_run):
    if last_run:
        if last_run["status"] == "FAIL":
            return ("実行結果の不一致", previous["note"], previous["next"],
                    "既存の不一致を先行確認", "修正後に再テスト")
        # The earlier integration explicitly left the Web presentation and
        # state transition open for these on-screen warning tests.
        if case.layer == "FE" and "Webでの保存/提出状態・確認操作はQ03の確定待ち" in case.expected:
            return ("警告後の仕様確認", "警告種別と項目表示はPASS。Q03の提出後の状態と確認操作は未確定。",
                    "Q03を確定し、画面の状態遷移・確認操作を検証する。", "提出状態の仕様を先行確認", "仕様確定後に追加検証")
        return None
    if previous["stage"] == "対象外":
        return ("復帰・仕様確認待ち", "従来の仕様未確定の保留理由 " + previous["note"],
                previous["next"].replace("後の作業で再評価", "後に対応する自動テストと実行方法を確定"),
                "仕様を先行確認", "仕様確定・実装後に初回実行")
    group = previous.get("conformance_group")
    if group == "A":
        return ("基準時刻を保存できない", previous["note"], previous["next"],
                "設定の保存と適用の前提を先行確認", "入力経路の整備後に初回実行")
    if group == "C":
        return ("週状態の用途未確定", previous["note"], previous["next"],
                "Webでの適用範囲を先行確認", "仕様確定・実装後に初回実行")
    if group == "D":
        return ("祝日マスタ関連の未実装", previous["note"], "従来の保留を維持し、別途対応範囲の判断を待つ。",
                "対象範囲の判断後", "対象範囲の判断後に初回実行を検討")
    return ("Excelの仕様判断待ち", previous["note"], previous["next"],
            "Excelの条件・期待値を先行確認", "仕様確定・実装後に初回実行")


def build_registry(output):
    if not output.is_relative_to(ROOT) or output.exists():
        raise ValueError("Use a new output directory in the workspace")
    source_hash, prior_hash = digest(SOURCE), digest(PRIOR)
    cases = extract()
    raw, questions = source_fields(cases)
    previous = prior_population(cases, source_hash, prior_hash)
    runs, indexes = archived_runs()
    links, history = verified_links(cases, previous, runs, indexes)
    registry = {}
    for key, case in cases.items():
        old, run = previous[key], history.get(key)
        added = "既存統合" if run else ("従来対象外から復帰" if old["stage"] == "対象外" else "従来未統合から登録")
        state = run["status"] if run else {
            "A": "実行不可", "D": "未実装",
        }.get(old.get("conformance_group"), "仕様確認待ち")
        followup = followup_for(case, old, run)
        if followup:
            issue, detail, next_step, priority, retest = followup
            assert detail and next_step, key
        else:
            issue, detail, next_step, priority, retest = (None, None, None, None, "不要")
        registry[key] = {
            "test_id": key, "spec_id": case.spec_id, "layer": case.layer, "sheet": case.sheet, "row": case.row,
            "source": raw[key], "certainty": case.certainty, "questions": case.questions, "source_notes": case.notes,
            "question_details": [questions[q] for q in dict.fromkeys(re.findall(r"Q\d{2}", case.questions or ""))
                                 if q in questions],
            "managed": "完了", "registered_from": added, "test_code": links.get(key),
            "implementation": "実装済み" if key in links else "未対応",
            "execution_status": state, "execution_history": run, "verification_scope": old.get("scope"),
            "followup_status": "FAIL" if followup else "PASS",
            "issue": issue, "issue_detail": detail, "next_action": next_step, "priority_hint": priority, "retest": retest,
        }
    assert registry.keys() == cases.keys() and len(registry) == 1848
    executions = Counter(r["execution_status"] for r in registry.values())
    registration = Counter(r["registered_from"] for r in registry.values())
    assert registration == {"既存統合": 1693, "従来対象外から復帰": 123, "従来未統合から登録": 32}
    assert sum(executions[state] for state in EXECUTION_STATES[:3]) == len(history)
    assert all(r["managed"] == "完了" and r["sheet"] and r["row"] for r in registry.values())
    assert all(bool(r["issue"]) == (r["followup_status"] == "FAIL") for r in registry.values())
    assert all(r["execution_history"] or (r["test_code"] is None and r["followup_status"] == "FAIL")
               for r in registry.values())
    counts = {
        "total": len(registry), "managed": len(registry), "managed_fraction": 1.0,
        "implemented": len(links), "without_confirmed_implementation": len(registry) - len(links),
        "registration": dict(registration), "execution": {s: executions[s] for s in EXECUTION_STATES},
        "followup": dict(Counter(r["followup_status"] for r in registry.values())),
        "followup_reasons": dict(Counter(r["issue"] for r in registry.values() if r["issue"])),
        "new_execution_count": 0, "inherited_execution_count": len(history),
        "source": SOURCE.relative_to(ROOT).as_posix(), "source_sha256": source_hash,
        "previous_workbook": PRIOR.relative_to(ROOT).as_posix(), "previous_workbook_sha256": prior_hash,
    }
    assert digest(SOURCE) == source_hash and digest(PRIOR) == prior_hash
    output.mkdir(parents=True)
    write_json(output / "id-management.json", registry)
    write_json(output / "management-summary.json", counts)
    print(counts)
    return registry, counts


def raw_text(row, key):
    cell = row["source"][key]
    return cell["text"] if cell else None


def row_values(r):
    history = r["execution_history"] or {}
    location = "／".join(f"{c['heading']} {c['cell']}" for c in r["source"].values() if c is not None)
    if r["source"]["operation"] is None:
        location += "／操作・手順は「具体的な入力値」欄に記載"
    return (r["test_id"], r["spec_id"], r["layer"], r["sheet"], r["row"], r["managed"], r["registered_from"],
            r["implementation"], r["test_code"], r["execution_status"], r["followup_status"], r["issue"],
            raw_text(r, "precondition"), raw_text(r, "inputs"), raw_text(r, "operation"), raw_text(r, "procedure"),
            raw_text(r, "expected"), raw_text(r, "expected_state"), r["issue_detail"], r["next_action"],
            r["priority_hint"], r["retest"], history.get("executed_at"), history.get("origin"), history.get("evidence"),
            history.get("source_sha256"), history.get("result_sha256"), r["verification_scope"], r["certainty"],
            r["questions"], r["source_notes"], location,
            "\n".join(f"{q['id']} {q['title']}" for q in r["question_details"]) or None)


HEADERS = ("正式テストID", "仕様ID", "テスト区分", "元Excelシート", "行番号", "ID管理状況", "登録元", "実装状況",
           "対応テストコード", "実行状況", "対応管理状態", "問題の種類", "前提条件・確認する動作（原文）",
           "入力値（原文）", "操作（原文）", "実行手順・検証範囲（原文）", "期待結果（原文）",
           "別欄の期待結果・確認する状態（原文）", "問題の具体的な内容", "必要な対応", "対応優先度の参考情報",
           "再テスト要否・必要な実行", "実際の実行日時（JST）", "実行結果の出典種別", "実行証跡",
           "コードSHA-256", "証跡SHA-256", "実行時の検証範囲", "元Excelの確度（原文）", "確認事項（原文）",
           "補足（原文）", "原文の列見出し・位置", "関連する確認事項の見出し")
WIDTHS = (25, 20, 14, 27, 9, 14, 25, 15, 72, 18, 17, 26, 41, 68, 19, 66, 72, 70, 65, 68,
          33, 35, 29, 23, 57, 38, 38, 52, 29, 25, 55, 65, 57)


def output_workbook(target, output, registry, summary):
    assert target.is_relative_to(ROOT) and not target.exists()
    assert digest(SOURCE) == summary["source_sha256"] and digest(PRIOR) == summary["previous_workbook_sha256"]
    book = load_workbook(PRIOR)
    rows = list(registry.values())
    tabs = {
        ALL_TABLE: rows,
        FOLLOWUP_TABLE: [r for r in rows if r["followup_status"] == "FAIL"],
        ADDED_TABLE: [r for r in rows if r["registered_from"] != "既存統合"],
    }
    assert not (set(book.sheetnames) & {"ID管理完了・集計", *tabs}), "Worksheet names must be unique"
    home = add_table(book, "ID管理完了・集計", ("管理項目", "件数・率"), [
        ("Excel正式ID総数", summary["total"]), ("ID管理完了", summary["managed"]),
        ("ID管理未完了", summary["total"] - summary["managed"]), ("ID管理進捗率", "100.00%"),
        ("自動テスト実装済み", summary["implemented"]),
        ("自動テスト未実装・対応コードなし", summary["without_confirmed_implementation"]),
        ("自動テスト実装進捗率", f'{summary["implemented"]/summary["total"]:.2%}'),
        ("引継ぎの実行結果", summary["inherited_execution_count"]), ("今回の新規実行", summary["new_execution_count"]),
        *[(f"実行状況 {k}", v) for k, v in summary["execution"].items()],
        *summary["registration"].items(),
        *[(f"対応管理 {k}", v) for k, v in summary["followup"].items()],
        *summary["followup_reasons"].items(),
    ], (61, 33))
    for title, subset in tabs.items():
        table = add_table(book, title, HEADERS, map(row_values, subset), WIDTHS)
        table.freeze_panes = "D2"
        for i, r in enumerate(subset, 2):
            item_link(table.cell(i, 1), r)
            table.row_dimensions[i].height = 49
            for cell in table[i]:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if cell.data_type == "f":
                    cell.data_type = "s"
            for col in (10, 11):
                cell = table.cell(i, col)
                cell.fill = PatternFill("solid", fgColor={"PASS": "E0F0E3", "FAIL": "FADCDC"}.get(cell.value, "F7EBCD"))
    book.active = home
    draft = output / target.name
    book.save(draft)
    book.close()
    older, latest = load_workbook(PRIOR, read_only=True), load_workbook(draft, read_only=True)
    try:
        for title in older.sheetnames:
            assert all(a == b for a, b in zip_longest(older[title].values, latest[title].values)), title
        for title, subset in tabs.items():
            values = iter(latest[title].values)
            assert next(values) == HEADERS
            assert all(actual == tuple(None if v == "" else v for v in expected) for actual, expected in
                       zip(values, map(row_values, subset), strict=True)), title
    finally:
        older.close()
        latest.close()
    assert digest(SOURCE) == summary["source_sha256"] and digest(PRIOR) == summary["previous_workbook_sha256"]
    draft.replace(target)
    summary["workbook"] = target.relative_to(ROOT).as_posix()
    summary["workbook_sha256"] = digest(target)
    write_json(output / "management-summary.json", summary)
