"""Publish the latest verified runs and retain all previous workbook sheets."""
import argparse
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill

from attendance_excel_batch import ROOT, SOURCE, digest, read_json, write_json
from attendance_excel_review import PRIOR
from attendance_excel_final_report import GROUP, item_link
from attendance_excel_report import add_table, execution_index, metadata_index, verified_run
from attendance_excel_remaining_report import reconcile, report_existing, verified_front

LAYERS = {"backend": "BE", "frontend": "FE", "integration": "IT"}
STATUSES = ("PASS", "FAIL", "SKIP", "未実施")


def tests_at(out, name, data):
    if not data:
        return {}
    evidence = (out / f"{name}.json").relative_to(ROOT).as_posix()
    if name == "backend":
        return {t["nodeid"].replace("\\", "/"): (
                    evidence, t.get("call", {}).get("longrepr") or t.get("longrepr"),
                    next((p["attendance_excel_observed"] for p in t.get("user_properties", [])
                          if "attendance_excel_observed" in p), None))
                for t in data["tests"]}
    return {f"{Path(s['name']).resolve().relative_to(ROOT).as_posix()}::{t['fullName']}":
            (evidence, "\n".join(t["failureMessages"]), None)
            for s in data["testResults"] for t in s["assertionResults"]}


def failure(row, trace):
    observed = row["observed"]
    if observed and not observed["reached_business"]:
        format_fields = [r["field"] for r in observed["all_results"] if r["code"] == "FORMAT_TIME"]
        if format_fields:
            return f"提出検証がFORMAT_TIME（{', '.join(format_fields)}）で行を除外。対象の{row['spec_id']}の判定まで実行されなかった。"
    if row["layer"] == "IT" and "FORMAT_TIME" in trace and "HH:mm" in trace:
        return "画面は始業欄のHH:mm形式エラー。API直送もHTTP 400・FORMAT_TIMEを返し、E008を返さない。保存状態は不変。"
    if row["layer"] == "FE" and "HH:mm" in trace:
        return "指定の片側時刻は保持されたが、E008の代わりに始業欄のHH:mm形式エラーが表示された。"
    if row["test_id"] == "WSV-FE-S-006" and "ArrayContaining" in trace:
        return "API応答のcodeにE007・E006・E015があっても、画面の確認一覧は日付・項目・文言のみ表示し、コードを表示しない。"
    return trace.splitlines()[0][:500] if trace else "個別の実行証跡を確認する。"


def review_rows(index, metadata, runs, payloads, out):
    evidence = {node: record for name in LAYERS for node, record in tests_at(out, name, payloads.get(name)).items()}
    rows = reconcile(index, metadata, runs)
    for r in rows:
        key, node = r["test_id"], r["node"]
        d, review = index["decisions"][key], index["review"].get(key)
        r["evidence"], r["failure_trace"], r["observed"] = evidence.get(node, (None, None, None))
        if r["result"] == "未実施":
            r["evidence"] = r["failure_trace"] = r["observed"] = None
        if review is not None:
            r.update(review)
            if node is None:
                r.update(state="統合保留", match="今回の条件では合否未判定",
                         review_status="再現不可" if review["reason_type"] in {
                             "Webの入力・応答経路", "対象判定に未到達", "対象機能がWebに未移植"
                         } else "保留",
                         next=review["action"])
            elif r["result"] == "FAIL":
                r.update(note=failure(r, r["failure_trace"] or ""), review_status="実装差異",
                         next="Excel指定の対象業務チェックと項目表示まで到達する条件を確認する。",
                         web="差異の解消には判定順序・入力契約の見直しが必要")
                if key == "WSV-FE-S-006":
                    r.update(next="確認一覧にコードを表示する契約と、休憩不足が返される条件を確認する。",
                             web="確認一覧のコード表示の対応が必要")
            elif r["result"] == "PASS":
                r.update(review_status="再現可能・一致", web="この検証範囲の変更は不要")
            else:
                r.update(review_status="入力・操作を実装済み／有効な実行待ち", web="実行結果の取得後に判断")
        elif r["result"] == "FAIL" and d.get("previous_result") == "FAIL":
            r["note"] = d["previous_note"]
    return rows


