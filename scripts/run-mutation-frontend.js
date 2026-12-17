const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const { buildFrontendManifest, buildInputFingerprint } = require("./mutation-freshness");

const rootDir = path.resolve(__dirname, "..");
const outputDir = path.join(rootDir, "test-results", "frontend", "mutation", "raw");
const mutationJsonPath = path.join(outputDir, "mutation.json");
const executionPath = path.join(outputDir, "execution.json");
const stepExecutionPath = path.join(rootDir, "test-results", "summary", "steps", "frontend_mutation.json");
const startedAt = new Date();
const inputFingerprint = buildInputFingerprint(rootDir, buildFrontendManifest(rootDir));

fs.mkdirSync(outputDir, { recursive: true });

const args = ["--prefix", "frontend", "run", "test:mutation"];
const result = spawnSync("npm", args, {
  cwd: rootDir,
  stdio: "inherit",
  shell: process.platform === "win32",
});

const finishedAt = new Date();
const exitCode = result.error ? 1 : result.status || 0;
const execution = {
  step: "frontend_mutation",
  command: `npm ${args.join(" ")}`,
  cwd: rootDir,
  started_at: startedAt.toISOString(),
  finished_at: finishedAt.toISOString(),
  executed_at: finishedAt.toISOString(),
  exit_code: exitCode,
  status: exitCode === 0 ? "PASS" : "FAIL",
  execution_mode: "standalone_run",
  mutation_executed: true,
  mutation_json: path.relative(rootDir, mutationJsonPath).replace(/\\/g, "/"),
  result_path: path.relative(rootDir, mutationJsonPath).replace(/\\/g, "/"),
  mutation_json_exists: fs.existsSync(mutationJsonPath),
  input_fingerprint: inputFingerprint,
};

if (result.error) {
  execution.error = result.error.message;
  console.error(result.error.message);
}

fs.writeFileSync(executionPath, `${JSON.stringify(execution, null, 2)}\n`, "utf8");
fs.mkdirSync(path.dirname(stepExecutionPath), { recursive: true });
fs.writeFileSync(stepExecutionPath, `${JSON.stringify(execution, null, 2)}\n`, "utf8");
process.exit(exitCode);
