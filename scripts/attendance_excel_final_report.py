"""Publish the final-scope result with prior stages kept as workbook history."""
import argparse
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill
from openpyxl.worksheet.hyperlink import Hyperlink

from attendance_excel_batch import SOURCE, ROOT, digest, read_json, write_json
from attendance_excel_final import PRIOR
from attendance_excel_report import add_table, execution_index, metadata_index, verified_run
from attendance_excel_remaining_report import reconcile, report_existing, verified_front

GROUP = {"A": "時・分の分離入力", "B": "結合の専用処理", "C": "無効日付の画面入力",
         "D": "勤務区分", "E": "基準②", "F": "その他"}
SUMMARY_FIELDS = ("PASS", "FAIL", "SKIP")


def changes_needed(note):
    if note is None:
        return ("不要", "不要")
    if any(t in note for t in ("未確定", "相反", "一意に再現", "期待件数", "正式な期待値", "契約がExcel")):
        return ("仕様確認後に判断", "必要")
    if "作業対象外" in note:
        return ("対象外", "対象外")
    return ("入力・検証経路の拡張を判断", "現行形式での適用範囲を確認")


def final_rows(index, metadata, runs):
    rows = reconcile(index, metadata, runs)
    tracked = index["final_prior"]
    reasons = {
        "E001": "基準②に不足があるが、対象日の基準①で判定を続行。",
        "E002": "指定された無効日付に対してE002が返らない。",
        "E004": "始業の時だけが異なるが、E004が返らない。",
        "E008": "片側時刻を使用すると、Excel指定のE008の判定と一致しない。",
    }
    for row in rows:
        key = row["test_id"]
        if key not in tracked:
            continue
        decision = index["decisions"][key]
        row["final_group"] = tracked[key]["group"]
        row["prior_issue"] = tracked[key]["note"]
        row["time_parts"] = decision["source_parts"]
        if row["stage"] == "対象内・未統合":
            row["state"] = "統合保留"
            row["next"] = "業務上の前提または入力契約を確認し、Excelに沿うアダプタで再検証。"
            if "HH:mm" in row["note"] or "type=time" in row["note"]:
                row["next"] = "時・分の片方を空欄のまま保持して対象業務チェックへ渡せる契約を確認。"
        elif row["result"] == "FAIL":
            row["note"] = reasons.get(row["spec_id"], "個別実行結果を参照。")
            if key in {"E001-IT-S-011", "E001-IT-P-011"}:
                row["note"] = "E001は返るが、終業と休憩の2項目ではなく通常勤務時間の共通項目を返す。"
    return rows


def totals_for(rows, index):
    previous = {r["test_id"]: r for r in rows if r["previous_result"]}
    exclusion = {r["test_id"]: r for r in rows if r["stage"] == "対象外"}
    new = [r for r in rows if r["stage"] == "今回追加統合"]
    pending = [r for r in rows if r["stage"] == "対象内・未統合"]
    assert len(previous) == 1473 and len(exclusion) == 123
    assert len(new) + len(pending) == 252
    assert len(previous) + len(exclusion) + len(new) + len(pending) == 1848
    assert set(index["final_prior"]) == {r["test_id"] for r in new + pending}
    assert all(r["result"] == "未実施" and r["node"] is None for r in [*exclusion.values(), *pending])
    prior_differences = {key: [r["previous_result"], r["result"]] for key, r in previous.items()
                         if r["previous_result"] != r["result"]}
    assert not prior_differences, prior_differences
    added_by_layer = {layer: Counter(r["result"] for r in new if r["layer"] == layer) for layer in ("BE", "FE", "IT")}
    assert {k: sum(v.values()) for k, v in added_by_layer.items()} == index["generated"]
    return {
        "total": 1848, "eligible": 1725, "excluded": 123, "previous": 1473, "added": len(new),
        "registered": 1473 + len(new), "pending": len(pending), "old_regression": Counter(r["result"] for r in previous.values()),
        "formal_results": Counter(r["result"] for r in rows if r["node"]),
        "added_by_layer": added_by_layer, "added_by_group": Counter(r["final_group"] for r in new),
        "pending_by_group": Counter(r["final_group"] for r in pending), "pending_reasons": Counter(r["note"] for r in pending),
    }


def item_link(cell, row):
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"'{row['sheet']}'!A{row['row']}", display=row["test_id"])
    cell.style = "Hyperlink"