def counts(rows, index, payloads, infra):
    previous = [r for r in rows if r["previous_result"]]
    added = [r for r in rows if r["stage"] == "今回追加統合"]
    held = [r for r in rows if r["stage"] == "対象内・未統合"]
    excluded = [r for r in rows if r["stage"] == "対象外"]
    assert len(rows) == len({r["test_id"] for r in rows}) == 1848
    assert len(previous) == 1576 and len(excluded) == 123 and len(added) + len(held) == 149
    assert len(previous) + len(added) + len(held) == 1725
    assert set(index["review"]) == {r["test_id"] for r in added + held}
    assert Counter(r["layer"] for r in added) == index["review_generated"]
    assert all(r["node"] is None and r["result"] == "未実施" for r in held + excluded)
    executed = [r for r in previous + added if r["result"] != "未実施"]
    assert all(r["evidence"] and r["sha256"] and r["executed"] for r in executed)
    return {
        "total": len(rows), "eligible": 1725, "excluded": len(excluded), "previous": len(previous),
        "added": len(added), "registered": len(previous) + len(added), "pending": len(held),
        "formal_results": dict(Counter(r["result"] for r in previous + added)),
        "old_regression": dict(Counter(r["result"] for r in previous)),
        "previous_differences": {r["test_id"]: [r["previous_result"], r["result"]] for r in previous
                                 if r["previous_result"] != r["result"]},
        "added_by_layer": {layer: Counter(r["result"] for r in added if r["layer"] == layer) for layer in LAYERS.values()},
        "added_by_group": Counter(r["group"] for r in added), "pending_by_group": Counter(r["group"] for r in held),
        "pending_reasons": Counter(r["reason_type"] for r in held),
        "pending_details": Counter(r["note"] for r in held),
        "suites": {LAYERS[name]: (data["summary"] if name == "backend" else
                     {k: data[v] for k, v in zip(("passed", "failed", "skipped"),
                       ("numPassedTests", "numFailedTests", "numPendingTests"), strict=True)})
                   for name, data in payloads.items()},
        "infrastructure": infra,
    }


def row_values(r):
    parts = "\n".join(f"{p['field']} 時={p['hour'] if p['hour'] is not None else '空欄'}／"
                      f"分={p['minute'] if p['minute'] is not None else '空欄'} → {p['web_draft']}"
                      for p in r.get("time_parts", []))
    return (r["test_id"], r["sheet"], r["row"], r["layer"], r["spec_id"],
            "対象外" if r["stage"] == "対象外" else "対象", r["stage"], r["result"], r["previous_result"], r["executed"],
            r["node"], r["sha256"], r["match"], r.get("review_status"), r.get("reason_type"), r["note"], r["next"],
            r.get("web"), r.get("group") if "prior_reason" in r else None, r.get("prior_reason"), r["precondition"],
            r["inputs"], parts, r["operation"], r["procedure"], r["expected"], r["questions"], r["scope"],
            r["evidence"], r["legacy"])


