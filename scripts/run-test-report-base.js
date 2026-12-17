const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const rootDir = path.resolve(__dirname, "..");
const stepsDir = path.join(rootDir, "test-results", "summary", "steps");
const executionPath = path.join(stepsDir, "base.json");
const npmCommand = "npm";

const commands = [
  {
    name: "Frontend unit report",
    args: ["run", "test:report:frontend"],
    resultPath: "test-results/frontend/unit/result.json",
  },
  {
    name: "Backend unit report",
    args: ["run", "test:report:backend"],
    resultPath: "test-results/backend/unit/result.json",
  },
  {
    name: "Frontend coverage",
    args: ["run", "test:coverage:frontend"],
    resultPath: "test-results/frontend/coverage/raw/coverage-summary.json",
  },
  {
    name: "Backend coverage",
    args: ["run", "test:coverage:backend"],
    resultPath: "test-results/backend/coverage/raw/coverage.json",
  },
  {
    name: "Spec coverage report",
    args: ["run", "test:spec-report"],
    resultPath: "test-results/summary/spec_test_coverage.json",
  },
];

const startedAt = new Date();
const commandResults = [];
let exitCode = 0;

for (const command of commands) {
  const commandStartedAt = new Date();
  console.log(`\n[Base] ${command.name} started`);
  console.log(`[Base] npm ${command.args.join(" ")}`);

  const result = spawnSync(npmCommand, command.args, {
    cwd: rootDir,
    stdio: "inherit",
    shell: process.platform === "win32",
    env: process.env,
  });

  const commandFinishedAt = new Date();
  const commandExitCode = result.error ? 1 : result.status || 0;
  if (result.error) {
    console.error(result.error.message);
  }

  commandResults.push({
    name: command.name,
    command: `npm ${command.args.join(" ")}`,
    started_at: commandStartedAt.toISOString(),
    finished_at: commandFinishedAt.toISOString(),
    executed_at: commandFinishedAt.toISOString(),
    status: commandExitCode === 0 ? "PASS" : "FAIL",
    exit_code: commandExitCode,
    result_path: command.resultPath,
    error: result.error ? result.error.message : "",
  });

  console.log(
    `[Base] ${command.name} ${commandExitCode === 0 ? "completed" : "failed"} (exit_code=${commandExitCode})`,
  );

  if (commandExitCode !== 0 && exitCode === 0) {
    exitCode = commandExitCode;
  }
}

const finishedAt = new Date();
writeJson(executionPath, {
  step: "base",
  started_at: startedAt.toISOString(),
  finished_at: finishedAt.toISOString(),
  executed_at: finishedAt.toISOString(),
  status: exitCode === 0 ? "PASS" : "FAIL",
  exit_code: exitCode,
  result_path: relativePath(executionPath),
  artifact_paths: commands.map((command) => command.resultPath),
  commands: commandResults,
});

process.exit(exitCode);

function writeJson(filePath, value) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, `${JSON.stringify(value, null, 2)}\n`, "utf8");
}

function relativePath(filePath) {
  return path.relative(rootDir, filePath).replace(/\\/g, "/");
}
