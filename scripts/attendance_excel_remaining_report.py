"""Verify the three test runs and report all 1,848 Excel cases."""
import argparse
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill
from openpyxl.worksheet.hyperlink import Hyperlink

from attendance_excel_batch import ROOT, SOURCE, digest, read_json, write_json
from attendance_excel_remaining import BULK_PRIOR
from attendance_excel_report import add_table, execution_index, metadata_index, module, verified_run


def verified_front(out, name):
    run, payload = verified_run(out, name)
    for file in payload["testResults"]:
        if file["status"] == "failed" and file.get("message"):
            raise ValueError(f"{name} suite did not run normally: {file['name']} {file['message']}")
        for test in file["assertionResults"]:
            if any("BRIDGE_INFRA" in note for note in test.get("failureMessages", [])):
                raise ValueError(f"Integration transport failure for {test['title']}")
    if not payload["numTotalTests"]:
        raise ValueError(f"Empty {name} result")
    if name == "integration" and not payload["numPassedTests"] + payload["numFailedTests"]:
        raise ValueError("The integration suite did not execute any case; inspect the transport setup")
    return run, payload


def reconcile(index, metadata, runs):
    registered = {key for key, d in index["decisions"].items() if d["class"] in ("A", "B")}
    assert registered == metadata.keys() & index["cases"].keys()
    rows = []
    for key, case in index["cases"].items():
        d = index["decisions"][key]
        category = d["class"]
        run_scope = {"BE": "backend", "FE": "frontend", "IT": "integration"}[case["layer"]]
        result, executed, version, node, related = "未実施", None, None, None, None
        scope = d.get("scope")
        if d.get("excluded"):
            assert category == "E" and key not in registered
            state = "今回統合対象外（仕様未確定）"
            stage, eq, note = "対象外", "未確定", case["questions"] or d["why"]
            action = "Excelで仕様が確定した後の作業で再評価。"
        elif key in registered:
            record = metadata[key]
            node = d["nodeid"]
            assert record["nodeid"] == node and record["exists"]
            if run_scope in runs:
                assert record["status"], key
                result = record["status"]
                executed, version = runs[run_scope]["finished_at"], runs[run_scope]["source_sha256"]
            state = f"実装済み・{result}"
            stage = "前回までに統合" if "previous_result" in d else "今回追加統合"
            eq = {"PASS": "検証範囲で一致", "FAIL": "Excelの期待と異なる", "SKIP": "実行条件未成立",
                  "未実施": "今回の有効な実行証跡なし"}[result]
            note = None
            if result == "FAIL":
                note = {
                    "E001": "基準②に不足があるが、現行BEは10月1日に適用する基準①で日次判定を続行。",
                    "E002": "存在しない日付に対して現行BEがE002を返さない。",
                    "E018": "全角空白2文字をBackendが勤務区分の定義外として扱う。",
                }.get(case["spec_id"], "今回の個別テスト結果を参照。")
            action = "原因を解消して該当層を再実行。" if result == "未実施" else (
                "業務仕様とWebの判定差を確認。" if result == "FAIL" else "現行コードで再実行。"
            )
        else:
            note = d["remaining_reason"]
            if note == "時・分の分離入力に対応するWeb画面／API項目が必要":
                action = "空欄を維持した時・分を渡す正式契約を確認。"
            elif note.startswith("手順・期待欄"):
                action = "手順と期待値のどちらを適用するかExcelで確定。"
            elif "作業対象外" in note:
                action = "対象範囲が変更された場合に確認。"
            else:
                action = "元Excelと同じ入力・操作に対応する専用テストを追加。"
            state = "確認待ち" if (category == "C" or "確定" in note or "相反" in note or "件数・内容" in note) else "未実装"
            stage, eq = "対象内・未統合", "既存と条件不一致" if category == "C" else "一致する実行単位なし"
        if d.get("related_id"):
            related = metadata[d["related_id"]]["nodeid"]
        rows.append({**case, "previous_class": d["previous_class"], "class": category, "group": d.get("group"),
                     "state": state, "stage": stage, "result": result, "executed": executed,
                     "sha256": version, "node": node, "legacy": d.get("legacy"), "match": eq,
                     "note": note, "next": action, "related": related, "scope": scope,
                     "previous_result": d.get("previous_result"), "difference": d.get("related_id")})
    return rows


