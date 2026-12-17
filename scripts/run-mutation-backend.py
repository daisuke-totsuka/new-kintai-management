import json
import os
import hashlib
import shlex
import subprocess
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "test-results" / "backend" / "mutation" / "raw"
PROGRESS_PATH = OUTPUT_DIR / "progress.json"
STEP_EXECUTION_PATH = ROOT / "test-results" / "summary" / "steps" / "backend_mutation.json"
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

CONFIGS = [
    ("auth_service_final", ROOT / "backend" / "cosmic-ray-auth-service.toml"),
    ("work_time_calculation_service_final", ROOT / "backend" / "cosmic-ray-work-time-calculation-service.toml"),
    ("midnight_work_service_final", ROOT / "backend" / "cosmic-ray-midnight-work-service.toml"),
    ("attendance_validation_service_final", ROOT / "backend" / "cosmic-ray-attendance-validation-service.toml"),
]


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now()
    progress = load_progress(started_at)
    results = {}
    commands = []
    had_failure = False

    for key, config_path in CONFIGS:
        if completed_in_progress(progress, key):
            result = dict(progress["targets"][key].get("result", {}))
            result["resumed_from_progress"] = True
            result.setdefault("input_fingerprint", target_input_fingerprint(config_path))
            results[key] = result
            commands.append(
                {
                    "stage": "skip_completed",
                    "config": relative_path(config_path),
                    "exit_code": 0,
                    "reason": "completed target recorded in progress.json",
                }
            )
            continue

        update_progress_target(progress, key, "running", config_path)
        result, command_records = run_config(key, config_path)
        target_status = "failed" if result.get("command_failed", False) else "completed"
        update_progress_target(progress, key, target_status, config_path, result)
        results[key] = result
        commands.extend(command_records)
        had_failure = had_failure or result.get("command_failed", False)

    finished_at = datetime.now()
    temporary_mutation_check = check_temporary_mutation_markers()
    progress["finished_at"] = finished_at.isoformat()
    progress["run_complete"] = all(
        progress.get("targets", {}).get(key, {}).get("status") == "completed"
        for key, _ in CONFIGS
    )
    progress["temporary_mutation_check"] = temporary_mutation_check
    write_json(PROGRESS_PATH, progress)
    summary = {
        "tool": "cosmic-ray",
        "generated_at": finished_at.strftime("%Y-%m-%d %H:%M:%S"),
        "score_formula": "killed / (killed + survived)",
        "progress_json": relative_path(PROGRESS_PATH),
        "input_fingerprint": aggregate_input_fingerprint(results),
        "temporary_mutation_check": temporary_mutation_check,
        "results": results,
    }
    write_json(OUTPUT_DIR / "mutation-summary.json", summary)
    write_text_summary(OUTPUT_DIR / "mutation-summary.txt", summary)

    execution = {
        "step": "backend_mutation",
        "command": "npm run test:mutation:backend",
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "executed_at": finished_at.isoformat(),
        "exit_code": 1 if had_failure else 0,
        "status": "FAIL" if had_failure else "PASS",
        "execution_mode": "standalone_run",
        "mutation_executed": True,
        "result_path": relative_path(OUTPUT_DIR / "mutation-summary.json"),
        "progress_json": relative_path(PROGRESS_PATH),
        "resumed_from_progress": bool(progress.get("resumed_from_progress", False)),
        "commands": commands,
        "summary_json": relative_path(OUTPUT_DIR / "mutation-summary.json"),
        "input_fingerprint": summary["input_fingerprint"],
        "temporary_mutation_check": temporary_mutation_check,
    }
    if not temporary_mutation_check["ok"]:
        execution["exit_code"] = 1
        execution["status"] = "FAIL"
        execution["error"] = "Temporary mutation marker remains in target source"
    write_json(OUTPUT_DIR / "execution.json", execution)
    write_json(STEP_EXECUTION_PATH, execution)
    return 1 if had_failure or not temporary_mutation_check["ok"] else 0


def load_progress(started_at):
    if os.environ.get("BACKEND_MUTATION_FORCE") == "1" or not PROGRESS_PATH.exists():
        return new_progress(started_at)

    try:
        progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return new_progress(started_at)

    if progress.get("run_complete"):
        return new_progress(started_at)

    progress["resumed_from_progress"] = True
    progress["resumed_at"] = started_at.isoformat()
    progress["resume_count"] = int(progress.get("resume_count", 0) or 0) + 1
    targets = progress.setdefault("targets", {})
    for key, config_path in CONFIGS:
        targets.setdefault(key, progress_target("pending", config_path))
    write_json(PROGRESS_PATH, progress)
    return progress


