"""Publish new execution evidence and the complete disposition of the 113 prior holds."""
import argparse
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill

from attendance_excel_batch import ROOT, SOURCE, digest, read_json, write_json
from attendance_excel_completion import PRIOR
from attendance_excel_final_report import item_link
from attendance_excel_report import add_table, execution_index, metadata_index, verified_run
from attendance_excel_remaining_report import report_existing, verified_front
from attendance_excel_review_report import LAYERS, STATUSES, review_rows, row_values

GROUPS = {"A": "Webの入力・API経路", "B": "先行する時刻形式検査", "C": "Excel条件・期待結果の確定",
          "D": "Webに対象機能なし", "E": "祝日マスタ関連の対象内保留"}


def collect_runs(out):
    runs, payloads, infra = {}, {}, {}
    for name in LAYERS:
        try:
            run, data = (verified_run if name == "backend" else verified_front)(out, name)
            if name == "backend" and any(c["outcome"] == "failed" for c in data.get("collectors", [])):
                raise ValueError("pytest collection failure")
        except (OSError, AssertionError, ValueError, KeyError) as error:
            marker = out / f"{name}-infra.json"
            infra[name] = read_json(marker)["error"] if marker.exists() else str(error) or "有効な実行証跡がない"
        else:
            runs[name], payloads[name] = run, data
    return runs, payloads, infra


def completion_rows(index, payloads, runs, out):
    backend = payloads.get("backend", {"tests": []})
    frontend = payloads.get("frontend", {"testResults": []})
    integration = payloads.get("integration", {"testResults": []})
    combined = {**frontend, "testResults": [*frontend["testResults"], *integration["testResults"]]}
    metadata, _ = metadata_index(execution_index(backend, combined))
    rows = review_rows(index, metadata, runs, payloads, out)
    observations = {
        test["nodeid"].replace("\\", "/"): prop["completion_observed"]
        for test in backend["tests"] for prop in test.get("user_properties", []) if "completion_observed" in prop
    }
    form = out.parent / "format-observations.json"
    format_rows = read_json(form) if form.is_file() else {}
    if format_rows:
        assert set(format_rows) == set(index["completion_probes"])
    for r in rows:
        key, decision = r["test_id"], index["decisions"][r["test_id"]]
        if r["previous_result"] == "FAIL" and r["result"] == "FAIL":
            r["note"] = decision["previous_note"]
        entry = index["completion"].get(key)
        if entry is None:
            continue
        r.update(entry)
        if r["completion_group"] == "E":
            r["state"] = "統合対象内・保留（祝日マスタ関連）"
        if r["node"] is None:
            r.update(note=entry["previous_hold"], next=entry["judgment"], web=entry["proposed_change"],
                     match="対象未到達・合否なし" if r["completion_group"] == "B" else "合否未判定")
            if key in format_rows:
                result = format_rows[key]
                assert result["input"] == index["completion_probes"][key]["rows"][0][result["field"]]
                r["supplemental"] = result
                r["supplemental_path"] = form.relative_to(ROOT).as_posix()
            continue
        r.update(reason_type=None, next=entry["judgment"], web=None)
        if r["node"] in observations:
            r["observed"] = observations[r["node"]]
        if r["result"] == "FAIL" and key == "E017-BE-P-033" and r["observed"] == [["E017", "warning", "break_minutes"]]:
            r.update(note="振休の休憩不足は2段階で警告する条件。BackendはE017の警告を1件返した。",
                     web="段階別の警告件数とWebでの集約の扱いを確認。")
        if r["scope"] and r["layer"] == "FE":
            r["match"] = "警告種別・対象項目が一致。Q03は確認待ち" if r["result"] == "PASS" else r["match"]
    return rows, combined