def summary(rows, index):
    counts = Counter(r["state"] for r in rows)
    layers = {layer: Counter(r["result"] for r in rows if r["stage"] == "今回追加統合" and r["layer"] == layer)
              for layer in ("BE", "FE", "IT")}
    declared = index["generated"]
    assert {layer: sum(values.values()) for layer, values in layers.items()} == declared
    previous = [r for r in rows if r["previous_result"]]
    exclusions = [r for r in rows if r["stage"] == "対象外"]
    remaining = [r for r in rows if r["stage"] == "対象内・未統合"]
    diffs = [r for r in rows if r["previous_class"] == "C"]
    assert len(previous) == 915 and len(exclusions) == 123 and len(diffs) == 9
    register = {r["test_id"]: r["result"] for r in rows if r["node"]}
    group = Counter((r["layer"], r["group"]) for r in rows if r["previous_class"] == "D" and r["layer"] != "BE")
    assert sum(group.values()) == 636
    assert len(register) + len(remaining) == 1725 and sum(counts.values()) == 1848
    assert all(r["result"] == "未実施" and r["executed"] is None for r in remaining + exclusions)
    return {
        "total": 1848, "eligible": 1725, "excluded": len(exclusions), "previous": len(previous),
        "added": sum(declared.values()), "registered": len(register), "remaining": len(remaining),
        "status": counts, "official_results": Counter(register.values()), "new_by_layer": layers,
        "target_636_groups": {" / ".join(k): v for k, v in sorted(group.items())},
        "remaining_reasons": Counter(r["note"] for r in remaining),
        "previous_result_changes": {r["test_id"]: [r["previous_result"], r["result"]] for r in previous
                                    if r["previous_result"] != r["result"]},
        "previous_c_integrated": sum(r["stage"] == "今回追加統合" for r in diffs),
    }


def preserve_book(path, new_path, rows):
    a = load_workbook(path, read_only=True)
    b = load_workbook(new_path, read_only=True)
    for title in a.sheetnames:
        assert all(x == y for x, y in zip_longest(a[title].values, b[title].values)), title
    status = [(r[0], r[1], r[5], r[7]) for r in list(b["追加統合・全1848件"].values)[1:]]
    wanted = [(r["test_id"], r["layer"], r["stage"], r["result"]) for r in rows]
    assert status == wanted and len({r[0] for r in status}) == 1848
    a.close()
    b.close()


def workbook_for(destination, out, rows, totals):
    assert destination not in {SOURCE.resolve(), BULK_PRIOR.resolve()} and not destination.exists()
    before = digest(BULK_PRIOR)
    book = load_workbook(BULK_PRIOR)
    stats = [
        ("Excel全件", totals["total"]), ("今回統合対象外（仕様未確定）", totals["excluded"]), ("今回統合対象", totals["eligible"]),
        ("前回までの統合済み", totals["previous"]), ("今回追加統合", totals["added"]), ("累計統合済み", totals["registered"]),
        ("対象内の未統合", totals["remaining"]),
        ("対象内進捗", f'{totals["registered"]} / 1725 ({totals["registered"]/1725:.2%})'),
        ("全Excel進捗", f'{totals["registered"]} / 1848 ({totals["registered"]/1848:.2%})'),
        *[(s, totals["official_results"][s]) for s in ("PASS", "FAIL", "SKIP", "未実施")],
        ("未実装", totals["status"]["未実装"]), ("確認待ち", totals["status"]["確認待ち"]),
        *[(f"{layer} 今回追加 {s}", vals[s]) for layer, vals in totals["new_by_layer"].items() for s in ("PASS", "FAIL", "SKIP")],
        *[(f"前回Dの636件 {group}", count) for group, count in totals["target_636_groups"].items()],
        *[(why, count) for why, count in totals["remaining_reasons"].most_common()],
    ]
    top = add_table(book, "追加統合・集計", ("項目", "件数・進捗"), stats, (70, 36))
    detail = add_table(book, "追加統合・全1848件",
        ("正式ID", "層", "仕様ID", "出典", "今回の扱い", "統合状況", "状態", "結果", "実行日時（JST）",
         "コードSHA-256", "実行単位", "Excelとの一致", "検証範囲", "未解決事項", "次に必要な対応",
         "旧ID", "関連テスト", "前回分類", "前回結果", "前提", "入力値", "操作", "手順", "期待結果", "確認事項"),
        [(r["test_id"], r["layer"], r["spec_id"], f'{r["sheet"]} {r["row"]}行',
          "対象外" if r["stage"] == "対象外" else "対象", r["stage"], r["state"], r["result"], r["executed"], r["sha256"],
          r["node"], r["match"], r["scope"], r["note"], r["next"], r["legacy"], r["related"], r["previous_class"],
          r["previous_result"], r["precondition"], r["inputs"], r["operation"], r["procedure"], r["expected"], r["questions"])
         for r in rows],
        (23, 8, 19, 26, 13, 21, 25, 12, 28, 36, 70, 24, 31, 58, 62, 15, 60, 13, 13, 40, 63, 21, 58, 68, 39))
    detail.freeze_panes = "D2"
    for i, (row, item) in enumerate(zip(detail.iter_rows(min_row=2), rows, strict=True), 2):
        row[0].hyperlink = Hyperlink(ref=row[0].coordinate, location=f"'{item['sheet']}'!A{item['row']}", display=item["test_id"])
        row[0].style = "Hyperlink"
        row[7].fill = PatternFill("solid", fgColor={"PASS": "E0F0E3", "FAIL": "FADCDC"}.get(item["result"], "F7EBCD"))
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        detail.row_dimensions[i].height = 48
    crows = [r for r in rows if r["previous_class"] == "C"]
    add_table(book, "追加統合・条件差の9件", ("正式ID", "既存の検証処理", "元の差異", "今回の対応", "結果", "未解決"),
              [(r["test_id"], r["related"], r["difference"], r["stage"], r["result"], r["note"]) for r in crows],
              (23, 73, 21, 22, 12, 72))
    book.active = top
    scratch = out / destination.name
    book.save(scratch)
    book.close()
    preserve_book(BULK_PRIOR, scratch, rows)
    assert digest(BULK_PRIOR) == before
    scratch.replace(destination)


