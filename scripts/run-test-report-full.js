const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const {
  createReuseExecution,
  evaluateBackendFreshness,
  evaluateFrontendFreshness,
} = require("./mutation-freshness");

const rootDir = path.resolve(__dirname, "..");
const stepsDir = path.join(rootDir, "test-results", "summary", "steps");
const executionPath = path.join(stepsDir, "full.json");
const npmCommand = "npm";
const forceAllMutation = process.argv.includes("--force-mutation") || process.env.FORCE_MUTATION === "1";
const forceFrontendMutation = forceAllMutation || process.env.FRONTEND_MUTATION_FORCE === "1";
const forceBackendMutation = forceAllMutation || process.env.BACKEND_MUTATION_FORCE === "1";

const steps = [
  {
    step: "base",
    name: "Base tests",
    args: ["run", "test:report:base"],
    resultPath: "test-results/summary/steps/base.json",
  },
  {
    step: "integration",
    name: "Integration tests",
    args: ["run", "test:report:integration"],
    resultPath: "test-results/backend/integration/execution.json",
  },
  {
    step: "frontend_mutation",
    name: "Frontend Mutation",
    args: ["run", "test:mutation:frontend"],
    mutationTarget: "frontend",
    resultPath: "test-results/frontend/mutation/raw/execution.json",
  },
  {
    step: "backend_mutation",
    name: "Backend Mutation",
    args: ["run", "test:mutation:backend"],
    mutationTarget: "backend",
    env: forceAllMutation ? { BACKEND_MUTATION_FORCE: "1" } : {},
    resultPath: "test-results/backend/mutation/raw/execution.json",
  },
  {
    step: "artifacts",
    name: "Artifacts",
    args: ["run", "test:artifacts"],
    env: { TEST_REPORT_MODE: "full" },
    resultPath: "test-results/summary/test_artifacts.json",
  },
];

const startedAt = new Date();
const stepResults = [];
let exitCode = 0;

for (const [index, step] of steps.entries()) {
  const label = `[${index + 1}/${steps.length}] ${step.name}`;
  const stepStartedAt = new Date();
  console.log(`\n${label} started`);

  if (step.mutationTarget) {
    const decision = freshnessDecision(step.mutationTarget);
    if (decision.reusable) {
      const stepFinishedAt = new Date();
      const reuseExecution = createReuseExecution(step.mutationTarget, decision, stepStartedAt, stepFinishedAt);
      const stepExecutionPath = path.join(stepsDir, `${step.step}.json`);
      writeJson(stepExecutionPath, reuseExecution);
      stepResults.push({
        step: step.step,
        name: step.name,
        command: reuseExecution.command,
        started_at: reuseExecution.started_at,
        finished_at: reuseExecution.finished_at,
        executed_at: reuseExecution.executed_at,
        reused_at: reuseExecution.reused_at,
        status: "PASS",
        exit_code: 0,
        result_path: step.resultPath,
        execution_mode: "previous_result_reused",
        result_mode: "previous_result_reused",
        mutation_executed: false,
        reuse_reason: reuseExecution.reuse_reason,
      });

      console.log("Latest valid result found.");
      console.log("Mutation execution skipped.");
      console.log("Result mode: previous_result_reused");
      console.log(`Executed at: ${decision.executed_at}`);
      if (decision.warnings.length > 0) {
        console.log(`Freshness warning: ${decision.warnings.join("; ")}`);
      }
      console.log(`${label} completed (reused previous result)`);
      continue;
    }

    console.log("Mutation re-execution required.");
    for (const reason of decision.reasons) {
      console.log(`- ${reason}`);
    }
  }

  console.log(`${label}: npm ${step.args.join(" ")}`);

  const result = spawnSync(npmCommand, step.args, {
    cwd: rootDir,
    stdio: "inherit",
    shell: process.platform === "win32",
    env: { ...process.env, ...(step.env || {}) },
  });

  const stepFinishedAt = new Date();
  const stepExitCode = result.error ? 1 : result.status || 0;
  if (result.error) {
    console.error(result.error.message);
  }

  const reportedStatus = readReportedStatus(path.join(rootDir, step.resultPath));
  const status = stepExitCode === 0 ? reportedStatus || "PASS" : "FAIL";
  stepResults.push({
    step: step.step,
    name: step.name,
    command: `npm ${step.args.join(" ")}`,
    started_at: stepStartedAt.toISOString(),
    finished_at: stepFinishedAt.toISOString(),
    executed_at: stepFinishedAt.toISOString(),
    status,
    exit_code: stepExitCode,
    result_path: step.resultPath,
    error: result.error ? result.error.message : "",
  });

  console.log(`${label} ${status === "FAIL" ? "failed" : "completed"} (status=${status}, exit_code=${stepExitCode})`);

  if (stepExitCode !== 0 && exitCode === 0) {
    exitCode = stepExitCode;
  }
}

const finishedAt = new Date();
writeJson(executionPath, {
  step: "full",
  started_at: startedAt.toISOString(),
  finished_at: finishedAt.toISOString(),
  executed_at: finishedAt.toISOString(),
  status: exitCode === 0 ? "PASS" : "FAIL",
  exit_code: exitCode,
  result_path: relativePath(executionPath),
  execution_mode: "sequential",
  parallel_execution: false,
  steps: stepResults,
});

process.exit(exitCode);

function freshnessDecision(target) {
  if (target === "frontend") {
    return evaluateFrontendFreshness(rootDir, { force: forceFrontendMutation });
  }
  return evaluateBackendFreshness(rootDir, { force: forceBackendMutation });
}

function writeJson(filePath, value) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, `${JSON.stringify(value, null, 2)}\n`, "utf8");
}

function readReportedStatus(filePath) {
  if (!fs.existsSync(filePath)) {
    return "";
  }
  try {
    const value = JSON.parse(fs.readFileSync(filePath, "utf8"));
    const status = String(value.status || "").toUpperCase();
    if (["PASS", "FAIL", "SKIP", "NOT_RUN"].includes(status)) {
      return status;
    }
  } catch (_error) {
    return "";
  }
  return "";
}

function relativePath(filePath) {
  return path.relative(rootDir, filePath).replace(/\\/g, "/");
}
