import html
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
RUN_AT = datetime.now()
RUN_ISO = RUN_AT.strftime("%Y-%m-%d %H:%M:%S")
TIMESTAMP = RUN_AT.strftime("%Y%m%d_%H%M%S")
REPORT_MODE = os.environ.get("TEST_REPORT_MODE", "standard")
TEST_RESULT_HEADERS = [
    "テストID",
    "種別",
    "画面名",
    "テスト項目",
    "入力値",
    "期待結果",
    "実際結果",
    "判定",
    "実行日時",
]

STATUS_FILL_COLORS = {
    "OK": "D9EAD3",
    "PASS": "D9EAD3",
    "PASSED": "D9EAD3",
    "Killed": "D9EAD3",
    "NG": "F4CCCC",
    "FAIL": "F4CCCC",
    "FAILED": "F4CCCC",
    "Survived": "F4CCCC",
    "SKIP": "FFF2CC",
    "SKIPPED": "FFF2CC",
    "No Coverage": "FCE5CD",
    "Timeout": "FCE5CD",
}


def main():
    artifacts = {
        "frontend_unit": organize_unit_results("frontend"),
        "backend_unit": organize_unit_results("backend"),
        "frontend_coverage": organize_frontend_coverage(),
        "backend_coverage": organize_backend_coverage(),
        "frontend_mutation": organize_frontend_mutation(),
        "backend_mutation": organize_backend_mutation(),
        "backend_integration": organize_backend_integration(),
    }
    summary_path = write_test_summary(artifacts)
    artifacts["test_summary"] = {"excel": summary_path}
    execution_summary_path = write_execution_summary_json(artifacts)
    artifacts["execution_summary"] = {"json": execution_summary_path}
    artifacts["root_bundle"] = aggregate_root_results(artifacts)
    write_artifact_manifest(artifacts)
    print(f"Test artifact generation completed: {summary_path}")


def organize_unit_results(target):
    unit_dir = ROOT / "test-results" / target / "unit"
    excel_dir = unit_dir / "excel"
    html_dir = unit_dir / "html"
    ensure_dir(unit_dir)
    ensure_dir(excel_dir)
    reset_dir(html_dir)

    result_path = unit_dir / "result.json"
    organized_result_path = result_path

    summary = parse_test_summary(result_path, target)
    test_rows = parse_test_rows(result_path, target)
    html_path = html_dir / "index.html"
    write_test_html(html_path, f"{target.capitalize()} Unit Test Result", summary, test_rows)

    latest_excels = latest_screen_excels(excel_dir)
    for source_path in latest_excels:
        copied_path = excel_dir / source_path.name
        copy_file(source_path, copied_path)
        style_workbook_file(copied_path)

    combined_path = excel_dir / f"{target}_test_results.xlsx"
    combined_rows = combine_screen_excels(latest_excels, combined_path)

    return {
        "json": path_or_none(organized_result_path),
        "html": path_or_none(html_path),
        "excel": path_or_none(combined_path),
        "screen_excels": [path_or_none(excel_dir / path.name) for path in latest_excels],
        "summary": summary,
        "rows": combined_rows,
        "test_rows": test_rows,
        "source_json": path_or_none(result_path),
    }


def organize_frontend_coverage():
    source_dir = ROOT / "test-results" / "frontend" / "coverage" / "raw"
    target_dir = ROOT / "test-results" / "frontend" / "coverage" / "latest"
    html_dir = target_dir / "html"
    history_dir = ROOT / "test-results" / "frontend" / "coverage" / "history" / TIMESTAMP
    ensure_dir(target_dir)
    reset_dir(html_dir)
    ensure_dir(history_dir)

    source_summary = source_dir / "coverage-summary.json"
    source_final = source_dir / "coverage-final.json"
    target_summary = target_dir / "coverage-summary.json"
    target_final = target_dir / "coverage-final.json"
    if source_summary.exists():
        copy_file(source_summary, target_summary)
        copy_file(source_summary, history_dir / "coverage-summary.json")
    if source_final.exists():
        copy_file(source_final, target_final)
        copy_file(source_final, history_dir / "coverage-final.json")
    if source_dir.exists():
        copy_tree_contents(
            source_dir,
            html_dir,
            ignore_names={"coverage-summary.json", "coverage-final.json"},
        )
        copy_tree_contents(
            source_dir,
            history_dir / "html",
            ignore_names={"coverage-summary.json", "coverage-final.json"},
        )

    result_summary = parse_test_summary(ROOT / "test-results" / "frontend" / "unit" / "result.json", "frontend")
    coverage_data = build_frontend_coverage_data(target_summary, target_final, result_summary)
    excel_path = target_dir / "coverage.xlsx"
    write_coverage_excel(excel_path, "Frontend Coverage", coverage_data)
    if excel_path.exists():
        copy_file(excel_path, history_dir / "coverage.xlsx")

    return {
        "json": [path_or_none(target_summary), path_or_none(target_final)],
        "html": path_or_none(html_dir / "index.html"),
        "excel": path_or_none(excel_path),
        "history": path_or_none(history_dir),
        "summary": coverage_data["summary"],
        "files": coverage_data["files"],
    }


def organize_backend_coverage():
    source_dir = ROOT / "test-results" / "backend" / "coverage" / "raw"
    target_dir = ROOT / "test-results" / "backend" / "coverage" / "latest"
    html_dir = target_dir / "html"
    history_dir = ROOT / "test-results" / "backend" / "coverage" / "history" / TIMESTAMP
    ensure_dir(target_dir)
    reset_dir(html_dir)
    ensure_dir(history_dir)

    source_json = source_dir / "coverage.json"
    target_json = target_dir / "coverage.json"
    if source_json.exists():
        copy_file(source_json, target_json)
        copy_file(source_json, history_dir / "coverage.json")
    if (source_dir / "html").exists():
        copy_tree_contents(source_dir / "html", html_dir)
        copy_tree_contents(source_dir / "html", history_dir / "html")

    result_summary = parse_test_summary(ROOT / "test-results" / "backend" / "unit" / "result.json", "backend")
    coverage_data = build_backend_coverage_data(target_json, result_summary)
    excel_path = target_dir / "coverage.xlsx"
    write_coverage_excel(excel_path, "Backend Coverage", coverage_data)
    if excel_path.exists():
        copy_file(excel_path, history_dir / "coverage.xlsx")

    return {
        "json": [path_or_none(target_json)],
        "html": path_or_none(html_dir / "index.html"),
        "excel": path_or_none(excel_path),
        "history": path_or_none(history_dir),
        "summary": coverage_data["summary"],
        "files": coverage_data["files"],
    }


def organize_frontend_mutation():
    source_dir = ROOT / "test-results" / "frontend" / "mutation" / "raw"
    source_json = source_dir / "mutation.json"
    target_root = ROOT / "test-results" / "frontend" / "mutation"
    latest_dir = target_root / "latest"
    html_dir = latest_dir / "html"
    history_dir = target_root / "history" / TIMESTAMP
    ensure_dir(latest_dir)
    reset_dir(html_dir)
    ensure_dir(history_dir)

    target_json = latest_dir / "mutation.json"
    source_execution = mutation_execution_source(
        source_dir / "execution.json",
        ROOT / "test-results" / "summary" / "steps" / "frontend_mutation.json",
    )
    target_execution = latest_dir / "execution.json"
    if source_json.exists():
        copy_file(source_json, target_json)
        copy_file(source_json, history_dir / "mutation.json")
    if source_execution.exists():
        copy_file(source_execution, target_execution)
        copy_file(source_execution, history_dir / "execution.json")
    if source_dir.exists():
        copy_tree_contents(source_dir, html_dir, ignore_names={"mutation.json", "execution.json"})
        copy_tree_contents(source_dir, history_dir / "html", ignore_names={"mutation.json", "execution.json"})

    mutation_data = build_frontend_mutation_data(target_json)
    apply_mutation_execution_metadata(mutation_data, target_execution, target_json)
    summary_json_path = latest_dir / "mutation-summary.json"
    write_json_file(summary_json_path, mutation_summary_json(mutation_data, target_json))
    copy_file(summary_json_path, history_dir / "mutation-summary.json")

    excel_path = latest_dir / "mutation.xlsx"
    write_mutation_excel(excel_path, "Frontend Mutation", mutation_data)
    if excel_path.exists():
        copy_file(excel_path, history_dir / "mutation.xlsx")

    return {
        "json": [path_or_none(target_json), path_or_none(summary_json_path)],
        "html": path_or_none(html_dir / "index.html"),
        "excel": path_or_none(excel_path),
        "history": path_or_none(history_dir),
        "summary": mutation_data["summary"],
        "details": mutation_data["details"],
        "execution": read_json(target_execution) if target_execution.exists() else {},
    }