def new_progress(started_at):
    return {
        "tool": "cosmic-ray",
        "run_id": TIMESTAMP,
        "started_at": started_at.isoformat(),
        "run_complete": False,
        "resumed_from_progress": False,
        "targets": {
            key: progress_target("pending", config_path)
            for key, config_path in CONFIGS
        },
    }


def progress_target(status, config_path, result=None):
    payload = {
        "status": status,
        "config": relative_path(config_path),
        "updated_at": datetime.now().isoformat(),
    }
    if result is not None:
        payload["result"] = result
    return payload


def completed_in_progress(progress, key):
    target = progress.get("targets", {}).get(key, {})
    return target.get("status") == "completed" and bool(target.get("result"))


def update_progress_target(progress, key, status, config_path, result=None):
    targets = progress.setdefault("targets", {})
    target = targets.setdefault(key, progress_target("pending", config_path))
    target.update(
        {
            "status": status,
            "config": relative_path(config_path),
            "updated_at": datetime.now().isoformat(),
        }
    )
    if result is not None:
        target["result"] = result
    write_json(PROGRESS_PATH, progress)


def run_config(key, config_path):
    session_path = OUTPUT_DIR / f"{key}_{TIMESTAMP}.sqlite"
    jsonl_path = OUTPUT_DIR / f"{key}_{TIMESTAMP}.jsonl"
    command_records = []

    if not config_path.exists():
        return missing_config_result(key, config_path), command_records

    init_result = run_command(["cosmic-ray", "init", "--force", str(config_path), str(session_path)])
    command_records.append(command_record("init", config_path, init_result))
    if init_result.returncode != 0:
        return command_failure_result(key, config_path, session_path, jsonl_path, init_result), command_records

    exec_result = run_command(["cosmic-ray", "exec", str(config_path), str(session_path)])
    command_records.append(command_record("exec", config_path, exec_result))

    dump_result = run_command(["cosmic-ray", "dump", str(session_path)], capture=True)
    command_records.append(command_record("dump", config_path, dump_result))
    jsonl_path.write_text(dump_result.stdout or "", encoding="utf-8")

    parsed = parse_cosmic_dump(jsonl_path)
    parsed.update(
        {
            "file": module_path(config_path),
            "config": relative_path(config_path),
            "session": relative_path(session_path),
            "jsonl": relative_path(jsonl_path),
            "command_failed": exec_result.returncode != 0 or dump_result.returncode != 0,
            "input_fingerprint": target_input_fingerprint(config_path),
        }
    )
    if exec_result.returncode != 0:
        parsed["error"] = exec_result.stderr or exec_result.stdout
    elif dump_result.returncode != 0:
        parsed["error"] = dump_result.stderr or dump_result.stdout
    return parsed, command_records


def run_command(args, capture=False):
    try:
        return subprocess.run(
            args,
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
        )
    except OSError as exc:
        return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr=str(exc))


def command_record(stage, config_path, result):
    return {
        "stage": stage,
        "config": relative_path(config_path),
        "exit_code": result.returncode,
    }


def parse_cosmic_dump(jsonl_path):
    counts = {
        "killed": 0,
        "survived": 0,
        "timeout": 0,
        "incompetent": 0,
        "no_test": 0,
    }
    survived_items = []
    total = 0

    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            counts["incompetent"] += 1
            total += 1
            continue

        if isinstance(payload, list) and len(payload) >= 2:
            work_item, work_result = payload[0], payload[1] or {}
        else:
            work_item, work_result = payload, payload.get("result", {}) if isinstance(payload, dict) else {}

        total += 1
        outcome = str((work_result or {}).get("test_outcome") or "no_test").lower()
        if outcome not in counts:
            outcome = "incompetent"
        counts[outcome] += 1

        if outcome == "survived":
            survived_items.append(survived_item(work_item, work_result))

    denominator = counts["killed"] + counts["survived"]
    score = round((counts["killed"] / denominator) * 100, 2) if denominator else "N/A"
    return {
        "total": total,
        "killed": counts["killed"],
        "survived": counts["survived"],
        "timeout": counts["timeout"],
        "incompetent": counts["incompetent"],
        "no_test": counts["no_test"],
        "mutation_score": score,
        "survived_items": survived_items,
    }


def survived_item(work_item, work_result):
    work_item = work_item or {}
    work_result = work_result or {}
    return {
        "operator": value_from(work_item, "operator_name", "operator"),
        "occurrence": value_from(work_item, "occurrence"),
        "definition_name": value_from(work_item, "module_path", "module", "module_name"),
        "start_pos": normalize_position(value_from(work_item, "start_pos", "start")),
        "diff": work_result.get("diff") or [],
    }