def report_existing(out, rows, front):
    registered = {r["test_id"]: r["result"] for r in rows if r["node"]}
    backend = {r["test_id"]: r["result"] for r in rows if r["node"] and r["layer"] == "BE"}
    screen = module("remaining_screen_report", "backend/scripts/export-test-result.py")
    screen.RESULT_PATHS, screen.OUTPUT_DIR = [out / "backend.json"], out / "backend-excel"
    screen.main()
    result = max(screen.OUTPUT_DIR.glob("勤務実績_*.xlsx"), key=lambda p: p.stat().st_mtime_ns)
    w = load_workbook(result, read_only=True)
    pairs = [(r[0], r[7]) for r in list(w.active.values)[1:] if r[0] in backend]
    w.close()
    status = {"PASS": "OK", "FAIL": "NG", "SKIP": "SKIP"}
    assert len(pairs) == len(backend) and dict(pairs) == {key: status[value] for key, value in backend.items()}
    spec = module("remaining_spec_report", "scripts/generate-spec-test-report.py")
    spec.FRONTEND_RESULT_PATH = out / "vitest-combined.json"
    write_json(spec.FRONTEND_RESULT_PATH, front)
    spec.BACKEND_RESULT_PATH, spec.OUTPUT_DIR = out / "backend.json", out / "spec-report"
    spec.main()
    # The existing specification report lists only IDs assigned to its specification master.
    # Verify all official results at its input as well, including numbered-external and WSV cases.
    mapped = [(r["test_id"], r["result"]) for r in read_json(spec.OUTPUT_DIR / "spec_test_coverage.json")["test_mapping"]
              if r["test_id"] in registered]
    assert mapped and all(registered[k] == state for k, state in mapped)
    by_runner = [
        *spec.load_backend_test_cases(spec.BACKEND_RESULT_PATH, spec.load_metadata(ROOT / "backend/tests/metadata")),
        *spec.load_frontend_test_cases(spec.FRONTEND_RESULT_PATH, spec.load_metadata(ROOT / "frontend/tests/metadata")),
    ]
    all_cases = [(case.test_id, case.status) for case in by_runner if case.test_id in registered]
    assert len(all_cases) == len(registered) and dict(all_cases) == registered


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, required=True)
    cli.add_argument("--workbook", type=Path, required=True)
    args = cli.parse_args()
    out = args.results.resolve()
    index = read_json(out / "excel-index.json")
    assert index["workbook_sha256"] == digest(SOURCE)
    be, backend = verified_run(out, "backend")
    fe, frontend = verified_front(out, "frontend")
    it, integration = verified_front(out, "integration")
    combined = {**frontend, "testResults": [*frontend["testResults"], *integration["testResults"]]}
    metadata, _ = metadata_index(execution_index(backend, combined))
    rows = reconcile(index, metadata, {"backend": be, "frontend": fe, "integration": it})
    for row in rows:
        if row["previous_class"] == "C":
            row["difference"] = index["decisions"][row["test_id"]].get("original_why", row["note"])
    totals = summary(rows, index)
    report_existing(out, rows, combined)
    workbook_for(args.workbook.resolve(), out, rows, totals)
    totals["workbook_sha256"] = digest(args.workbook)
    totals["source_sha256"] = {"backend": be["source_sha256"], "frontend": fe["source_sha256"],
                               "integration": it["source_sha256"]}
    totals["suites"] = {"backend": backend["summary"],
                        **{k: {name: v[num] for name, num in (("passed", "numPassedTests"), ("failed", "numFailedTests"),
                                                           ("skipped", "numPendingTests"))}
                           for k, v in (("frontend", frontend), ("integration", integration))}}
    write_json(out / "verification.json", totals)
    write_json(out / "status-by-id.json", {row["test_id"]: row for row in rows})
    print(totals)


if __name__ == "__main__":
    main()