def organize_backend_mutation():
    source_dir = ROOT / "test-results" / "backend" / "mutation" / "raw"
    source_json = source_dir / "mutation-summary.json"
    target_root = ROOT / "test-results" / "backend" / "mutation"
    latest_dir = target_root / "latest"
    html_dir = latest_dir / "html"
    history_dir = target_root / "history" / TIMESTAMP
    ensure_dir(latest_dir)
    reset_dir(html_dir)
    ensure_dir(history_dir)

    target_json = latest_dir / "mutation-summary.json"
    source_execution = mutation_execution_source(
        source_dir / "execution.json",
        ROOT / "test-results" / "summary" / "steps" / "backend_mutation.json",
    )
    target_execution = latest_dir / "execution.json"
    if source_json.exists():
        copy_file(source_json, target_json)
        copy_file(source_json, history_dir / "mutation-summary.json")
    if source_execution.exists():
        copy_file(source_execution, target_execution)
        copy_file(source_execution, history_dir / "execution.json")
    source_txt = source_dir / "mutation-summary.txt"
    if source_txt.exists():
        copy_file(source_txt, latest_dir / "mutation-summary.txt")
        copy_file(source_txt, history_dir / "mutation-summary.txt")
    source_progress = source_dir / "progress.json"
    if source_progress.exists():
        copy_file(source_progress, latest_dir / "progress.json")
        copy_file(source_progress, history_dir / "progress.json")

    mutation_data = build_backend_mutation_data(target_json)
    apply_mutation_execution_metadata(mutation_data, target_execution, target_json)
    html_path = html_dir / "index.html"
    write_mutation_html(html_path, "Backend Mutation", mutation_data)
    copy_file(html_path, history_dir / "html" / "index.html")

    excel_path = latest_dir / "mutation.xlsx"
    write_mutation_excel(excel_path, "Backend Mutation", mutation_data)
    if excel_path.exists():
        copy_file(excel_path, history_dir / "mutation.xlsx")

    return {
        "json": [path_or_none(target_json), path_or_none(latest_dir / "progress.json")],
        "html": path_or_none(html_path),
        "excel": path_or_none(excel_path),
        "history": path_or_none(history_dir),
        "summary": mutation_data["summary"],
        "details": mutation_data["details"],
        "execution": read_json(target_execution) if target_execution.exists() else {},
    }


def organize_backend_integration():
    integration_dir = ROOT / "test-results" / "backend" / "integration"
    html_dir = integration_dir / "html"
    ensure_dir(integration_dir)
    reset_dir(html_dir)

    result_path = integration_dir / "result.json"
    summary = parse_test_summary(result_path, "backend")
    test_rows = parse_test_rows(result_path, "backend")
    if not result_path.exists():
        summary["status"] = "NOT_RUN"
    elif summary["total"] > 0 and summary["passed"] == 0 and summary["failed"] == 0 and summary["skipped"] == summary["total"]:
        summary["status"] = "SKIP"

    html_path = html_dir / "index.html"
    write_test_html(html_path, "Backend Integration Test Result", summary, test_rows)

    excel_path = integration_dir / "integration.xlsx"
    write_test_result_excel(excel_path, "Backend Integration Test Result", test_rows, summary)

    summary_path = integration_dir / "summary.json"
    write_json_file(
        summary_path,
        {
            "generated_at": RUN_ISO,
            "status": summary["status"],
            "total": summary["total"],
            "passed": summary["passed"],
            "failed": summary["failed"],
            "skipped": summary["skipped"],
            "result_json": relative_path(result_path) if result_path.exists() else "",
            "note": "RUN_BACKEND_INTEGRATION_TESTS=1 is required for live DB execution; otherwise tests are recorded as SKIP.",
        },
    )

    execution_path = integration_dir / "execution.json"
    return {
        "json": [path_or_none(result_path), path_or_none(summary_path), path_or_none(execution_path)],
        "html": path_or_none(html_path),
        "excel": path_or_none(excel_path),
        "summary": summary,
        "test_rows": test_rows,
        "execution": read_json(execution_path) if execution_path.exists() else {},
    }


def build_frontend_coverage_data(summary_path, final_path, result_summary):
    if not summary_path.exists():
        return empty_coverage_data(result_summary)

    summary_json = read_json(summary_path)
    final_json = read_json(final_path) if final_path.exists() else {}
    total = summary_json.get("total", {})
    files = []

    for file_name, metrics in sorted(summary_json.items()):
        if file_name == "total":
            continue
        file_cov = final_json.get(file_name, {})
        files.append(
            {
                "file": relative_path(file_name),
                "statements": pct(metrics, "statements"),
                "branches": pct(metrics, "branches"),
                "functions": pct(metrics, "functions"),
                "lines": pct(metrics, "lines"),
                "uncovered": format_line_ranges(frontend_uncovered_lines(file_cov)),
            }
        )

    return {
        "summary": {
            "statements": pct(total, "statements"),
            "branches": pct(total, "branches"),
            "functions": pct(total, "functions"),
            "lines": pct(total, "lines"),
            "run_at": RUN_ISO,
            "test_total": result_summary["total"],
            "passed": result_summary["passed"],
            "failed": result_summary["failed"],
            "skipped": result_summary["skipped"],
            "status": "OK",
        },
        "files": files,
    }


def build_backend_coverage_data(json_path, result_summary):
    if not json_path.exists():
        return empty_coverage_data(result_summary)

    data = read_json(json_path)
    totals = data.get("totals", {})
    files = []
    for file_name, file_data in sorted((data.get("files") or {}).items()):
        summary = file_data.get("summary", {})
        files.append(
            {
                "file": relative_path(file_name),
                "statements": percent(summary.get("percent_statements_covered", summary.get("percent_covered"))),
                "branches": percent(summary.get("percent_branches_covered")),
                "functions": "N/A",
                "lines": percent(summary.get("percent_covered")),
                "uncovered": format_line_ranges(file_data.get("missing_lines") or []),
            }
        )

    return {
        "summary": {
            "statements": percent(totals.get("percent_statements_covered", totals.get("percent_covered"))),
            "branches": percent(totals.get("percent_branches_covered")),
            "functions": "N/A",
            "lines": percent(totals.get("percent_covered")),
            "run_at": RUN_ISO,
            "test_total": result_summary["total"],
            "passed": result_summary["passed"],
            "failed": result_summary["failed"],
            "skipped": result_summary["skipped"],
            "status": "OK",
        },
        "files": files,
    }


def empty_coverage_data(result_summary):
    return {
        "summary": {
            "statements": "N/A",
            "branches": "N/A",
            "functions": "N/A",
            "lines": "N/A",
            "run_at": RUN_ISO,
            "test_total": result_summary["total"],
            "passed": result_summary["passed"],
            "failed": result_summary["failed"],
            "skipped": result_summary["skipped"],
            "status": "NOT_RUN",
        },
        "files": [],
    }