def missing_config_result(key, config_path):
    return {
        "total": 0,
        "killed": 0,
        "survived": 0,
        "timeout": 0,
        "incompetent": 0,
        "no_test": 0,
        "mutation_score": "N/A",
        "survived_items": [],
        "config": relative_path(config_path),
        "command_failed": True,
        "error": f"Config file not found for {key}",
    }


def command_failure_result(key, config_path, session_path, jsonl_path, result):
    return {
        "total": 0,
        "killed": 0,
        "survived": 0,
        "timeout": 0,
        "incompetent": 0,
        "no_test": 0,
        "mutation_score": "N/A",
        "survived_items": [],
        "file": module_path(config_path),
        "config": relative_path(config_path),
        "session": relative_path(session_path),
        "jsonl": relative_path(jsonl_path),
        "command_failed": True,
        "input_fingerprint": target_input_fingerprint(config_path),
        "error": result.stderr or result.stdout or f"Cosmic Ray init failed for {key}",
    }


def module_path(config_path):
    for line in config_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("module-path"):
            return stripped.split("=", 1)[1].strip().strip('"')
    return ""


def test_paths(config_path):
    for line in config_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("test-command"):
            command = stripped.split("=", 1)[1].strip().strip('"')
            try:
                tokens = shlex.split(command)
            except ValueError:
                tokens = command.split()
            return [
                token.replace("\\", "/")
                for token in tokens
                if token.replace("\\", "/").startswith("backend/") and token.endswith(".py")
            ]
    return []


def target_input_fingerprint(config_path):
    source = module_path(config_path) if config_path.exists() else ""
    tests = test_paths(config_path) if config_path.exists() else []
    return {
        "generated_at": datetime.now().isoformat(),
        "source_hashes": file_hashes([source]),
        "test_hashes": file_hashes(tests),
        "config_hashes": file_hashes([relative_path(config_path)]),
    }


def aggregate_input_fingerprint(results):
    aggregate = {
        "generated_at": datetime.now().isoformat(),
        "source_hashes": {},
        "test_hashes": {},
        "config_hashes": {},
    }
    for result in results.values():
        fingerprint = result.get("input_fingerprint") or {}
        for key in ("source_hashes", "test_hashes", "config_hashes"):
            aggregate[key].update(fingerprint.get(key) or {})
    return aggregate


def file_hashes(paths):
    hashes = {}
    for path in paths:
        if not path:
            continue
        full_path = ROOT / path
        if full_path.exists():
            hashes[path.replace("\\", "/")] = hashlib.sha256(full_path.read_bytes()).hexdigest()
    return hashes


def check_temporary_mutation_markers():
    markers = ["CosmicRayTestingException"]
    issues = []
    for _, config_path in CONFIGS:
        source = module_path(config_path) if config_path.exists() else ""
        if not source:
            continue
        source_path = ROOT / source
        if not source_path.exists():
            issues.append({"file": source, "marker": "missing source", "status": "missing"})
            continue
        text = source_path.read_text(encoding="utf-8")
        for marker in markers:
            if marker in text:
                issues.append({"file": source, "marker": marker, "status": "found"})
    return {
        "ok": len(issues) == 0,
        "checked_at": datetime.now().isoformat(),
        "markers": markers,
        "issues": issues,
    }


def value_from(mapping, *keys):
    if not isinstance(mapping, dict):
        return ""
    for key in keys:
        if key in mapping:
            return mapping[key]
    return ""


def normalize_position(value):
    if isinstance(value, list):
        return value[:2] if len(value) >= 2 else [value[0], ""]
    if isinstance(value, tuple):
        return list(value[:2]) if len(value) >= 2 else [value[0], ""]
    if isinstance(value, dict):
        return [value.get("line", ""), value.get("column", "")]
    return ["", ""]


def write_text_summary(path, summary):
    lines = [
        f"tool: {summary['tool']}",
        f"generated_at: {summary['generated_at']}",
        f"score_formula: {summary['score_formula']}",
        "",
    ]
    for name, result in summary["results"].items():
        lines.extend(
            [
                f"[{name}]",
                f"file: {result.get('file', '')}",
                f"total: {result.get('total', 0)}",
                f"killed: {result.get('killed', 0)}",
                f"survived: {result.get('survived', 0)}",
                f"timeout: {result.get('timeout', 0)}",
                f"incompetent: {result.get('incompetent', 0)}",
                f"no_test: {result.get('no_test', 0)}",
                f"mutation_score: {result.get('mutation_score', 'N/A')}",
                f"command_failed: {result.get('command_failed', False)}",
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def relative_path(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except Exception:
        return str(path).replace("\\", "/")


if __name__ == "__main__":
    raise SystemExit(main())
