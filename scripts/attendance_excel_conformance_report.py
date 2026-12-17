"""Write current conformance and regression evidence beside preserved workbook history."""
import argparse
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill

from attendance_excel_batch import ROOT, SOURCE, digest, read_json, write_json
from attendance_excel_completion_report import collect_runs
from attendance_excel_conformance import PRIOR
from attendance_excel_final_report import item_link
from attendance_excel_report import add_table, execution_index, metadata_index
from attendance_excel_remaining_report import report_existing
from attendance_excel_review_report import LAYERS, STATUSES, review_rows, row_values

IMPROVEMENTS = {
    "E001": "取得した適用対象の基準設定の欠落を、行単位の判定と独立して検出。",
    "E002": "無効な暦日をISO文字列から検出。月次実書込では対象月と日別行を照合。",
    "E007": "片側時刻の形式エラーを保持し、数値変換不要な独立業務判定を実行。",
    "E008": "始業の時だけを判定し、片側時刻の形式エラーと併せて表示。",
    "E018": "全角空白2文字をExcelの通常勤務の空欄表現として扱う。",
}


def current_rows(index, runs, payloads, out):
    backend = payloads.get("backend", {"tests": []})
    frontend = payloads.get("frontend", {"testResults": []})
    integration = payloads.get("integration", {"testResults": []})
    combined = {**frontend, "testResults": [*frontend["testResults"], *integration["testResults"]]}
    metadata, _ = metadata_index(execution_index(backend, combined))
    rows = review_rows(index, metadata, runs, payloads, out)
    for row in rows:
        key = row["test_id"]
        d = index["decisions"][key]
        entry = index["conformance"].get(key)
        prior = row["previous_result"]
        if prior:
            row["previous_note"] = d.get("previous_note")
            if prior == row["result"] == "FAIL":
                row["note"] = d.get("previous_note")
            elif prior != row["result"]:
                row["result_change"] = IMPROVEMENTS.get(row["spec_id"], "個別実行証跡を確認。") if row["result"] == "PASS" else (
                    (row["failure_trace"] or "有効な実行結果を確認できない").splitlines()[0][:350]
                )
        if entry is None:
            continue
        row.update(entry)
        if row["node"] and row["result"] in STATUSES[:3]:
            row.update(reason_type=None, review_status="正式IDで実行", next="回帰テストを継続。")
            if row["result"] == "PASS":
                row["note"] = None
            elif row["result"] == "FAIL":
                row.update(note=(row["failure_trace"] or "個別の実行証跡を確認。").splitlines()[0][:500],
                           next="Excelの元入力と実際のエラー・状態を比較。")
        else:
            row.update(stage="対象内・未統合", state="統合保留",
                       note=entry["hold_detail"] or "正式IDの有効な実行結果が未取得。",
                       next=entry["action"] or "実行環境を確認して再実行。")
            if row["conformance_group"] == "D":
                row["state"] = "統合対象内・保留（祝日マスタ関連）"
    return rows, combined


def totals(index, rows, payloads, infra):
    to_review = [r for r in rows if "conformance_group" in r]
    prior = [r for r in rows if r["previous_result"]]
    added = [r for r in to_review if r["stage"] == "今回追加統合"]
    held = [r for r in rows if r["stage"] == "対象内・未統合"]
    excluded = [r for r in rows if r["stage"] == "対象外"]
    registered = prior + added
    assert len(rows) == len({r["test_id"] for r in rows}) == 1848
    assert len(to_review) == 92 and len(prior) == 1622 and len(excluded) == 123
    assert len(registered) + len(held) == 1725
    assert len(held) - sum("conformance_group" in r for r in held) == 11
    assert all(r["result"] == "未実施" for r in excluded + held)
    results = Counter(r["result"] for r in registered)
    assert sum(results[k] for k in STATUSES[:3]) == sum(r["executed"] is not None and bool(r["evidence"]) for r in registered)
    return {
        "total": 1848, "excluded": 123, "eligible": 1725, "previous": 1622,
        "target": len(to_review), "outside_this_round": 11, "added": len(added), "registered": len(registered),
        "pending": len(held), "target_pending": len(held) - 11, "formal_results": results,
        "added_by_layer": {layer: Counter(r["result"] for r in added if r["layer"] == layer) for layer in LAYERS.values()},
        "added_by_group": Counter(r["conformance_group"] for r in added),
        "pending_by_group": Counter(r["conformance_group"] for r in held if "conformance_group" in r),
        "old_regression": Counter(r["result"] for r in prior),
        "old_changes": {r["test_id"]: [r["previous_result"], r["result"], r.get("result_change")]
                        for r in prior if r["previous_result"] != r["result"]},
        "suites": {LAYERS[name]: (data["summary"] if name == "backend" else
                    {k: data[v] for k, v in zip(("passed", "failed", "skipped"),
                      ("numPassedTests", "numFailedTests", "numPendingTests"), strict=True)})
                   for name, data in payloads.items()},
        "infrastructure": infra,
    }


