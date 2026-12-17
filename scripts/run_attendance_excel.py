"""Run the attendance Excel batch with isolated outputs and current source evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from attendance_excel_batch import ROOT, SOURCE, digest, write_json

JST = timezone(timedelta(hours=9))


def snapshot(scope, frontend_config, frontend_support):
    files = {SOURCE, ROOT / "AGENTS.md", ROOT / "docs/testing_policy.md",
             ROOT / "docs/test_specifications.json"}
    files.update((ROOT / "scripts").glob("*attendance_excel*.py"))
    files.update(ROOT.glob("docs/9999_*.xlsm"))
    if scope in ("backend", "frontend", "integration"):
        files.update(ROOT / p for p in ("backend/app.py", "backend/requirements.txt", "pytest.ini", ".coveragerc",
                                        "scripts/generate-spec-test-report.py"))
        for name in ("api", "common", "config", "db", "models", "repositories", "routes", "services", "scripts", "tests"):
            files.update(p for p in (ROOT / "backend" / name).rglob("*") if p.suffix in {".py", ".json", ".sql"})
    if scope in ("frontend", "integration"):
        project = ROOT / "frontend"
        files.update((frontend_config, *frontend_support))
        for pattern in ("package*.json", "vitest.config.ts", "tsconfig.json", "next.config.*"):
            files.update(project.glob(pattern))
        for name in ("app", "components", "lib", "tests", "scripts"):
            files.update(p for p in (project / name).rglob("*") if p.suffix in {".ts", ".tsx", ".js", ".json", ".css"})
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(files) if p.is_file()}


def run(scope, output, frontend_config, frontend_support):
    path = output / f"{scope}.json"
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if scope == "backend":
        cwd = ROOT
        conditions = {"RUN_BACKEND_INTEGRATION_TESTS": "0", "COVERAGE_FILE": str(output / ".coverage"),
                      "DB_TYPE": "supabase", "SUPABASE_URL": "http://127.0.0.1:1", "CORS_ORIGINS": "http://localhost:3000"}
        env["SUPABASE_KEY"] = "unused-test-placeholder"
        command = [sys.executable, "-m", "pytest", "--noconftest", "-q", "-p", "no:cacheprovider", "--json-report",
                   f"--json-report-file={path}", "--cov=backend", "--cov-branch", "--cov-config=.coveragerc",
                   "--cov-report=term", f"--cov-report=json:{output / 'backend-coverage.json'}"]
    else:
        cwd = ROOT / "frontend"
        conditions = {"pool": "threads"}
        command = ["node", "node_modules/vitest/vitest.mjs", "run", "--no-file-parallelism", "--configLoader=native",
                   f"--config={frontend_config}", "--pool=threads", "--maxWorkers=1", "--maxConcurrency=1",
                   "--reporter=json", f"--outputFile={path}", "--coverage",
                   f"--coverage.reportsDirectory={output / (scope + '-coverage')}", "--coverage.reportOnFailure"]
        integration = "tests/components/attendance/AttendanceExcelIntegration.test.tsx"
        command += [integration] if scope == "integration" else [f"--exclude={integration}"]
    env.update(conditions)
    before = snapshot(scope, frontend_config, frontend_support)
    started = datetime.now(JST)
    if scope in ("frontend", "integration"):
        exchange = output / f"{scope}-bridge"
        exchange.mkdir()
        env["ATTENDANCE_BRIDGE_DIR"] = str(exchange)
        conditions["backend"] = "Flask test client and fake repository (file transport)"
        with (output / f"{scope}-bridge-console.log").open("w", encoding="utf-8") as log:
            bridge = subprocess.Popen([sys.executable, str(ROOT / "backend/tests/attendance_excel_integration_bridge.py"),
                                       str(exchange)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                execution = run_command(command, cwd, env, output, scope)
            finally:
                (exchange / "stop").touch()
                try:
                    bridge.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    bridge.kill()
                    bridge.wait()
                    raise RuntimeError("Integration test transport did not stop")
        if bridge.returncode:
            raise RuntimeError(f"{scope} test transport failed. See {scope}-bridge-console.log")
    else:
        execution = run_command(command, cwd, env, output, scope)
    finished = datetime.now(JST)
    assert before == snapshot(scope, frontend_config, frontend_support), f"{scope} sources changed during execution"
    write_json(output / f"{scope}-execution.json", {
        "scope": scope, "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": sha256(json.dumps(before, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest(),
        "files_sha256": before, "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"), "execution_conditions": conditions, "command": command,
        "exit_code": execution.returncode, "result_path": path.relative_to(ROOT).as_posix(),
        "result_sha256": digest(path) if path.exists() else None,
    })
    if execution.returncode not in (0, 1) or not path.exists():
        raise RuntimeError(f"{scope} execution did not produce test evidence. See {scope}-console.log")
    return execution.returncode


def run_command(command, cwd, env, output, scope):
    with (output / f"{scope}-console.log").open("w", encoding="utf-8") as log:
        return subprocess.run(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)


def run_with_report(scope, output, config, support):
    try:
        return run(scope, output, config, support)
    except (OSError, RuntimeError, subprocess.SubprocessError, AssertionError) as error:
        write_json(output / f"{scope}-infra.json", {"scope": scope, "error": str(error),
                                                  "timestamp": datetime.now(JST).isoformat(timespec="seconds")})
        return 2


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True, help="New result directory in the repository")
    cli.add_argument("--workbook", type=Path, required=True, help="A new workbook path")
    cli.add_argument("--write-tests", action="store_true")
    cli.add_argument("--management", action="store_true", help="Export the complete official registry using prior evidence")
    cli.add_argument("--frontend-config", type=Path, default=ROOT / "frontend/vitest.config.ts")
    cli.add_argument("--frontend-support", type=Path, action="append", default=[],
                     help="Additional frontend configuration dependencies to fingerprint, within the repository")
    args = cli.parse_args()
    target, output, config = args.workbook.resolve(), args.output.resolve(), args.frontend_config.resolve()
    if args.management:
        if args.write_tests or target.exists() or output.exists() or not all(p.is_relative_to(ROOT) for p in (target, output)):
            cli.error("--management uses new workspace outputs and does not generate executable tests")
        from attendance_excel_management import build_registry, output_workbook
        registry, summary = build_registry(output)
        output_workbook(target, output, registry, summary)
        return 0
    if target.exists() or output.exists() or not config.is_file():
        cli.error("Use a new output directory and workbook path, with an existing frontend configuration.")
    support = [p.resolve() for p in args.frontend_support]
    if any(not p.is_relative_to(ROOT) for p in (output, target, config, *support)) or not all(p.is_file() for p in support):
        cli.error("Use workspace paths and existing frontend support files.")
    output.mkdir(parents=True)
    command = [sys.executable, str(ROOT / "scripts/attendance_excel_batch.py"), "--conformance", "--output", str(output)]
    if args.write_tests:
        command.append("--write-tests")
    subprocess.run(command, cwd=ROOT, check=True)
    with ThreadPoolExecutor(max_workers=2) as threads:
        results = list(threads.map(lambda scope: run_with_report(scope, output, config, support), ("backend", "frontend")))
    # The component/API suite uses asynchronous Flask responses. Run it after the
    # coverage workers exit so UI waits measure the integration rather than worker contention.
    results.append(run_with_report("integration", output, config, support))
    report = subprocess.run([sys.executable, str(ROOT / "scripts/attendance_excel_conformance_report.py"),
                             "--results", str(output), "--workbook", str(target)], cwd=ROOT)
    return max(*results, report.returncode)


if __name__ == "__main__":
    sys.exit(main())