def build_frontend_mutation_data(json_path):
    if not json_path.exists():
        return empty_mutation_data("NOT_RUN")

    data = read_json(json_path)
    tests_by_id = {}
    for test_file, body in (data.get("testFiles") or {}).items():
        for test in body.get("tests", []):
            tests_by_id[str(test.get("id"))] = f"{test_file}: {test.get('name', '')}"

    counts = mutation_counts()
    details = []
    for file_name, file_data in sorted((data.get("files") or {}).items()):
        source = file_data.get("source", "")
        for mutant in file_data.get("mutants", []):
            status = normalize_status(mutant.get("status"))
            counts[status] = counts.get(status, 0) + 1
            location = mutant.get("location") or {}
            start = location.get("start") or {}
            killed_by = [
                tests_by_id.get(str(test_id), str(test_id))
                for test_id in mutant.get("killedBy", [])
            ]
            details.append(
                {
                    "file": file_name,
                    "line": start.get("line", ""),
                    "mutator": mutant.get("mutatorName", ""),
                    "original": source_snippet(source, location),
                    "replacement": mutant.get("replacement", ""),
                    "status": status,
                    "result": "Killed" if status == "Killed" else "Survived" if status == "Survived" else status,
                    "killed_by": "\n".join(killed_by),
                    "priority": "",
                    "needs_test": "",
                    "memo": mutant.get("statusReason", ""),
                }
            )

    return {
        "summary": summarize_mutation_counts(counts),
        "details": details,
    }


def build_backend_mutation_data(json_path):
    if not json_path.exists():
        return empty_mutation_data("未導入")

    data = read_json(json_path)
    results = data.get("results") or {}
    selected = {key: value for key, value in results.items() if key.endswith("_final")}
    if not selected:
        selected = results

    counts = mutation_counts()
    details = []
    for result_name, result in sorted(selected.items()):
        counts["Killed"] += int(result.get("killed", 0) or 0)
        counts["Survived"] += int(result.get("survived", 0) or 0)
        counts["Timeout"] += int(result.get("timeout", 0) or 0)
        counts["Ignored"] += int(result.get("incompetent", 0) or 0)
        counts["No Coverage"] += int(result.get("no_test", 0) or 0)
        for item in result.get("survived_items", []):
            line, column = item.get("start_pos", ["", ""])
            diff = item.get("diff") or []
            details.append(
                {
                    "file": result.get("file", result_name),
                    "line": line,
                    "mutator": item.get("operator", ""),
                    "original": "\n".join(line for line in diff if str(line).startswith("-")),
                    "replacement": "\n".join(line for line in diff if str(line).startswith("+")),
                    "status": "Survived",
                    "result": "Survived",
                    "killed_by": "",
                    "priority": "",
                    "needs_test": "",
                    "memo": f"{result_name} / {item.get('definition_name', '')} / occurrence={item.get('occurrence', '')} / column={column}",
                }
            )

    return {
        "summary": summarize_mutation_counts(counts),
        "details": details,
    }


def empty_mutation_data(status):
    return {
        "summary": {
            "total": 0,
            "killed": 0,
            "survived": 0,
            "timeout": 0,
            "no_coverage": 0,
            "ignored": 0,
            "score": "N/A",
            "run_at": RUN_ISO,
            "generated_at": RUN_ISO,
            "status": status,
            "execution_mode": "not_available",
            "execution_status": status,
            "executed_at": "",
            "mutation_executed": False,
            "reused_at": "",
            "reuse_reason": "",
            "source_json": "",
        },
        "details": [],
    }


def mutation_counts():
    return {
        "Killed": 0,
        "Survived": 0,
        "Timeout": 0,
        "No Coverage": 0,
        "Ignored": 0,
    }


def summarize_mutation_counts(counts):
    total = sum(counts.values())
    denominator = counts["Killed"] + counts["Survived"] + counts["Timeout"] + counts["No Coverage"]
    score = round((counts["Killed"] / denominator) * 100, 2) if denominator else "N/A"
    return {
        "total": total,
        "killed": counts["Killed"],
        "survived": counts["Survived"],
        "timeout": counts["Timeout"],
        "no_coverage": counts["No Coverage"],
        "ignored": counts["Ignored"],
        "score": score,
        "run_at": RUN_ISO,
        "generated_at": RUN_ISO,
        "status": "OK",
        "execution_mode": "unknown",
        "execution_status": "UNKNOWN",
        "executed_at": "",
        "mutation_executed": "",
        "reused_at": "",
        "reuse_reason": "",
        "source_json": "",
    }


def mutation_summary_json(mutation_data, source_json_path):
    summary = mutation_data["summary"]
    return {
        "total": summary["total"],
        "killed": summary["killed"],
        "survived": summary["survived"],
        "timeout": summary["timeout"],
        "no_coverage": summary["no_coverage"],
        "ignored": summary["ignored"],
        "score": summary["score"],
        "run_at": summary["run_at"],
        "generated_at": summary.get("generated_at", RUN_ISO),
        "status": summary["status"],
        "execution_mode": summary.get("execution_mode", ""),
        "execution_status": summary.get("execution_status", ""),
        "executed_at": summary.get("executed_at", ""),
        "mutation_executed": summary.get("mutation_executed", ""),
        "reused_at": summary.get("reused_at", ""),
        "reuse_reason": summary.get("reuse_reason", ""),
        "detail_count": len(mutation_data["details"]),
        "source_json": relative_path(source_json_path) if source_json_path.exists() else "",
    }


def mutation_execution_source(source_execution_path, step_execution_path):
    if REPORT_MODE == "full" and step_execution_path.exists():
        step_execution = read_json(step_execution_path)
        mode = step_execution.get("execution_mode") or step_execution.get("result_mode")
        if mode in {"previous_result_reused", "current_run"}:
            return step_execution_path
    return source_execution_path


def apply_mutation_execution_metadata(mutation_data, execution_path, source_json_path):
    summary = mutation_data["summary"]
    execution = read_json(execution_path) if execution_path.exists() else {}
    source_exists = source_json_path.exists()
    source_time = file_timestamp(source_json_path) if source_exists else ""

    execution_mode_hint = execution.get("execution_mode") or execution.get("result_mode")
    if execution_mode_hint == "previous_result_reused":
        execution_mode = "previous_result_reused"
        execution_status = execution.get("status", "")
        executed_at = (
            execution.get("mutation_executed_at")
            or execution.get("referenced_executed_at")
            or execution.get("executed_at", "")
            or source_time
        )
        mutation_executed = False
        reused_at = execution.get("reused_at", "") or execution.get("finished_at", "")
        reuse_reason = execution.get("reuse_reason", "")
    elif REPORT_MODE == "full" and execution:
        execution_mode = "current_run"
        execution_status = execution.get("status", "")
        executed_at = execution.get("finished_at", "") or source_time
        mutation_executed = True
        reused_at = ""
        reuse_reason = ""
    elif execution and source_exists:
        execution_mode = "standalone_run"
        execution_status = execution.get("status", "")
        executed_at = execution.get("finished_at", "") or source_time
        mutation_executed = execution.get("mutation_executed", True)
        reused_at = ""
        reuse_reason = ""
    elif source_exists:
        execution_mode = "previous_result"
        execution_status = "COPIED_PREVIOUS"
        executed_at = execution.get("finished_at", "") or source_time
        mutation_executed = False
        reused_at = RUN_ISO
        reuse_reason = "source result copied without execution metadata"
    else:
        execution_mode = "not_available"
        execution_status = "NOT_RUN"
        executed_at = ""
        mutation_executed = False
        reused_at = ""
        reuse_reason = ""

    summary["generated_at"] = RUN_ISO
    summary["execution_mode"] = execution_mode
    summary["execution_status"] = execution_status
    summary["executed_at"] = executed_at
    summary["mutation_executed"] = mutation_executed
    summary["reused_at"] = reused_at
    summary["reuse_reason"] = reuse_reason
    summary["source_json"] = relative_path(source_json_path) if source_exists else ""
    summary["run_at"] = executed_at or summary.get("run_at", RUN_ISO)
    if not source_exists:
        summary["status"] = "NOT_RUN"