def output(path, out, rows, t):
    assert not path.exists() and path.resolve() not in {SOURCE, PRIOR}
    prior_hash = digest(PRIOR)
    book = load_workbook(PRIOR)
    summary = add_table(book, "92件準拠・集計", ("項目", "件数"), [
        ("正式Excel総数", 1848), ("従来の対象外", 123), ("統合対象", 1725),
        ("前回統合済み", t["previous"]), ("今回の指示範囲", t["target"]), ("今回対象外の仕様判断待ち", t["outside_this_round"]),
        ("今回の追加統合", t["added"]), ("累計統合済み", t["registered"]), ("対象範囲内の保留", t["target_pending"]),
        ("未統合全体", t["pending"]), ("対象内進捗", f"{t['registered']/1725:.2%}"),
        *[(f"累計 {k}", t["formal_results"][k]) for k in STATUSES],
        *[(f"{group} 追加", t["added_by_group"][group]) for group in "ABCD"],
        *[(f"{group} 保留", t["pending_by_group"][group]) for group in "ABCD"],
        *[(f"{name} 全体 {k}", values.get(k, 0)) for name, values in t["suites"].items()
          for k in ("passed", "failed", "skipped")],
        ("既存FAIL→PASS", sum(b == "FAIL" and a == "PASS" for b, a, _ in t["old_changes"].values())),
        ("既存PASS→FAIL", sum(b == "PASS" and a == "FAIL" for b, a, _ in t["old_changes"].values())),
        *t["infrastructure"].items(),
    ], (56, 30))
    headers = ("正式ID", "元のシート名", "元の行", "層", "仕様ID", "対象／対象外", "統合状況", "今回の実行結果",
               "前回の実行結果", "最終実行日時（JST）", "対応するテストコード", "コードSHA-256", "Excelとの一致",
               "実行状態", "保留区分", "不一致・保留理由", "次の対応", "前回のWeb変更の要否",
               "前回分類", "前回の保留理由", "前提条件", "入力値", "時・分の分離表現", "操作", "実行手順",
               "Excel期待結果", "仕様確認事項", "検証の範囲", "今回の実行証跡", "旧ID",
               "今回分類", "Webアプリ変更内容", "結果が変わった理由", "前回のFAIL理由")
    widths = (23, 20, 10, 8, 13, 15, 22, 15, 15, 27, 68, 42, 28, 25, 26, 65, 70, 43, 12, 54, 42, 70,
              34, 18, 65, 74, 25, 57, 56, 20, 14, 62, 65, 65)
    views = (("92件準拠・全1848件", rows),
             ("対象92件の照合", [r for r in rows if "conformance_group" in r]),
             ("92件準拠・保留ID", [r for r in rows if "conformance_group" in r and r["stage"] == "対象内・未統合"]),
             ("既存1622件の合否比較", [r for r in rows if r["previous_result"]]),
             ("前回FAIL95件の比較", [r for r in rows if r["previous_result"] == "FAIL"]))
    for title, records in views:
        sheet = add_table(book, title, headers, (
            (*row_values(r), r.get("conformance_group"), r.get("app_change"), r.get("result_change"), r.get("previous_note"))
            for r in records
        ), widths)
        sheet.freeze_panes = "D2"
        for i, row in enumerate(records, 2):
            item_link(sheet.cell(i, 1), row)
            sheet.row_dimensions[i].height = 51
            for cell in sheet[i]:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            sheet.cell(i, 8).fill = PatternFill("solid", fgColor={"PASS": "E0F0E3", "FAIL": "FADCDC"}.get(row["result"], "F7EBCD"))
    book.active = summary
    draft = out / path.name
    book.save(draft)
    book.close()
    old, new = load_workbook(PRIOR, read_only=True), load_workbook(draft, read_only=True)
    try:
        for title in old.sheetnames:
            assert all(a == b for a, b in zip_longest(old[title].values, new[title].values)), title
        for title, records in views:
            assert [(r[0], r[6], r[7]) for r in list(new[title].values)[1:]] == [
                (r["test_id"], r["stage"], r["result"]) for r in records
            ], title
    finally:
        old.close()
        new.close()
    assert digest(PRIOR) == prior_hash
    draft.replace(path)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, required=True)
    cli.add_argument("--workbook", type=Path, required=True)
    args = cli.parse_args()
    out, workbook = args.results.resolve(), args.workbook.resolve()
    index = read_json(out / "excel-index.json")
    assert index["workbook_sha256"] == digest(SOURCE)
    runs, payloads, infra = collect_runs(out)
    rows, combined = current_rows(index, runs, payloads, out)
    summary = totals(index, rows, payloads, infra)
    if not infra:
        try:
            report_existing(out, rows, combined)
        except (OSError, AssertionError, KeyError, ValueError) as error:
            infra["spec-report"] = str(error) or "既存集計との照合に失敗"
    output(workbook, out, rows, summary)
    summary.update(workbook=workbook.relative_to(ROOT).as_posix(), workbook_sha256=digest(workbook),
                   source_sha256={k: v["source_sha256"] for k, v in runs.items()})
    write_json(out / "status-by-id.json", {r["test_id"]: r for r in rows})
    write_json(out / "verification.json", summary)
    print({k: summary[k] for k in ("added", "registered", "pending", "formal_results", "suites", "infrastructure")})
    return 2 if infra else 1 if any(b == "PASS" and a == "FAIL" for b, a, _ in summary["old_changes"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
