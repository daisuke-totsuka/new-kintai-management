const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const rootDir = path.resolve(__dirname, "..");
const projectRoot = path.resolve(rootDir, "..");
const resultPath = path.join(projectRoot, "test-results", "frontend", "unit", "result.json");
const outputFile = path.relative(rootDir, resultPath).replace(/\\/g, "/");
const vitestBin = path.join(rootDir, "node_modules", "vitest", "vitest.mjs");

fs.mkdirSync(path.dirname(resultPath), { recursive: true });
fs.rmSync(resultPath, { force: true });

const testResult = spawnSync(
  process.execPath,
  [
    vitestBin,
    "run",
    "--reporter=json",
    `--outputFile=${outputFile}`,
    "--no-file-parallelism",
    "--maxWorkers=1",
    "--maxConcurrency=1",
  ],
  {
    cwd: rootDir,
    stdio: "inherit",
    shell: false,
  },
);

if (testResult.error) {
  console.error(testResult.error.message);
  process.exit(1);
}

if (!fs.existsSync(resultPath)) {
  console.error(`Vitest result file was not created: ${resultPath}`);
  process.exit(testResult.status || 1);
}

const exportResult = spawnSync(process.execPath, ["scripts/export-test-result.js"], {
  cwd: rootDir,
  stdio: "inherit",
  shell: false,
});

if (exportResult.status !== 0) {
  process.exit(exportResult.status || 1);
}

process.exit(testResult.status || 0);