def write_coverage_excel(path, title, coverage_data):
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    summary_rows = [
        ["項目", "値"],
        ["Statements %", coverage_data["summary"]["statements"]],
        ["Branches %", coverage_data["summary"]["branches"]],
        ["Functions %", coverage_data["summary"]["functions"]],
        ["Lines %", coverage_data["summary"]["lines"]],
        ["実行日時", coverage_data["summary"]["run_at"]],
        ["テスト総数", coverage_data["summary"]["test_total"]],
        ["PASS", coverage_data["summary"]["passed"]],
        ["FAIL", coverage_data["summary"]["failed"]],
        ["SKIP", coverage_data["summary"]["skipped"]],
    ]
    append_rows(summary_sheet, summary_rows)

    detail_sheet = workbook.create_sheet("FileDetail")
    if title.startswith("Backend"):
        detail_rows = [["ファイル名", "Coverage %", "Branch Coverage %", "未Coverage行"]]
        for file_row in coverage_data["files"]:
            detail_rows.append(
                [
                    file_row["file"],
                    file_row["lines"],
                    file_row["branches"],
                    file_row["uncovered"],
                ]
            )
    else:
        detail_rows = [["ファイル名", "Statements %", "Branches %", "Functions %", "Lines %", "未Coverage行"]]
        for file_row in coverage_data["files"]:
            detail_rows.append(
                [
                    file_row["file"],
                    file_row["statements"],
                    file_row["branches"],
                    file_row["functions"],
                    file_row["lines"],
                    file_row["uncovered"],
                ]
            )
    append_rows(detail_sheet, detail_rows)
    finish_workbook(workbook, title)
    ensure_dir(path.parent)
    workbook.save(path)


def write_mutation_excel(path, title, mutation_data):
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    summary = mutation_data["summary"]
    append_rows(
        summary_sheet,
        [
            ["項目", "値"],
            ["Total Mutants", summary["total"]],
            ["Killed", summary["killed"]],
            ["Survived", summary["survived"]],
            ["Timeout", summary["timeout"]],
            ["No Coverage", summary["no_coverage"]],
            ["Ignored", summary["ignored"]],
            ["Mutation Score", summary["score"]],
            ["実行日時", summary["run_at"]],
            ["生成日時", summary.get("generated_at", RUN_ISO)],
            ["Execution Mode", summary.get("execution_mode", "")],
            ["Execution Status", summary.get("execution_status", "")],
            ["Mutation Executed", summary.get("mutation_executed", "")],
            ["Reused At", summary.get("reused_at", "")],
            ["Reuse Reason", summary.get("reuse_reason", "")],
            ["Source JSON", summary.get("source_json", "")],
            ["状態", summary["status"]],
        ],
    )

    detail_sheet = workbook.create_sheet("Detail")
    detail_rows = [
        [
            "対象ファイル",
            "行番号",
            "Mutator",
            "Mutation内容",
            "Status",
            "KilledBy",
            "優先度",
            "テスト追加要否",
            "分析メモ",
        ]
    ]
    for row in mutation_data["details"]:
        detail_rows.append(
            [
                row["file"],
                row["line"],
                row["mutator"],
                row["replacement"],
                row["status"],
                row["killed_by"],
                row["priority"],
                row["needs_test"],
                row["memo"],
            ]
        )
    append_rows(detail_sheet, detail_rows)
    finish_workbook(workbook, title)
    ensure_dir(path.parent)
    workbook.save(path)


def write_test_summary(artifacts):
    output_dir = ROOT / "test-results" / "summary"
    ensure_dir(output_dir)
    output_path = output_dir / "test_summary.xlsx"
    workbook = Workbook()

    overall = workbook.active
    overall.title = "全体サマリー"
    append_rows(overall, build_overall_summary_rows(artifacts))

    append_test_result_sheet(workbook, "Frontend通常テスト", artifacts["frontend_unit"]["rows"])
    append_test_result_sheet(workbook, "Backend通常テスト", artifacts["backend_unit"]["rows"])
    append_coverage_sheet(workbook, "Frontend Coverage", artifacts["frontend_coverage"])
    append_coverage_sheet(workbook, "Backend Coverage", artifacts["backend_coverage"])
    append_mutation_sheet(workbook, "Frontend Mutation", artifacts["frontend_mutation"])
    append_mutation_sheet(workbook, "Backend Mutation", artifacts["backend_mutation"])
    append_test_result_sheet(workbook, "Backend Integration", integration_rows(artifacts["backend_integration"]))
    append_issue_sheet(workbook, artifacts)

    finish_workbook(workbook, "Test Summary")
    workbook.save(output_path)
    return output_path


def append_test_result_sheet(workbook, title, rows):
    sheet = workbook.create_sheet(title)
    if rows:
        append_rows(sheet, rows)
    else:
        append_rows(sheet, [TEST_RESULT_HEADERS, ["", "", "", "結果なし", "", "", "", "NOT_RUN", RUN_ISO]])


def append_coverage_sheet(workbook, title, artifact):
    sheet = workbook.create_sheet(title)
    summary = artifact["summary"]
    if title.startswith("Backend"):
        append_rows(
            sheet,
            [
                ["Summary", ""],
                ["Statements / Lines", summary["lines"]],
                ["Branches", summary["branches"]],
                ["Functions", summary["functions"]],
                ["実行日時", summary["run_at"]],
                [],
                ["ファイル名", "Coverage %", "Branch Coverage %", "未Coverage行"],
            ],
        )
        for file_row in artifact["files"]:
            sheet.append([file_row["file"], file_row["lines"], file_row["branches"], file_row["uncovered"]])
    else:
        append_rows(
            sheet,
            [
                ["Summary", ""],
                ["Statements %", summary["statements"]],
                ["Branches %", summary["branches"]],
                ["Functions %", summary["functions"]],
                ["Lines %", summary["lines"]],
                ["実行日時", summary["run_at"]],
                [],
                ["ファイル名", "Statements %", "Branches %", "Functions %", "Lines %", "未Coverage行"],
            ],
        )
        for file_row in artifact["files"]:
            sheet.append(
                [
                    file_row["file"],
                    file_row["statements"],
                    file_row["branches"],
                    file_row["functions"],
                    file_row["lines"],
                    file_row["uncovered"],
                ]
            )


def append_mutation_sheet(workbook, title, artifact):
    sheet = workbook.create_sheet(title)
    summary = artifact["summary"]
    append_rows(
        sheet,
        [
            ["Summary", ""],
            ["Total Mutants", summary["total"]],
            ["Killed", summary["killed"]],
            ["Survived", summary["survived"]],
            ["Timeout", summary["timeout"]],
            ["No Coverage", summary["no_coverage"]],
            ["Ignored", summary["ignored"]],
            ["Mutation Score", summary["score"]],
            ["実行日時", summary["run_at"]],
            ["生成日時", summary.get("generated_at", RUN_ISO)],
            ["Execution Mode", summary.get("execution_mode", "")],
            ["Execution Status", summary.get("execution_status", "")],
            ["Mutation Executed", summary.get("mutation_executed", "")],
            ["Reused At", summary.get("reused_at", "")],
            ["Reuse Reason", summary.get("reuse_reason", "")],
            ["Source JSON", summary.get("source_json", "")],
            [],
            [
                "対象ファイル",
                "行番号",
                "Mutator",
                "Mutation内容",
                "Status",
                "KilledBy",
                "優先度",
                "テスト追加要否",
                "分析メモ",
            ],
        ],
    )
    for row in artifact["details"]:
        sheet.append(
            [
                row["file"],
                row["line"],
                row["mutator"],
                row["replacement"],
                row["status"],
                row["killed_by"],
                row["priority"],
                row["needs_test"],
                row["memo"],
            ]
        )