def output_book(path, out, rows, t):
    assert not path.exists() and path.resolve() not in {SOURCE.resolve(), PRIOR.resolve()}
    keep = digest(PRIOR)
    book = load_workbook(PRIOR)
    summary = add_table(book, "149件追加対応・集計", ("項目", "件数・結果"), [
        ("正式Excel総数", t["total"]), ("仕様未確定・対象外", t["excluded"]), ("統合対象", t["eligible"]),
        ("前回統合済み", t["previous"]), ("今回追加統合", t["added"]), ("累計統合済み", t["registered"]),
        ("対象内の統合保留", t["pending"]), ("対象内進捗", f'{t["registered"]/t["eligible"]:.2%}'),
        ("前回までの結果変化", len(t["previous_differences"])),
        *[(f"累計 {name}", t["formal_results"].get(name, 0)) for name in STATUSES],
        *[(f"前回までの1,576件 {name}", t["old_regression"].get(name, 0)) for name in STATUSES],
        *[(f"{layer} 今回の追加 {result}", values[result]) for layer, values in t["added_by_layer"].items() for result in STATUSES],
        *[(f"{layer} 全体 {result}", values.get(result, 0)) for layer, values in t["suites"].items()
          for result in ("passed", "failed", "skipped")],
        *[(f"{g} {label} 追加", t["added_by_group"][g]) for g, label in GROUP.items()],
        *[(f"{g} {label} 保留", t["pending_by_group"][g]) for g, label in GROUP.items()],
        *t["pending_reasons"].most_common(), *t["pending_details"].most_common(), *t["infrastructure"].items(),
    ], (79, 49))
    headers = ("正式ID", "元のシート名", "元の行", "層", "仕様ID", "対象／対象外", "統合状況", "今回の実行結果",
               "前回の実行結果", "最終実行日時（JST）", "自動テストコード", "コードSHA-256", "Excel期待との一致",
               "今回の再現状況", "保留の原因分類", "不一致・未統合の理由", "必要な次の対応", "Web変更の要否",
               "前回分類", "前回の保留理由", "前提", "入力値", "時・分の分離とWeb入力表現", "操作", "手順",
               "Excel期待結果", "仕様上の確認事項", "検証・代替範囲", "今回の実行証跡", "旧ID")
    widths = (23, 20, 10, 8, 13, 15, 22, 15, 15, 27, 70, 42, 27, 26, 29, 64, 62, 48, 12, 59, 42, 67,
              44, 18, 65, 72, 25, 46, 62, 20)
    views = (("149件追加対応・全1848件", rows),
             ("対象149件・照合結果", [r for r in rows if "prior_reason" in r]),
             ("今回の未統合・正式ID", [r for r in rows if r["stage"] == "対象内・未統合"]),
             ("前回までのFAIL61件", [r for r in rows if r["previous_result"] == "FAIL"]),
             ("今回追加のFAIL", [r for r in rows if r["stage"] == "今回追加統合" and r["result"] == "FAIL"]))
    for title, records in views:
        sheet = add_table(book, title, headers, map(row_values, records), widths)
        sheet.freeze_panes = "D2"
        for i, r in enumerate(records, 2):
            item_link(sheet.cell(i, 1), r)
            sheet.row_dimensions[i].height = 51
            for cell in sheet[i]:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            sheet.cell(i, 8).fill = PatternFill("solid", fgColor={"PASS": "E0F0E3", "FAIL": "FADCDC"}.get(r["result"], "F7EBCD"))
    book.active = summary
    interim = out / path.name
    book.save(interim)
    book.close()
    previous, current = load_workbook(PRIOR, read_only=True), load_workbook(interim, read_only=True)
    try:
        for title in previous.sheetnames:
            assert all(a == b for a, b in zip_longest(previous[title].values, current[title].values)), title
        for title, records in views:
            assert [(r[0], r[6], r[7]) for r in list(current[title].values)[1:]] == [
                (r["test_id"], r["stage"], r["result"]) for r in records
            ], title
    finally:
        previous.close()
        current.close()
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
    runs, payloads, infra = {}, {}, {}
    for name in LAYERS:
        try:
            run, data = (verified_run if name == "backend" else verified_front)(out, name)
            if name == "backend" and (data.get("collectors") and any(c["outcome"] == "failed" for c in data["collectors"])):
                raise ValueError("pytest collection failure")
        except (OSError, ValueError, AssertionError, KeyError) as error:
            marker = out / f"{name}-infra.json"
            infra[name] = read_json(marker)["error"] if marker.exists() else str(error) or "実行証跡の検証に失敗"
        else:
            runs[name], payloads[name] = run, data
    backend = payloads.get("backend", {"tests": []})
    frontend = payloads.get("frontend", {"testResults": []})
    integration = payloads.get("integration", {"testResults": []})
    combined = {**frontend, "testResults": [*frontend["testResults"], *integration["testResults"]]}
    metadata, _ = metadata_index(execution_index(backend, combined))
    rows = review_rows(index, metadata, runs, payloads, out)
    total = counts(rows, index, payloads, infra)
    if not infra:
        try:
            report_existing(out, rows, combined)
        except (OSError, ValueError, AssertionError, KeyError) as error:
            infra["spec-report"] = str(error) or "既存集計との照合に失敗"
    target = args.workbook.resolve()
    output_book(target, out, rows, total)
    total.update(source_sha256={k: v["source_sha256"] for k, v in runs.items()},
                 workbook=target.relative_to(ROOT).as_posix(), workbook_sha256=digest(target))
    write_json(out / "status-by-id.json", {r["test_id"]: r for r in rows})
    write_json(out / "verification.json", total)
    print(total)
    return 2 if infra else 1 if total["previous_differences"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