def output_book(path, out, rows, totals):
    assert not path.exists() and path.resolve() not in {SOURCE.resolve(), PRIOR.resolve()}
    keep = digest(PRIOR)
    book = load_workbook(PRIOR)
    t = totals
    home = add_table(book, "最終整理・集計", ("項目", "件数・進捗"), [
        ("正式Excel総数", t["total"]), ("仕様未確定のため対象外", t["excluded"]), ("統合対象", t["eligible"]),
        ("前回統合済み", t["previous"]), ("今回追加統合", t["added"]), ("累計統合", t["registered"]),
        ("対象内の統合保留", t["pending"]), ("対象内進捗", f'{t["registered"]/1725:.2%}'),
        ("全Excelに対する進捗", f'{t["registered"]/1848:.2%}'),
        *[(name, t["formal_results"][name]) for name in SUMMARY_FIELDS],
        *[(f"{g} {text} 追加", t["added_by_group"][g]) for g, text in GROUP.items()],
        *[(f"{g} {text} 保留", t["pending_by_group"][g]) for g, text in GROUP.items()],
        *[(f"{layer} 追加 {result}", values[result]) for layer, values in t["added_by_layer"].items() for result in SUMMARY_FIELDS],
        *list(t["pending_reasons"].most_common()),
    ], (76, 33))

    sheet = add_table(book, "最終整理・全1848件",
        ("Excel正式ID", "層", "仕様ID", "元Excelの位置", "今回の扱い", "統合状況", "状態", "実行結果",
         "実行日時（JST）", "コードSHA-256", "テストコード", "Excelとの一致", "検証範囲", "不一致・保留理由",
         "次に必要な対応", "252件における分類", "前提", "入力値", "操作", "手順", "期待結果", "確認事項"),
        [(r["test_id"], r["layer"], r["spec_id"], f'{r["sheet"]} {r["row"]}行',
          "対象外" if r["stage"] == "対象外" else "対象", r["stage"], r["state"], r["result"], r["executed"], r["sha256"],
          r["node"], r["match"], r["scope"], r["note"], r["next"], r.get("final_group"), r["precondition"], r["inputs"],
          r["operation"], r["procedure"], r["expected"], r["questions"])
         for r in rows],
        (22, 8, 17, 25, 12, 23, 27, 13, 29, 37, 69, 26, 40, 65, 66, 18, 35, 69, 21, 64, 73, 28))

    ranges = [r for r in rows if "final_group" in r]
    layout = ("正式ID", "層", "仕様", "元Excelの位置", "分類", "操作", "状態", "分離入力と確認した表現",
              "元入力", "正式な期待結果", "保留・不一致理由", "次に必要な対応", "Web変更の要否", "仕様確認の要否")
    per_case = [
        (r["test_id"], r["layer"], r["spec_id"], f'{r["sheet"]} {r["row"]}行', r["final_group"], r["operation"], r["state"],
         "\n".join(f'{p["field"]}: 時={p["hour"] if p["hour"] is not None else "空欄"}、分='
                   f'{p["minute"] if p["minute"] is not None else "空欄"} → {p["web_draft"]}' for p in r["time_parts"]),
         r["inputs"], r["expected"], r["note"], r["next"],
         *(("Excelとの差を解消する場合に必要", "不一致の扱いを確認") if r["result"] == "FAIL"
           else changes_needed(r["note"] if r["state"] == "統合保留" else None)))
        for r in ranges
    ]
    widths = (23, 8, 19, 25, 9, 23, 24, 47, 70, 68, 59, 61, 27, 28)
    review = add_table(book, "対象252件・対応", layout, per_case, widths)
    pending = [record for record, r in zip(per_case, ranges, strict=True) if r["state"] == "統合保留"]
    add_table(book, "未統合・正式ID一覧", layout, pending, widths)
    for table, data in ((sheet, rows), (review, ranges)):
        table.freeze_panes = "D2"
        for cells, item in zip(table.iter_rows(min_row=2), data, strict=True):
            item_link(cells[0], item)
            for cell in cells:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            table.row_dimensions[cells[0].row].height = 49
            result_column = 7 if table is sheet else 6
            cells[result_column].fill = PatternFill("solid", fgColor={"PASS": "E0F0E3", "FAIL": "FADCDC"}.get(item["result"], "F7EBCD"))
    book.active = home
    interim = out / path.name
    book.save(interim)
    book.close()
    old, new = load_workbook(PRIOR, read_only=True), load_workbook(interim, read_only=True)
    for title in old.sheetnames:
        assert all(a == b for a, b in zip_longest(old[title].values, new[title].values)), title
    cells = list(new[sheet.title].values)[1:]
    assert [(r[0], r[6], r[7]) for r in cells] == [(r["test_id"], r["state"], r["result"]) for r in rows]
    assert len({r[0] for r in cells}) == 1848
    assert [r[0] for r in list(new["未統合・正式ID一覧"].values)[1:]] == [r[0] for r in pending]
    old.close()
    new.close()
    assert digest(PRIOR) == keep
    interim.replace(path)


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
    rows = final_rows(index, metadata, {"backend": be, "frontend": fe, "integration": it})
    totals = totals_for(rows, index)
    report_existing(out, rows, combined)
    output_book(args.workbook.resolve(), out, rows, totals)
    totals["suites"] = {"BE": backend["summary"],
                        **{layer: {name: run[s] for name, s in zip(("passed", "failed", "skipped"),
                              ("numPassedTests", "numFailedTests", "numPendingTests"), strict=True)}
                           for layer, run in (("FE", frontend), ("IT", integration))}}
    totals["source_sha256"] = {r["scope"]: r["source_sha256"] for r in (be, fe, it)}
    totals["workbook_sha256"] = digest(args.workbook)
    totals["workbook"] = args.workbook.resolve().relative_to(ROOT).as_posix()
    write_json(out / "verification.json", totals)
    write_json(out / "status-by-id.json", {r["test_id"]: r for r in rows})
    print(totals)


if __name__ == "__main__":
    main()