def build_overall_summary_rows(artifacts):
    frontend_unit = artifacts["frontend_unit"]["summary"]
    backend_unit = artifacts["backend_unit"]["summary"]
    frontend_coverage = artifacts["frontend_coverage"]["summary"]
    backend_coverage = artifacts["backend_coverage"]["summary"]
    frontend_mutation = artifacts["frontend_mutation"]["summary"]
    backend_mutation = artifacts["backend_mutation"]["summary"]
    backend_integration = artifacts["backend_integration"]["summary"]

    return [
        ["項目", "Frontend", "Backend"],
        ["テスト総数", frontend_unit["total"], backend_unit["total"]],
        ["PASS", frontend_unit["passed"], backend_unit["passed"]],
        ["FAIL", frontend_unit["failed"], backend_unit["failed"]],
        ["SKIP", frontend_unit["skipped"], backend_unit["skipped"]],
        ["Statements", frontend_coverage["statements"], backend_coverage["statements"]],
        ["Branches", frontend_coverage["branches"], backend_coverage["branches"]],
        ["Functions", frontend_coverage["functions"], backend_coverage["functions"]],
        ["Lines", frontend_coverage["lines"], backend_coverage["lines"]],
        ["Mutation Score", frontend_mutation["score"], backend_mutation["score"]],
        ["Mutation Execution Mode", frontend_mutation.get("execution_mode", ""), backend_mutation.get("execution_mode", "")],
        ["Mutation Execution Status", frontend_mutation.get("execution_status", ""), backend_mutation.get("execution_status", "")],
        ["Mutation Executed", frontend_mutation.get("mutation_executed", ""), backend_mutation.get("mutation_executed", "")],
        ["Mutation Reused At", frontend_mutation.get("reused_at", ""), backend_mutation.get("reused_at", "")],
        ["Survived", frontend_mutation["survived"], backend_mutation["survived"]],
        ["No Coverage", frontend_mutation["no_coverage"], backend_mutation["no_coverage"]],
        ["Integration Status", "", backend_integration["status"]],
        ["Integration Total", "", backend_integration["total"]],
        ["Integration PASS", "", backend_integration["passed"]],
        ["Integration FAIL", "", backend_integration["failed"]],
        ["Integration SKIP", "", backend_integration["skipped"]],
        ["実行日時", RUN_ISO, RUN_ISO],
    ]


def integration_rows(artifact):
    rows = [["Status", "Test", "File", "Duration", "Message"]]
    for row in artifact.get("test_rows", []):
        rows.append(
            [
                row.get("status", ""),
                row.get("name", ""),
                row.get("file", ""),
                row.get("duration", ""),
                row.get("message", ""),
            ]
        )
    if len(rows) == 1:
        summary = artifact.get("summary", {})
        rows.append([summary.get("status", "NOT_RUN"), "Backend integration tests", "", "", "No integration result rows"])
    return rows


def append_issue_sheet(workbook, artifacts):
    sheet = workbook.create_sheet("残課題")
    append_rows(sheet, build_issue_rows(artifacts))


def build_issue_rows(artifacts):
    rows = [["分類", "対象", "件数", "根拠", "詳細"]]

    issue_test_rows(rows, "FAILテスト", "Frontend", artifacts["frontend_unit"].get("test_rows", []), {"failed", "error"})
    issue_test_rows(rows, "FAILテスト", "Backend", artifacts["backend_unit"].get("test_rows", []), {"failed", "error"})
    issue_test_rows(rows, "SKIPテスト", "Frontend", artifacts["frontend_unit"].get("test_rows", []), {"skipped", "pending", "todo"})
    issue_test_rows(rows, "SKIPテスト", "Backend", artifacts["backend_unit"].get("test_rows", []), {"skipped"})

    issue_coverage_rows(rows, "Frontend", artifacts["frontend_coverage"].get("files", []))
    issue_coverage_rows(rows, "Backend", artifacts["backend_coverage"].get("files", []))

    issue_mutation_rows(rows, "Survived Mutation", "Frontend", artifacts["frontend_mutation"].get("details", []), {"Survived"})
    issue_mutation_rows(rows, "Survived Mutation", "Backend", artifacts["backend_mutation"].get("details", []), {"Survived"})
    issue_mutation_rows(rows, "No Coverage Mutation", "Frontend", artifacts["frontend_mutation"].get("details", []), {"No Coverage"})
    issue_mutation_rows(rows, "No Coverage Mutation", "Backend", artifacts["backend_mutation"].get("details", []), {"No Coverage"})

    rows.append([
        "未実施テスト",
        "E2E未導入",
        1,
        "package.json / frontend/package.json",
        "Playwright / Cypress等のE2E実行scriptは確認できない。",
    ])
    rows.append([
        "未実施テスト",
        "Visual Regression未導入",
        1,
        "package.json / frontend/package.json",
        "画像比較、Percy、Chromatic等のVisual Regression実行scriptは確認できない。",
    ])

    integration_summary = artifacts["backend_integration"].get("summary", {})
    rows.append([
        "Integration Test環境依存",
        "Backend integration tests",
        integration_summary.get("skipped", 0),
        "test-results/backend/integration/result.json",
        (
            f"status={integration_summary.get('status', 'NOT_RUN')}; "
            "RUN_BACKEND_INTEGRATION_TESTS=1 and live DB settings are required for execution."
        ),
    ])
    mutation_modes = [
        f"Frontend={artifacts['frontend_mutation']['summary'].get('execution_mode', '')}",
        f"Backend={artifacts['backend_mutation']['summary'].get('execution_mode', '')}",
    ]
    rows.append([
        "その他Codexが確認した残課題",
        "Mutation Testing本体",
        0 if REPORT_MODE == "full" else 1,
        "package.json",
        "test:report:all does not rerun mutation; " + ", ".join(mutation_modes),
    ])

    return rows


def issue_test_rows(rows, category, target, test_rows, statuses):
    matched = matching_test_rows(test_rows, statuses)
    if not matched:
        rows.append([category, target, 0, f"{target} unit result JSON", "該当なし"])
        return

    for row in matched:
        rows.append(
            [
                category,
                target,
                1,
                row.get("file", ""),
                f"{row.get('status', '')}: {row.get('name', '')}\n{row.get('message', '')}",
            ]
        )


def matching_test_rows(test_rows, statuses):
    normalized_statuses = {status.lower() for status in statuses}
    return [
        row
        for row in test_rows
        if str(row.get("status", "")).lower() in normalized_statuses
    ]


def issue_coverage_rows(rows, target, file_rows):
    uncovered_files = [row for row in file_rows if row.get("uncovered")]
    if not uncovered_files:
        rows.append(["Coverage不足", target, 0, f"{target} coverage JSON", "該当なし"])
        return

    for row in uncovered_files:
        rows.append(
            [
                "Coverage不足",
                target,
                1,
                row.get("file", ""),
                (
                    f"Statements={row.get('statements')}, Branches={row.get('branches')}, "
                    f"Functions={row.get('functions')}, Lines={row.get('lines')}, "
                    f"未Coverage行={row.get('uncovered')}"
                ),
            ]
        )


def issue_mutation_rows(rows, category, target, mutation_rows, statuses):
    matched = [
        row
        for row in mutation_rows
        if str(row.get("status", "")) in statuses
    ]
    if not matched:
        rows.append([category, target, 0, f"{target} mutation JSON", "該当なし"])
        return

    for row in matched:
        rows.append(
            [
                category,
                target,
                1,
                f"{row.get('file', '')}:{row.get('line', '')}",
                f"{row.get('mutator', '')}\n{row.get('replacement', '')}\n{row.get('memo', '')}",
            ]
        )


