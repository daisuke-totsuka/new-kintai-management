"""Verify current pytest/Vitest evidence and write the full attendance status workbook."""
import argparse
from collections import Counter, defaultdict
import importlib.util
from itertools import zip_longest
import json
from pathlib import Path
import re
import sys

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

from attendance_excel_batch import ROOT, SOURCE, PRIOR, digest, read_json, write_json

STATUS = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP", "pending": "SKIP", "todo": "SKIP"}
SOURCE_PREFIXES = ("backend/tests/test_attendance", "frontend/tests/components/attendance/",
                   "frontend/tests/lib/attendanceValidation")
REASONS = {
    "C": "既存テストと条件・層が異なる",
    "E": "Excelの期待結果が未確定",
}
CLOCK = re.compile(r"(?<!\d)(?:[01]\d|2[0-3]):[0-5]\d(?!\d)")


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


def verified_run(folder, scope):
    run = read_json(folder / f"{scope}-execution.json")
    hashes = run["files_sha256"]
    assert all(digest(ROOT / p) == h for p, h in hashes.items()), f"{scope} source changed"
    import hashlib
    assert hashlib.sha256(json.dumps(hashes, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest() == run["source_sha256"]
    path = folder / f"{scope}.json"
    assert digest(path) == run["result_sha256"], scope
    assert path.resolve() == (ROOT / run["result_path"]).resolve()
    payload = read_json(path)
    summary = payload["summary"] if scope == "backend" else {
        "passed": payload["numPassedTests"], "failed": payload["numFailedTests"], "skipped": payload["numPendingTests"],
    }
    assert run["exit_code"] == bool(summary.get("failed", 0)), (scope, run["exit_code"], summary)
    return run, payload


def execution_index(backend, frontend):
    outcomes = {}
    for test in backend["tests"]:
        node = test["nodeid"].replace("\\", "/")
        assert node not in outcomes
        outcomes[node] = STATUS[test["outcome"]]
    for suite in frontend["testResults"]:
        path = Path(suite["name"]).resolve().relative_to(ROOT).as_posix()
        for test in suite["assertionResults"]:
            key = f"{path}::{test['fullName']}"
            assert key not in outcomes
            outcomes[key] = STATUS[test["status"]]
    return outcomes


def metadata_index(outcomes):
    records = {}
    inventory = []
    for layer in ("backend", "frontend"):
        for path in sorted((ROOT / layer / "tests/metadata").glob("*.metadata.json")):
            items = read_json(path)
            for item in items if isinstance(items, list) else [items]:
                node = item.get("nodeid", "").replace("\\", "/")
                if not node.startswith(SOURCE_PREFIXES):
                    continue
                node_key = node.replace(" > ", " ") if layer == "frontend" else node
                status = outcomes.get(node_key)
                if status is None and layer == "frontend":
                    # Vitest can include nested suite names in fullName; retain the source file requirement.
                    file, name = node.split("::", 1)
                    matches = [s for n, s in outcomes.items()
                               if n.startswith(f"{file}::") and n.endswith(f" {item.get('testName', name)}")]
                    if len(matches) == 1:
                        status = matches[0]
                exists = (ROOT / node.split("::", 1)[0]).is_file()
                spec_ids = item.get("specIds", []) or ([item["specId"]] if item.get("specId") else [])
                text = f"{item.get('testName', '')} {item.get('input', '')} {item.get('expected', '')}"
                record = {"id": item.get("testId"), "nodeid": node, "status": status, "exists": exists,
                          "spec_ids": spec_ids, "layer": layer, "input": item.get("input", ""),
                          "name": item.get("testName", ""), "text": text}
                inventory.append(record)
                if record["id"]:
                    assert record["id"] not in records, record["id"]
                    records[record["id"]] = record
    return records, inventory


def related_candidates(case, by_spec):
    if "祝日マスタ" in case["precondition"]:
        return []
    wanted = set(CLOCK.findall(case["inputs"]))
    layer = {"FE": "frontend", "BE": "backend"}.get(case["layer"])
    ranks = []
    for item in by_spec[case["spec_id"]]:
        if item["layer"] != layer or not item["exists"] or not item["status"]:
            continue
        same_time = len(wanted.intersection(CLOCK.findall(item["input"])))
        same_operation = ("保存" in case["operation"] and "保存" in item["text"]) or (
            "提出" in case["operation"] and "提出" in item["text"]
        )
        if same_time and same_operation:
            ranks.append((same_time, item["nodeid"], item))
    return [item for _, _, item in sorted(ranks, key=lambda part: (-part[0], part[1]))[:3]]


def absence_reason(case, decision):
    if decision["class"] in REASONS:
        return REASONS[decision["class"]]
    if "祝日マスタ" in case["precondition"]:
        return "今回の対象外"
    if case["layer"] in {"FE", "IT"}:
        return "画面または結合の専用テストが必要"
    why = decision["why"]
    if any(phrase in why for phrase in ("表現未対応", "変換未対応", "入力欄が")):
        return "入力型・フィクスチャの変換が必要"
    if "期待" in why or "複数警告" in why:
        return "期待結果を検証する専用処理が必要"
    return "Backendの専用テストが必要"


def next_step(reason):
    return {
        "既存テストと条件・層が異なる": "既存ケースは維持し、Excelと同じ層・条件で個別実行できるケースを追加。",
        "Excelの期待結果が未確定": "Excel記載の確認事項を確定後、入力・操作・期待値を再照合。",
        "画面または結合の専用テストが必要": "FEの画面フィクスチャ、または結合の画面・API・状態の検証を層別に追加。",
        "入力型・フィクスチャの変換が必要": "Excelの入力型・空欄を維持して渡せるテストデータを追加。",
        "期待結果を検証する専用処理が必要": "期待欄と条件対応表を確認し、結果を個別に検証する処理を追加。",
        "Backendの専用テストが必要": "年月・設定・保存操作に応じたBackend検証処理を追加。",
        "今回の対象外": "対象範囲を確認。",
    }[reason]


def evaluated_rows(index, records, inventory, runs):
    by_spec = defaultdict(list)
    for item in inventory:
        if item["id"] not in index["cases"]:
            for spec in item["spec_ids"]:
                by_spec[spec].append(item)
    rows = []
    for key, case in index["cases"].items():
        decision = index["decisions"][key]
        category = decision["class"]
        result, executed, version, related, note = "未実施", None, None, [], None
        if category in ("A", "B"):
            meta = records[key]
            node = decision["nodeid"]
            assert meta["nodeid"] == node and meta["exists"]
            result = meta["status"] or "未実施"
            match = "照合済み（対象範囲）" if result == "PASS" else (
                "実行結果が期待と不一致" if result == "FAIL" else "条件を照合済み"
            )
            implementation = "実装済み"
            integration = "前回までに統合" if category == "A" else "今回統合・新規生成"
            if meta["status"]:
                run = runs[meta["layer"]]
                executed, version = run["finished_at"], run["source_sha256"]
            if result == "FAIL":
                note = "全角空白2文字をExcelは通常勤務扱いとするが、BackendはE018を返す。" if key in {
                    "E018-BE-S-002", "E018-BE-P-002"
                } else "pytestの失敗記録を参照。"
                todo = "Excelの期待値と実装との差を確認し、修正の扱いを決める。"
            else:
                todo = "現行コードで再実行・集計。" if result == "PASS" else "対象の実行条件を確認して再実行。"
        else:
            reason = absence_reason(case, decision)
            match = {"C": "既存と不一致", "D": "完全一致は未特定", "E": "Excelで確認待ち"}[category]
            node, integration = None, "仕様保留" if category == "E" else "未統合"
            implementation = "仕様未確定" if category == "E" else "未実装"
            if category == "C":
                candidate = records[decision["related_id"]]
                assert candidate["exists"] and candidate["status"]
                related = [candidate]
            elif category == "D":
                related = related_candidates(case, by_spec)
            todo, note = next_step(reason), decision["why"]
        rows.append({**case, "class": category, "state": f"{implementation}・{result}" if node else implementation,
                     "implementation": implementation, "result": result, "integration": integration, "match": match,
                     "executed_at": executed, "source_sha256": version, "nodeid": node, "legacy": decision.get("legacy"),
                     "related": [{"id": c["id"], "nodeid": c["nodeid"], "result": c["status"]} for c in related],
                     "reason": absence_reason(case, decision) if not node else None, "note": note, "next": todo})
    return rows


def add_table(book, title, headers, values, widths):
    sheet = book.create_sheet(title)
    sheet.append(headers)
    for row in values:
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(name="Meiryo", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="23496B")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for i, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    sheet.row_dimensions[1].height = 33
    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes = "B2"
    return sheet


def build_workbook(destination, rows, counts, reasons, outcome_counts, inventory, backend, frontend, out):
    assert destination.resolve() not in {SOURCE.resolve(), PRIOR.resolve()} and not destination.exists()
    old_digest = digest(PRIOR)
    book = load_workbook(PRIOR)
    summary = add_table(book, "一括統合・集計", ["集計項目", "件数", "説明"], [
        ("正式Excel行数", len(rows), "5シートにある一意な正式ID"),
        ("A 既存一致", counts["A"], "第8回の登録と今回の独立した結果を照合"),
        ("B 新規生成", counts["B"], "Excelの対象層・入力・操作・期待値をpytestに展開"),
        ("C 既存との差異", counts["C"], "候補テストの具体的な差異を記録"),
        ("D 未実装", counts["D"], "完全一致する実行単位なし。候補の結果は正式結果に使わない"),
        ("E 仕様保留", counts["E"], "Excelの期待結果が未確定"),
        ("累計統合済み", counts["A"] + counts["B"], "実装済みの正式ID。FAILも別記した上で含む"),
        ("未実装", counts["C"] + counts["D"], "Excelと同じ検証範囲の実装がない"),
        *[(status, outcome_counts[status], "正式ID単位の結果") for status in ("PASS", "FAIL", "SKIP", "未実施")],
        ("現行方式で生成できる未統合", 0, "適用可能な行は今回生成。新方式での件数は設計確定後に算定"),
        *[(reason, count, "未統合の内訳") for reason, count in reasons.most_common()],
        ("Backend実行完了", backend["finished_at"], backend["source_sha256"]),
        ("Frontend実行完了", frontend["finished_at"], frontend["source_sha256"]),
    ], [42, 29, 92])
    headers = ["正式ID", "層", "分類", "状態", "今回の統合状況", "実行結果", "最終実行日時（JST）",
               "コードSHA-256", "仕様ID", "出典", "対応テストコード（実行単位）", "旧Codex ID",
               "Excel仕様との一致", "未解決事項", "次に必要な対応", "既存の関連候補（参考）",
               "前提条件", "入力値（Excel原文）", "操作", "手順（Excel原文）", "期待結果（Excel原文）",
               "Excelの確度", "Excelの確認事項", "Excelの補足"]
    detail = add_table(book, "一括統合・全1848件", headers, [
        (r["test_id"], r["layer"], r["class"], r["state"], r["integration"], r["result"], r["executed_at"],
         r["source_sha256"], r["spec_id"], f"{r['sheet']} {r['row']}行", r["nodeid"], r["legacy"], r["match"],
         r["note"], r["next"], "\n".join(f"{c['id'] or ''} {c['nodeid']}（参考 {c['result']}）" for c in r["related"]),
         r["precondition"], r["inputs"], r["operation"], r["procedure"], r["expected"],
         r["certainty"], r["questions"], r["notes"])
        for r in rows
    ], [23, 8, 9, 22, 23, 12, 29, 40, 15, 27, 68, 15, 24, 55, 62, 62, 40, 59, 20, 58, 66, 28, 31, 52])
    detail.freeze_panes = "D2"
    for r, (id_cell, result_cell) in zip(rows, ((row[0], row[5]) for row in detail.iter_rows(min_row=2)), strict=True):
        id_cell.hyperlink = Hyperlink(ref=id_cell.coordinate, location=f"'{r['sheet']}'!A{r['row']}", display=r["test_id"])
        id_cell.style = "Hyperlink"
        if r["result"] == "FAIL":
            result_cell.fill = PatternFill("solid", fgColor="F9D8D8")
        elif r["result"] == "PASS":
            result_cell.fill = PatternFill("solid", fgColor="DDF0E3")
        else:
            result_cell.fill = PatternFill("solid", fgColor="F3E9CE")
    for row in detail.iter_rows(min_row=2):
        detail.row_dimensions[row[0].row].height = 45
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    add_table(book, "一括統合・既存実行単位", ["ID（未登録は空欄）", "層", "仕様ID", "コード", "今回の結果", "入力（metadata）"],
              [(m["id"], m["layer"], " / ".join(m["spec_ids"]), m["nodeid"], m["status"] or "未実施", m["input"])
               for m in inventory], [22, 15, 20, 84, 17, 58])
    book.active = summary
    # Keep the shared template and the prior results as historical records.
    scratch = out / destination.name
    book.save(scratch)
    book.close()
    verify_workbook(scratch, rows)
    assert digest(PRIOR) == old_digest
    scratch.replace(destination)


def verify_workbook(path, rows):
    old = load_workbook(PRIOR, read_only=True)
    new = load_workbook(path, read_only=True)
    assert new.sheetnames[:len(old.sheetnames)] == old.sheetnames
    for name in old.sheetnames:
        for before, after in zip_longest(old[name].values, new[name].values):
            assert before == after, name
    actual = [(r[0], r[2], r[5]) for r in list(new["一括統合・全1848件"].values)[1:]]
    assert actual == [(r["test_id"], r["class"], r["result"]) for r in rows]
    old.close()
    new.close()


def export_existing_reports(out, rows):
    official = {r["test_id"]: r["result"] for r in rows if r["class"] in ("A", "B")}
    screen = module("attendance_screen_report", "backend/scripts/export-test-result.py")
    screen.RESULT_PATHS = [out / "backend.json"]
    screen.OUTPUT_DIR = out / "backend-excel"
    screen.main()
    path = max(screen.OUTPUT_DIR.glob("勤務実績_*.xlsx"), key=lambda p: p.stat().st_mtime_ns)
    w = load_workbook(path, read_only=True)
    xlsx_results = [(r[0], r[7]) for r in list(w.active.values)[1:] if r[0] in official]
    w.close()
    assert len(xlsx_results) == len(official)
    assert dict(xlsx_results) == {k: {"PASS": "OK", "FAIL": "NG", "SKIP": "SKIP", "未実施": "未実施"}[v]
                                  for k, v in official.items()}
    spec = module("attendance_spec_report", "scripts/generate-spec-test-report.py")
    spec.FRONTEND_RESULT_PATH = out / "frontend.json"
    spec.BACKEND_RESULT_PATH = out / "backend.json"
    spec.OUTPUT_DIR = out / "spec-report"
    spec.main()
    coverage = read_json(spec.OUTPUT_DIR / "spec_test_coverage.json")
    mapped = [(r["test_id"], r["result"]) for r in coverage["test_mapping"] if r["test_id"] in official]
    assert len(mapped) == len(official) and dict(mapped) == official


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, required=True)
    cli.add_argument("--workbook", type=Path, required=True)
    args = cli.parse_args()
    out = args.results.resolve()
    index = read_json(out / "excel-index.json")
    assert index["workbook_sha256"] == digest(SOURCE)
    be, backend = verified_run(out, "backend")
    fe, frontend = verified_run(out, "frontend")
    outcomes = execution_index(backend, frontend)
    records, inv = metadata_index(outcomes)
    rows = evaluated_rows(index, records, inv, {"backend": be, "frontend": fe})
    counts = Counter(r["class"] for r in rows)
    result_counts = Counter(r["result"] for r in rows if r["class"] in ("A", "B"))
    reasons = Counter(r["reason"] for r in rows if r["reason"])
    registered = {r["test_id"]: r["result"] for r in rows if r["class"] in ("A", "B")}
    assert set(registered) == records.keys() & index["cases"].keys()
    assert len(rows) == 1848 and all(r["result"] == "PASS" for r in rows if r["class"] == "A")
    assert all(r["result"] == "未実施" and r["executed_at"] is None for r in rows if r["class"] in ("C", "D", "E"))
    export_existing_reports(out, rows)
    build_workbook(args.workbook.resolve(), rows, counts, reasons, result_counts, inv, be, fe, out)
    write_json(out / "verification.json", {
        "counts": counts, "registered": registered, "official_results": result_counts, "open_reasons": reasons,
        "backend": backend["summary"], "frontend": {"passed": frontend["numPassedTests"], "failed": frontend["numFailedTests"],
                                                   "skipped": frontend["numPendingTests"]},
        "prior_registered_regression": counts["A"], "workbook": args.workbook.resolve().relative_to(ROOT).as_posix(),
        "workbook_sha256": digest(args.workbook), "source_sha256": {"backend": be["source_sha256"], "frontend": fe["source_sha256"]},
    })
    write_json(out / "status-by-id.json", {r["test_id"]: r for r in rows})
    print(f"Excel: {len(rows)} {dict(counts)} / official: {dict(result_counts)} / open: {dict(reasons)}", flush=True)


if __name__ == "__main__":
    main()