def totals_for(index, rows, payloads, infra):
    added = [r for r in rows if r["test_id"] in index["completion"] and r["node"]]
    held = [r for r in rows if r["test_id"] in index["completion"] and not r["node"]]
    previous = [r for r in rows if r["previous_result"]]
    excluded = [r for r in rows if r["stage"] == "対象外"]
    assert len(rows) == len({r["test_id"] for r in rows}) == 1848
    assert len(added) + len(held) == 113 and len(previous) == 1612 and len(excluded) == 123
    registered = [r for r in rows if r["node"]]
    assert len(registered) == len(previous) + len(added) and len(registered) + len(held) == 1725
    assert all(r["result"] == "未実施" and r["node"] is None for r in held + excluded)
    assert all(r["result"] == "未実施" or (r["evidence"] and r["sha256"] and r["executed"]) for r in registered)
    assert Counter(r["layer"] for r in added) == index["completion_generated"]
    formal_results = Counter(r["result"] for r in registered)
    assert sum(formal_results[x] for x in STATUSES[:3]) == sum(r["executed"] is not None for r in registered)
    return {
        "total": len(rows), "eligible": 1725, "excluded": len(excluded), "previous": len(previous),
        "added": len(added), "registered": len(registered), "pending": len(held), "formal_results": formal_results,
        "old_regression": Counter(r["result"] for r in previous),
        "previous_differences": {r["test_id"]: [r["previous_result"], r["result"]] for r in previous
                                 if r["previous_result"] != r["result"]},
        "added_by_layer": {layer: Counter(r["result"] for r in added if r["layer"] == layer) for layer in LAYERS.values()},
        "categories": Counter(r["category"] for r in added + held),
        "holds_by_group": Counter(r["completion_group"] for r in held),
        "added_by_group": Counter(r["completion_group"] for r in added),
        "pending_details": Counter(r["note"] for r in held),
        "diagnostic_cases": sum("supplemental" in r for r in held),
        "suites": {LAYERS[name]: (data["summary"] if name == "backend" else
                    {k: data[v] for k, v in zip(("passed", "failed", "skipped"),
                      ("numPassedTests", "numFailedTests", "numPendingTests"), strict=True)})
                   for name, data in payloads.items()},
        "infrastructure": infra,
    }