def write_execution_summary_json(artifacts):
    output_path = ROOT / "test-results" / "execution_summary.json"
    summary_copy_path = ROOT / "test-results" / "summary" / "execution_summary.json"
    payload = {
        "generated_at": RUN_ISO,
        "report_mode": REPORT_MODE,
        "outputs": {
            "frontend_unit": output_record(
                "Frontend normal test result",
                "npm run test:report:frontend",
                artifacts["frontend_unit"],
                latest_saved=True,
            ),
            "backend_unit": output_record(
                "Backend normal test result",
                "npm run test:report:backend",
                artifacts["backend_unit"],
                latest_saved=True,
            ),
            "frontend_coverage": output_record(
                "Frontend coverage result",
                "npm run test:coverage:frontend",
                artifacts["frontend_coverage"],
                latest_saved=True,
            ),
            "backend_coverage": output_record(
                "Backend coverage result",
                "npm run test:coverage:backend",
                artifacts["backend_coverage"],
                latest_saved=True,
            ),
            "frontend_mutation": output_record(
                "Frontend mutation testing result",
                "npm run test:mutation:frontend",
                artifacts["frontend_mutation"],
                latest_saved=(
                    artifacts["frontend_mutation"]["summary"].get("execution_mode")
                    in {"current_run", "standalone_run", "previous_result_reused", "previous_result"}
                    and bool(artifacts["frontend_mutation"]["summary"].get("source_json"))
                ),
            ),
            "backend_mutation": output_record(
                "Backend mutation testing result",
                "npm run test:mutation:backend",
                artifacts["backend_mutation"],
                latest_saved=(
                    artifacts["backend_mutation"]["summary"].get("execution_mode")
                    in {"current_run", "standalone_run", "previous_result_reused", "previous_result"}
                    and bool(artifacts["backend_mutation"]["summary"].get("source_json"))
                ),
            ),
            "backend_integration": output_record(
                "Backend integration test result",
                "npm run test:report:integration",
                artifacts["backend_integration"],
                latest_saved=artifacts["backend_integration"]["summary"].get("status") != "NOT_RUN",
            ),
        },
    }
    write_json_file(output_path, payload)
    write_json_file(summary_copy_path, payload)
    return output_path


def output_record(name, command, artifact, latest_saved):
    return {
        "name": name,
        "command": command,
        "latest_saved": latest_saved,
        "json": to_bundle_path(artifact.get("json")),
        "html": to_bundle_path(artifact.get("html")),
        "excel": to_bundle_path(artifact.get("excel")),
        "history": to_bundle_path(artifact.get("history")),
        "summary": bundle_summary(artifact.get("summary", {})),
    }


def to_bundle_path(value):
    if isinstance(value, list):
        return [to_bundle_path(item) for item in value]
    if not value:
        return None
    return relative_path(value)


def bundle_summary(summary):
    value = to_serializable(summary)
    if isinstance(value, dict) and value.get("source_json"):
        value["source_json"] = to_bundle_path(value["source_json"])
    return value


def aggregate_root_results(artifacts):
    bundle_dir = ROOT / "test-results"
    ensure_dir(bundle_dir)
    copied = []

    copy_dir_if_exists(ROOT / "test-results" / "frontend" / "unit", bundle_dir / "frontend" / "unit", copied)
    copy_dir_if_exists(ROOT / "test-results" / "frontend" / "coverage", bundle_dir / "frontend" / "coverage", copied)
    copy_dir_if_exists(ROOT / "test-results" / "frontend" / "mutation", bundle_dir / "frontend" / "mutation", copied)
    copy_dir_if_exists(ROOT / "test-results" / "backend" / "unit", bundle_dir / "backend" / "unit", copied)
    copy_dir_if_exists(ROOT / "test-results" / "backend" / "coverage", bundle_dir / "backend" / "coverage", copied)
    copy_dir_if_exists(ROOT / "test-results" / "backend" / "mutation", bundle_dir / "backend" / "mutation", copied)

    specification = organize_specification_bundle()
    readme_path = write_bundle_readme(bundle_dir, artifacts, specification)
    return {
        "folder": bundle_dir,
        "copied": copied,
        "specification": specification,
        "readme": readme_path,
    }


def organize_specification_bundle():
    spec_dir = ROOT / "test-results" / "specification"
    reset_dir(spec_dir)

    report_dir = spec_dir / "report"
    split_dir = spec_dir / "split"
    master_dir = spec_dir / "master"
    metadata_dir = spec_dir / "metadata"
    ensure_dir(report_dir)
    ensure_dir(split_dir)
    ensure_dir(master_dir)
    ensure_dir(metadata_dir)

    summary_dir = ROOT / "test-results" / "summary"
    for source in sorted(summary_dir.glob("spec_test_coverage*.xlsx")):
        copy_file(source, report_dir / source.name)
    spec_json = summary_dir / "spec_test_coverage.json"
    if spec_json.exists():
        copy_file(spec_json, report_dir / "spec_test_coverage.json")

    data = read_json(spec_json) if spec_json.exists() else {}
    coverage = data.get("coverage", [])
    test_mapping = data.get("test_mapping", [])
    untested_specs = data.get("untested_specs") or [row for row in coverage if row.get("verdict") == "未テスト"]
    partial_specs = data.get("partial_specs") or [row for row in coverage if row.get("verdict") == "一部不足"]

    split_files = {
        "spec_summary": split_dir / "spec_summary.json",
        "spec_coverage": split_dir / "spec_coverage.json",
        "spec_test_mapping": split_dir / "spec_test_mapping.json",
        "untested_specs": split_dir / "untested_specs.json",
        "partial_specs": split_dir / "partial_specs.json",
        "gaps": split_dir / "gaps.json",
        "unregistered_tests": split_dir / "unregistered_tests.json",
        "unassigned_tests": split_dir / "unassigned_tests.json",
        "out_of_scope_tests": split_dir / "out_of_scope_tests.json",
    }
    write_json_file(split_files["spec_summary"], data.get("summary", {}))
    write_json_file(split_files["spec_coverage"], coverage)
    write_json_file(split_files["spec_test_mapping"], test_mapping)
    write_json_file(split_files["untested_specs"], untested_specs)
    write_json_file(split_files["partial_specs"], partial_specs)
    write_json_file(split_files["gaps"], data.get("gaps", []))
    write_json_file(split_files["unregistered_tests"], data.get("unregistered_tests", []))
    write_json_file(split_files["unassigned_tests"], data.get("unassigned_tests", []))
    write_json_file(split_files["out_of_scope_tests"], data.get("out_of_scope_tests", []))

    copy_file_if_exists(ROOT / "docs" / "test_specifications.json", master_dir / "test_specifications.json")
    copy_file_if_exists(ROOT / "docs" / "spec_test_traceability.md", spec_dir / "spec_test_traceability.md")
    copy_dir_if_exists(ROOT / "frontend" / "tests" / "metadata", metadata_dir / "frontend", [])
    copy_dir_if_exists(ROOT / "backend" / "tests" / "metadata", metadata_dir / "backend", [])

    return {
        "folder": path_or_none(spec_dir),
        "report_json": path_or_none(report_dir / "spec_test_coverage.json"),
        "report_excel": path_or_none(report_dir / "spec_test_coverage.xlsx"),
        "split_files": split_files,
        "metadata": path_or_none(metadata_dir),
        "master": path_or_none(master_dir / "test_specifications.json"),
        "summary": data.get("summary", {}),
    }


def write_bundle_readme(bundle_dir, artifacts, specification):
    path = bundle_dir / "README.md"
    rows = [
        "# Test Results Bundle",
        "",
        f"Generated: {RUN_ISO}",
        f"Report mode: {REPORT_MODE}",
        "",
        "This folder is the consolidated bundle for unit, integration, coverage, mutation, and specification traceability results.",
        "",
        "## Main files",
        "",
        "- summary/test_summary.xlsx",
        "- summary/test_artifacts.json",
        "- execution_summary.json",
        "- frontend/unit, frontend/coverage, frontend/mutation",
        "- backend/unit, backend/coverage, backend/mutation, backend/integration",
        "- specification/report and specification/split",
        "",
        "## Mutation freshness",
        "",
        f"- Frontend: {artifacts['frontend_mutation']['summary'].get('execution_mode', '')} / {artifacts['frontend_mutation']['summary'].get('execution_status', '')}",
        f"- Backend: {artifacts['backend_mutation']['summary'].get('execution_mode', '')} / {artifacts['backend_mutation']['summary'].get('execution_status', '')}",
        "",
        "## Specification split files",
        "",
    ]
    for name, split_path in specification.get("split_files", {}).items():
        rows.append(f"- {name}: {relative_path(split_path)}")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def copy_dir_if_exists(source, target, copied):
    if not source.exists():
        return
    if source.resolve() == target.resolve():
        return
    reset_dir(target)
    copy_tree_contents(source, target)
    copied.append({"source": relative_path(source), "target": relative_path(target)})


