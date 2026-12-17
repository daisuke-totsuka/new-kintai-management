const { spawnSync } = require("child_process");
const path = require("path");

const npmCommand = "npm";
const rootDir = path.resolve(__dirname, "..");

const commands = [
  {
    name: "Frontend unit report",
    args: ["run", "test:report:frontend"],
  },
  {
    name: "Backend unit report",
    args: ["run", "test:report:backend"],
  },
  {
    name: "Frontend coverage",
    args: ["run", "test:coverage:frontend"],
  },
  {
    name: "Backend coverage",
    args: ["run", "test:coverage:backend"],
  },
  {
    name: "Spec coverage report",
    args: ["run", "test:spec-report"],
  },
  {
    name: "Report artifacts",
    args: ["run", "test:artifacts"],
    env: { TEST_REPORT_MODE: "all" },
  },
];

let exitCode = 0;

for (const command of commands) {
  console.log(`\n[${command.name}] npm ${command.args.join(" ")}`);
  const result = spawnSync(npmCommand, command.args, {
    cwd: rootDir,
    stdio: "inherit",
    shell: process.platform === "win32",
    env: { ...process.env, ...(command.env || {}) },
  });

  if (result.error) {
    console.error(result.error.message);
    exitCode = 1;
    continue;
  }

  if (result.status !== 0) {
    exitCode = result.status || 1;
  }
}

process.exit(exitCode);
