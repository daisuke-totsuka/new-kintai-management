const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const rootDir = path.resolve(__dirname, "..");
const outputDir = path.join(rootDir, "test-results", "backend", "integration");
const resultPath = path.join(outputDir, "result.json");
const executionPath = path.join(outputDir, "execution.json");
const stepExecutionPath = path.join(rootDir, "test-results", "summary", "steps", "integration.json");
const startedAt = new Date();

fs.mkdirSync(outputDir, { recursive: true });
fs.rmSync(resultPath, { force: true });

const args = [
  "-m",
  "pytest",
  "backend/tests",
  "-m",
  "integration",
  "--json-report",
  "--json-report-file=test-results/backend/integration/result.json",
];

const result = spawnSync("python", args, {
  cwd: rootDir,
  stdio: "inherit",
  shell: false,
});

const finishedAt = new Date();
const exitCode = result.error ? 1 : result.status || 0;
const summary = readResultSummary(resultPath);
const status = integrationStatus(exitCode, summary, fs.existsSync(resultPath));
const execution = {
  step: "integration",
  command: `python ${args.join(" ")}`,
  cwd: rootDir,
  started_at: startedAt.toISOString(),
  finished_at: finishedAt.toISOString(),
  executed_at: finishedAt.toISOString(),
  exit_code: exitCode,
  status,
  result_json: path.relative(rootDir, resultPath).replace(/\\/g, "/"),
  result_path: path.relative(rootDir, resultPath).replace(/\\/g, "/"),
  result_json_exists: fs.existsSync(resultPath),
  summary,
};

if (result.error) {
  execution.error = result.error.message;
  console.error(result.error.message);
}

fs.writeFileSync(executionPath, `${JSON.stringify(execution, null, 2)}\n`, "utf8");
fs.mkdirSync(path.dirname(stepExecutionPath), { recursive: true });
fs.writeFileSync(stepExecutionPath, `${JSON.stringify(execution, null, 2)}\n`, "utf8");
process.exit(exitCode);

function readResultSummary(filePath) {
  if (!fs.existsSync(filePath)) {
    return { total: 0, passed: 0, failed: 0, skipped: 0 };
  }

  try {
    const data = JSON.parse(fs.readFileSync(filePath, "utf8"));
    const summary = data.summary || {};
    const failed = Number(summary.failed || 0) + Number(summary.error || 0);
    return {
      total: Number(summary.total || summary.collected || 0),
      passed: Number(summary.passed || 0),
      failed,
      skipped: Number(summary.skipped || 0),
    };
  } catch (error) {
    return { total: 0, passed: 0, failed: 0, skipped: 0, error: error.message };
  }
}

function integrationStatus(exitCode, summary, resultExists) {
  if (!resultExists) {
    return exitCode === 0 ? "NOT_RUN" : "FAIL";
  }
  if (exitCode !== 0 || summary.failed > 0) {
    return "FAIL";
  }
  if (summary.total === 0) {
    return "NOT_RUN";
  }
  if (summary.skipped === summary.total && summary.passed === 0) {
    return "SKIP";
  }
  return "PASS";
}