def copy_file_if_exists(source, target):
    if source.exists():
        copy_file(source, target)


def write_artifact_manifest(artifacts):
    manifest_path = ROOT / "test-results" / "summary" / "test_artifacts.json"
    ensure_dir(manifest_path.parent)
    serializable = manifest_view(artifacts)
    serializable["generated_at"] = RUN_ISO
    write_json_file(manifest_path, serializable)


def write_json_file(path, value):
    ensure_dir(path.parent)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def manifest_view(artifacts):
    manifest = {}
    for key, value in artifacts.items():
        if not isinstance(value, dict):
            manifest[key] = to_serializable(value)
            continue

        manifest[key] = {
            "json": to_serializable(value.get("json")),
            "html": to_serializable(value.get("html")),
            "excel": to_serializable(value.get("excel")),
            "history": to_serializable(value.get("history")),
            "screen_excels": to_serializable(value.get("screen_excels", [])),
            "summary": to_serializable(value.get("summary", {})),
        }
        if "rows" in value:
            manifest[key]["row_count"] = max(len(value.get("rows", [])) - 1, 0)
        if "files" in value:
            manifest[key]["file_count"] = len(value.get("files", []))
        if "details" in value:
            manifest[key]["detail_count"] = len(value.get("details", []))
        for optional_key in ("folder", "copied", "specification", "readme", "execution"):
            if optional_key in value:
                manifest[key][optional_key] = to_serializable(value.get(optional_key))
    return manifest


def parse_test_summary(path, target):
    if not path.exists():
        return {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "status": "NOT_RUN"}

    data = read_json(path)
    if target == "frontend":
        skipped = int(data.get("numPendingTests", 0) or 0) + int(data.get("numTodoTests", 0) or 0)
        return {
            "total": int(data.get("numTotalTests", 0) or 0),
            "passed": int(data.get("numPassedTests", 0) or 0),
            "failed": int(data.get("numFailedTests", 0) or 0),
            "skipped": skipped,
            "status": "PASS" if data.get("success") else "FAIL",
        }

    summary = data.get("summary") or {}
    failed = int(summary.get("failed", 0) or 0) + int(summary.get("error", 0) or 0)
    return {
        "total": int(summary.get("total", summary.get("collected", 0)) or 0),
        "passed": int(summary.get("passed", 0) or 0),
        "failed": failed,
        "skipped": int(summary.get("skipped", 0) or 0),
        "status": "PASS" if failed == 0 and int(data.get("exitcode", 0) or 0) == 0 else "FAIL",
    }


def parse_test_rows(path, target):
    if not path.exists():
        return []

    data = read_json(path)
    rows = []
    if target == "frontend":
        for file_result in data.get("testResults", []):
            file_name = relative_path(file_result.get("name", ""))
            for test in file_result.get("assertionResults", []):
                rows.append(
                    {
                        "status": test.get("status", ""),
                        "name": test.get("fullName") or test.get("title", ""),
                        "file": file_name,
                        "duration": test.get("duration", ""),
                        "message": "\n".join(test.get("failureMessages") or []),
                    }
                )
        return rows

    for test in data.get("tests", []):
        rows.append(
            {
                "status": test.get("outcome", ""),
                "name": test.get("nodeid", ""),
                "file": relative_path(str(test.get("nodeid", "")).split("::", 1)[0]),
                "duration": test.get("duration", ""),
                "message": backend_failure_message(test),
            }
        )
    return rows


def latest_screen_excels(base_dir):
    files = [
        path
        for path in base_dir.glob("*.xlsx")
        if path.is_file() and extract_timestamp(path.name) is not None
    ]
    if not files:
        return []

    latest_timestamp = max(extract_timestamp(path.name) for path in files)
    return sorted(path for path in files if extract_timestamp(path.name) == latest_timestamp)


def combine_screen_excels(paths, output_path):
    rows = [TEST_RESULT_HEADERS]
    for path in paths:
        try:
            workbook = load_workbook(path, read_only=True, data_only=True)
            sheet = workbook.active
            for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                values = list(row)
                if not any(value not in (None, "") for value in values):
                    continue
                if index == 1 and normalize_row(values) == normalize_row(TEST_RESULT_HEADERS):
                    continue
                rows.append(values[: len(TEST_RESULT_HEADERS)])
        except Exception as exc:
            rows.append(["", "", path.stem, "Excel読込失敗", "", "", str(exc), "NG", RUN_ISO])

    ensure_dir(output_path.parent)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "TestResult"
    append_rows(sheet, rows)
    finish_workbook(workbook, "Combined Test Result")
    workbook.save(output_path)
    return rows


def write_test_result_excel(path, title, test_rows, summary):
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    append_rows(
        summary_sheet,
        [
            ["Item", "Value"],
            ["Title", title],
            ["Status", summary["status"]],
            ["Total", summary["total"]],
            ["PASS", summary["passed"]],
            ["FAIL", summary["failed"]],
            ["SKIP", summary["skipped"]],
            ["Generated", RUN_ISO],
        ],
    )

    detail_sheet = workbook.create_sheet("Detail")
    append_rows(detail_sheet, [["Status", "Test", "File", "Duration", "Message"]])
    for row in test_rows:
        detail_sheet.append(
            [
                row.get("status", ""),
                row.get("name", ""),
                row.get("file", ""),
                row.get("duration", ""),
                row.get("message", ""),
            ]
        )

    finish_workbook(workbook, title)
    ensure_dir(path.parent)
    workbook.save(path)


def write_test_html(path, title, summary, rows):
    ensure_dir(path.parent)
    body_rows = []
    for row in rows:
        status = row.get("status", "")
        body_rows.append(
            "<tr>"
            f"<td>{escape(status)}</td>"
            f"<td>{escape(row.get('name', ''))}</td>"
            f"<td>{escape(row.get('file', ''))}</td>"
            f"<td>{escape(row.get('duration', ''))}</td>"
            f"<td><pre>{escape(row.get('message', ''))}</pre></td>"
            "</tr>"
        )

    path.write_text(
        "\n".join(
            [
                "<!doctype html>",
                "<meta charset=\"utf-8\">",
                f"<title>{escape(title)}</title>",
                "<style>body{font-family:system-ui,sans-serif;margin:24px;color:#1f2937}"
                "table{border-collapse:collapse;width:100%;font-size:13px}"
                "th,td{border:1px solid #d1d5db;padding:6px;vertical-align:top}"
                "th{background:#f3f4f6;text-align:left}pre{white-space:pre-wrap;margin:0}</style>",
                f"<h1>{escape(title)}</h1>",
                f"<p>Generated: {escape(RUN_ISO)}</p>",
                "<table><tbody>",
                f"<tr><th>Total</th><td>{summary['total']}</td><th>PASS</th><td>{summary['passed']}</td>"
                f"<th>FAIL</th><td>{summary['failed']}</td><th>SKIP</th><td>{summary['skipped']}</td></tr>",
                "</tbody></table>",
                "<h2>Details</h2>",
                "<table><thead><tr><th>Status</th><th>Test</th><th>File</th><th>Duration</th><th>Message</th></tr></thead><tbody>",
                "\n".join(body_rows),
                "</tbody></table>",
            ]
        ),
        encoding="utf-8",
    )