def output_book(path, out, rows, t):
    assert not path.exists() and path.resolve() not in {SOURCE.resolve(), PRIOR.resolve()}
    keep = digest(PRIOR)
    book = load_workbook(PRIOR)
    summary = add_table(book, "113件全件対応・集計", ("項目", "件数・結果"), [
        ("正式Excel総数", t["total"]), ("既存の対象外", t["excluded"]), ("統合対象", t["eligible"]),
        ("前回統合済み", t["previous"]), ("今回追加統合", t["added"]), ("累計統合済み", t["registered"]),
        ("対象内の統合保留", t["pending"]), ("対象内進捗", f'{t["registered"]/t["eligible"]:.2%}'),
        ("前回結果の変化", len(t["previous_differences"])), ("時刻形式の補足観測（正式合否なし）", t["diagnostic_cases"]),
        *[(f"累計 {s}", t["formal_results"][s]) for s in STATUSES],
        *[(f"{cat} {label}", t["categories"][cat]) for cat, label in (
            ("①", "テストで統合可能"), ("②", "正確な条件で実装差異を検証可能"),
            ("③", "Webアプリの変更が必要"), ("④", "仕様・作業範囲の判断が必要"))],
        *[(f"{g} {desc}／保留", t["holds_by_group"][g]) for g, desc in GROUPS.items()],
        *[(f"{g} {desc}／追加", t["added_by_group"][g]) for g, desc in GROUPS.items()],
        *[(f"{name} 全体 {k}", values.get(k, 0)) for name, values in t["suites"].items()
          for k in ("passed", "failed", "skipped")],
        *t["pending_details"].most_common(), *t["infrastructure"].items(),
    ], (90, 45))
    headers = ("正式ID", "元のシート名", "元の行", "層", "仕様ID", "対象／対象外", "統合状況", "今回の実行結果",
               "前回の実行結果", "最終実行日時（JST）", "自動テストコード", "コードSHA-256", "Excel期待との一致",
               "今回の再現状況", "保留の原因分類", "不一致・未統合の理由", "必要な次の対応", "Web変更の要否",
               "前回分類", "前回の保留理由", "前提", "入力値", "時・分の分離とWeb入力表現", "操作", "手順",
               "Excel期待結果", "仕様上の確認事項", "検証・代替範囲", "今回の実行証跡", "旧ID",
               "今回分類①～④", "今回の原因区分", "検証対象の処理", "判断・仕様確認事項", "補足実測（正式合否なし）", "補足証跡")
    widths = (23, 20, 10, 8, 13, 15, 22, 15, 15, 27, 64, 40, 33, 25, 29, 61, 65, 50, 13, 55, 40, 67,
              44, 18, 65, 72, 25, 46, 56, 20, 16, 15, 57, 73, 55, 57)
    target = [r for r in rows if "completion_group" in r]
    views = (("113件全件対応・全1848件", rows), ("対象113件・照合結果", target),
             ("今回保留の正式ID", [r for r in target if not r["node"]]),
             ("Excel判断待ち・正式ID", [r for r in target if r.get("category") == "④" and r["completion_group"] != "E"]),
             ("前回までのFAIL94件", [r for r in rows if r["previous_result"] == "FAIL"]))
    for title, records in views:
        def values():
            for r in records:
                probe = r.get("supplemental")
                observation = f'{probe["input"]!r} → {probe["observed"]}／送信{probe["requests"]}件' if probe else None
                yield (*row_values(r), r.get("category"), r.get("completion_group"), r.get("route"),
                       r.get("judgment"), observation, r.get("supplemental_path"))
        sheet = add_table(book, title, headers, values(), widths)
        sheet.freeze_panes = "D2"
        for i, row in enumerate(records, 2):
            item_link(sheet.cell(i, 1), row)
            sheet.row_dimensions[i].height = 51
            for cell in sheet[i]:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            sheet.cell(i, 8).fill = PatternFill("solid", fgColor={"PASS": "E0F0E3", "FAIL": "FADCDC"}.get(row["result"], "F7EBCD"))
    book.active = summary
    interim = out / path.name
    book.save(interim)
    book.close()
    previous, latest = load_workbook(PRIOR, read_only=True), load_workbook(interim, read_only=True)
    try:
        for title in previous.sheetnames:
            assert all(a == b for a, b in zip_longest(previous[title].values, latest[title].values)), title
        for title, records in views:
            assert [(r[0], r[6], r[7]) for r in list(latest[title].values)[1:]] == [
                (r["test_id"], r["stage"], r["result"]) for r in records
            ], title
    finally:
        previous.close()
        latest.close()
    assert digest(PRIOR) == keep
    interim.replace(path)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, required=True)
    cli.add_argument("--workbook", type=Path, required=True)
    args = cli.parse_args()
    out, target = args.results.resolve(), args.workbook.resolve()
    index = read_json(out / "excel-index.json")
    assert index["workbook_sha256"] == digest(SOURCE)
    runs, payloads, infra = collect_runs(out)
    rows, combined = completion_rows(index, payloads, runs, out)
    total = totals_for(index, rows, payloads, infra)
    if not infra:
        try:
            report_existing(out, rows, combined)
        except (OSError, ValueError, AssertionError, KeyError) as error:
            infra["spec-report"] = str(error) or "既存集計との照合に失敗"
    output_book(target, out, rows, total)
    total.update(source_sha256={k: v["source_sha256"] for k, v in runs.items()},
                 workbook=target.relative_to(ROOT).as_posix(), workbook_sha256=digest(target))
    write_json(out / "status-by-id.json", {r["test_id"]: r for r in rows})
    write_json(out / "verification.json", total)
    print({k: total[k] for k in ("registered", "pending", "formal_results", "suites", "infrastructure")})
    return 2 if infra else 1 if total["previous_differences"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