def write_mutation_html(path, title, mutation_data):
    ensure_dir(path.parent)
    summary = mutation_data["summary"]
    detail_rows = []
    for row in mutation_data["details"]:
        detail_rows.append(
            "<tr>"
            f"<td>{escape(row.get('file', ''))}</td>"
            f"<td>{escape(row.get('line', ''))}</td>"
            f"<td>{escape(row.get('mutator', ''))}</td>"
            f"<td>{escape(row.get('status', ''))}</td>"
            f"<td><pre>{escape(row.get('memo', ''))}</pre></td>"
            "</tr>"
        )

    path.write_text(
        "\n".join(
            [
                "<!doctype html>",
                "<meta charset=\"utf-8\">",
                f"<title>{escape(title)}</title>",
                "<style>body{font-family:system-ui,sans-serif;margin:24px;color:#1f2937}"
                "table{border-collapse:collapse;width:100%;font-size:13px}"
                "th,td{border:1px solid #d1d5db;padding:6px;vertical-align:top}"
                "th{background:#f3f4f6;text-align:left}pre{white-space:pre-wrap;margin:0}</style>",
                f"<h1>{escape(title)}</h1>",
                f"<p>Generated: {escape(RUN_ISO)}</p>",
                "<table><tbody>",
                f"<tr><th>Total Mutants</th><td>{summary['total']}</td><th>Killed</th><td>{summary['killed']}</td>"
                f"<th>Survived</th><td>{summary['survived']}</td><th>Mutation Score</th><td>{summary['score']}</td></tr>",
                "</tbody></table>",
                "<h2>Survived Details</h2>",
                "<table><thead><tr><th>File</th><th>Line</th><th>Mutator</th><th>Status</th><th>Memo</th></tr></thead><tbody>",
                "\n".join(detail_rows),
                "</tbody></table>",
            ]
        ),
        encoding="utf-8",
    )


def frontend_uncovered_lines(file_cov):
    uncovered = set()
    statement_map = file_cov.get("statementMap") or {}
    statement_counts = file_cov.get("s") or {}
    for statement_id, count in statement_counts.items():
        if count != 0:
            continue
        location = statement_map.get(statement_id) or {}
        start = (location.get("start") or {}).get("line")
        end = (location.get("end") or {}).get("line", start)
        if not isinstance(start, int):
            continue
        end = end if isinstance(end, int) else start
        uncovered.update(range(start, min(end, start + 200) + 1))
    return sorted(uncovered)


def source_snippet(source, location):
    if not source or not location:
        return ""
    lines = source.splitlines()
    start = (location.get("start") or {}).get("line")
    end = (location.get("end") or {}).get("line", start)
    if not isinstance(start, int) or start < 1:
        return ""
    end = end if isinstance(end, int) else start
    snippet = lines[start - 1 : min(end, start + 4, len(lines))]
    return "\n".join(snippet)


def backend_failure_message(test):
    for key in ("call", "setup", "teardown"):
        section = test.get(key) or {}
        if section.get("longrepr"):
            return str(section.get("longrepr"))
    return ""


def normalize_status(status):
    value = str(status or "")
    normalized = value.replace("_", " ").replace("-", " ").lower()
    mapping = {
        "killed": "Killed",
        "survived": "Survived",
        "timeout": "Timeout",
        "no coverage": "No Coverage",
        "ignored": "Ignored",
    }
    return mapping.get(normalized, value or "Unknown")


def pct(container, key):
    value = (container.get(key) or {}).get("pct") if isinstance(container, dict) else None
    return percent(value)


def percent(value):
    if value is None:
        return "N/A"
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return value


def format_line_ranges(lines):
    values = sorted({int(line) for line in lines if isinstance(line, int) or str(line).isdigit()})
    if not values:
        return ""

    ranges = []
    start = values[0]
    previous = values[0]
    for value in values[1:]:
        if value == previous + 1:
            previous = value
            continue
        ranges.append(f"{start}-{previous}" if start != previous else str(start))
        start = previous = value
    ranges.append(f"{start}-{previous}" if start != previous else str(start))
    return ", ".join(ranges)


def finish_workbook(workbook, _title):
    header_fill = PatternFill("solid", fgColor="E5E7EB")
    header_font = Font(bold=True)
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        if sheet.max_row >= 1 and sheet.max_column >= 1:
            sheet.auto_filter.ref = sheet.dimensions

        for row in sheet.iter_rows():
            if is_header_row(row):
                for cell in row:
                    cell.font = header_font
                    cell.fill = header_fill

        for row in sheet.iter_rows():
            apply_status_fill(row)
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        for column_cells in sheet.columns:
            column_letter = get_column_letter(column_cells[0].column)
            width = max(len(str(cell.value or "")) for cell in column_cells[:100])
            sheet.column_dimensions[column_letter].width = min(max(width + 2, 12), 60)


def style_workbook_file(path):
    workbook = load_workbook(path)
    finish_workbook(workbook, path.stem)
    workbook.save(path)


def is_header_row(row):
    first_value = str(row[0].value or "")
    values = {str(cell.value or "") for cell in row}
    if row[0].row == 1:
        return True
    return bool(
        {
            "テストID",
            "ファイル名",
            "対象ファイル",
            "項目",
            "分類",
        }
        & values
    ) or first_value == "Summary"


def apply_status_fill(row):
    fill = None
    for cell in row:
        value = str(cell.value or "").strip()
        if value in STATUS_FILL_COLORS:
            fill = PatternFill("solid", fgColor=STATUS_FILL_COLORS[value])
            break

    if fill is None:
        return

    for cell in row:
        cell.fill = fill


def append_rows(sheet, rows):
    for row in rows:
        sheet.append(row)


def extract_timestamp(file_name):
    match = re.search(r"_(\d{8}_\d{6})\.xlsx$", file_name)
    return match.group(1) if match else None


def normalize_row(row):
    return [str(value or "").strip() for value in row]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def copy_file(source, target):
    ensure_dir(target.parent)
    if source.resolve() == target.resolve():
        return
    shutil.copy2(source, target)


def copy_tree_contents(source, target, ignore_names=None):
    if ignore_names is None:
        ignore_names = set()
    ensure_dir(target)
    for child in source.iterdir():
        if child.name in ignore_names:
            continue
        destination = target / child.name
        if child.is_dir():
            if destination.exists():
                safe_rmtree(destination)
            shutil.copytree(child, destination)
        else:
            copy_file(child, destination)


def reset_dir(path):
    if path.exists():
        safe_rmtree(path)
    ensure_dir(path)


def safe_rmtree(path):
    resolved = path.resolve()
    if ROOT.resolve() not in [resolved, *resolved.parents]:
        raise RuntimeError(f"Refusing to remove outside workspace: {path}")
    shutil.rmtree(path)


def ensure_dir(path):
    path.mkdir(parents=True, exist_ok=True)


def relative_path(value):
    if not value:
        return ""
    path = Path(str(value))
    try:
        return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except Exception:
        return str(value).replace("\\", "/")


def file_timestamp(path):
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        return ""


def path_or_none(path):
    return path if path.exists() else None


def stringify_paths(value):
    if isinstance(value, list):
        return "\n".join(relative_path(path) for path in value if path)
    if value:
        return relative_path(value)
    return ""


def to_serializable(value):
    if isinstance(value, Path):
        return relative_path(value)
    if isinstance(value, dict):
        return {key: to_serializable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_serializable(item) for item in value]
    return value


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def escape(value):
    return html.escape(str(value or ""))


def write_step_execution(status, exit_code, error=""):
    output_path = ROOT / "test-results" / "summary" / "steps" / "artifacts.json"
    payload = {
        "step": "artifacts",
        "executed_at": datetime.now().isoformat(),
        "status": status,
        "exit_code": exit_code,
        "result_path": "test-results/summary/test_artifacts.json",
    }
    if error:
        payload["error"] = error
    write_json_file(output_path, payload)


if __name__ == "__main__":
    try:
        main()
        write_step_execution("PASS", 0)
    except Exception as exc:
        write_step_execution("FAIL", 1, str(exc))
        raise
