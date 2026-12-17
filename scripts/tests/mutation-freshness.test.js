const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const {
  BACKEND_CONFIGS,
  buildBackendManifest,
  buildInputFingerprint,
  evaluateBackendFreshness,
  evaluateFrontendFreshness,
} = require("../mutation-freshness");

const tests = [];

test("backend freshness reuses a completed PASS result when inputs are older than execution", () => {
  const root = createBackendFixture();
  const decision = evaluateBackendFreshness(root);

  assert.equal(decision.reusable, true);
  assert.equal(decision.result_mode, "previous_result_reused");
});

test("backend freshness requires mutation when a target source changed after execution", () => {
  const root = createBackendFixture();
  const changed = path.join(root, "backend/services/work_time_calculation_service.py");
  fs.writeFileSync(changed, "class WorkTimeCalculationService:\n    pass\n", "utf8");
  setMtime(changed, new Date("2026-10-05T12:10:00Z"));

  const decision = evaluateBackendFreshness(root);

  assert.equal(decision.reusable, false);
  assert.match(decision.reasons.join("\n"), /modified after mutation execution/);
});

test("backend freshness prefers recorded hash comparison when fingerprints exist", () => {
  const root = createBackendFixture();
  const manifest = buildBackendManifest(root);
  const executionPath = path.join(root, "test-results/backend/mutation/raw/execution.json");
  const execution = readJson(executionPath);
  execution.input_fingerprint = buildInputFingerprint(root, manifest);
  fs.writeFileSync(executionPath, `${JSON.stringify(execution, null, 2)}\n`, "utf8");

  fs.writeFileSync(path.join(root, "backend/tests/test_attendance.py"), "def test_changed():\n    assert True\n", "utf8");
  setMtime(path.join(root, "backend/tests/test_attendance.py"), new Date("2026-10-05T11:00:00Z"));

  const decision = evaluateBackendFreshness(root);

  assert.equal(decision.reusable, false);
  assert.match(decision.reasons.join("\n"), /test_hashes: backend\/tests\/test_attendance.py hash changed/);
});

test("frontend freshness reuses a completed Stryker result when configured inputs are older", () => {
  const root = createFrontendFixture();
  const decision = evaluateFrontendFreshness(root);

  assert.equal(decision.reusable, true);
  assert.equal(decision.result_mode, "previous_result_reused");
});

function createBackendFixture() {
  const root = tempRoot();
  for (const dir of [
    "backend/services",
    "backend/tests",
    "test-results/backend/mutation/raw",
  ]) {
    fs.mkdirSync(path.join(root, dir), { recursive: true });
  }

  const targetFiles = {
    "backend/services/auth_service.py": "class AuthService:\n    pass\n",
    "backend/services/work_time_calculation_service.py": "class WorkTimeCalculationService:\n    pass\n",
    "backend/services/midnight_work_service.py": "class MidnightWorkService:\n    pass\n",
    "backend/services/attendance_validation_service.py": "class AttendanceValidationService:\n    pass\n",
    "backend/tests/test_auth_service.py": "def test_auth():\n    assert True\n",
    "backend/tests/test_work_time_calculation_service.py": "def test_time():\n    assert True\n",
    "backend/tests/test_attendance.py": "def test_attendance():\n    assert True\n",
  };
  for (const [file, content] of Object.entries(targetFiles)) {
    write(root, file, content);
    setMtime(path.join(root, file), new Date("2026-10-05T11:00:00Z"));
  }

  const configs = {
    "backend/cosmic-ray-auth-service.toml": [
      '[cosmic-ray]',
      'module-path = "backend/services/auth_service.py"',
      'test-command = "python -m pytest backend/tests/test_auth_service.py"',
    ].join("\n"),
    "backend/cosmic-ray-work-time-calculation-service.toml": [
      '[cosmic-ray]',
      'module-path = "backend/services/work_time_calculation_service.py"',
      'test-command = "python -m pytest backend/tests/test_work_time_calculation_service.py"',
    ].join("\n"),
    "backend/cosmic-ray-midnight-work-service.toml": [
      '[cosmic-ray]',
      'module-path = "backend/services/midnight_work_service.py"',
      'test-command = "python -m pytest backend/tests/test_work_time_calculation_service.py"',
    ].join("\n"),
    "backend/cosmic-ray-attendance-validation-service.toml": [
      '[cosmic-ray]',
      'module-path = "backend/services/attendance_validation_service.py"',
      'test-command = "python -m pytest backend/tests/test_attendance.py"',
    ].join("\n"),
  };
  for (const [file, content] of Object.entries(configs)) {
    write(root, file, `${content}\n`);
    setMtime(path.join(root, file), new Date("2026-10-05T11:00:00Z"));
  }

  const results = {};
  const targets = {};
  for (const target of BACKEND_CONFIGS) {
    results[target.key] = {
      total: 1,
      killed: 1,
      survived: 0,
      timeout: 0,
      incompetent: 0,
      no_test: 0,
      mutation_score: 100,
      command_failed: false,
    };
    targets[target.key] = {
      status: "completed",
      config: target.config,
      result: results[target.key],
    };
  }

  writeJson(root, "test-results/backend/mutation/raw/mutation-summary.json", {
    tool: "cosmic-ray",
    results,
  });
  writeJson(root, "test-results/backend/mutation/raw/progress.json", {
    run_complete: true,
    targets,
  });
  writeJson(root, "test-results/backend/mutation/raw/execution.json", {
    status: "PASS",
    exit_code: 0,
    executed_at: "2026-10-05T12:00:00Z",
  });
  return root;
}

function createFrontendFixture() {
  const root = tempRoot();
  for (const dir of [
    "frontend/lib",
    "frontend/app/api/login",
    "frontend/tests/lib",
    "frontend/tests/api",
    "test-results/frontend/mutation/raw",
  ]) {
    fs.mkdirSync(path.join(root, dir), { recursive: true });
  }
  write(root, "frontend/lib/auth.ts", "export const ok = true;\n");
  write(root, "frontend/app/api/login/route.ts", "export const dynamic = 'force-static';\n");
  write(root, "frontend/tests/lib/auth.test.ts", "import { ok } from '../../lib/auth';\ntest('ok', () => ok);\n");
  write(root, "frontend/tests/api/login.test.ts", "test('route', () => true);\n");
  writeJson(root, "frontend/stryker.conf.json", {
    mutate: ["lib/**/*.ts", "app/api/**/*.ts"],
    testFiles: ["tests/lib/**/*.test.ts", "tests/api/**/*.test.ts"],
    vitest: { configFile: "vitest.config.ts" },
  });
  write(root, "frontend/vitest.config.ts", "export default {};\n");
  for (const file of [
    "frontend/lib/auth.ts",
    "frontend/app/api/login/route.ts",
    "frontend/tests/lib/auth.test.ts",
    "frontend/tests/api/login.test.ts",
    "frontend/stryker.conf.json",
    "frontend/vitest.config.ts",
  ]) {
    setMtime(path.join(root, file), new Date("2026-10-05T11:00:00Z"));
  }
  writeJson(root, "test-results/frontend/mutation/raw/mutation.json", {
    files: {
      "lib/auth.ts": { mutants: [] },
    },
  });
  writeJson(root, "test-results/frontend/mutation/raw/execution.json", {
    status: "PASS",
    exit_code: 0,
    executed_at: "2026-10-05T12:00:00Z",
  });
  return root;
}

function tempRoot() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "mutation-freshness-"));
}

function write(root, relativePath, content) {
  const filePath = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, content, "utf8");
}

function writeJson(root, relativePath, value) {
  write(root, relativePath, `${JSON.stringify(value, null, 2)}\n`);
}

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

function setMtime(filePath, value) {
  fs.utimesSync(filePath, value, value);
}

function test(name, fn) {
  tests.push({ name, fn });
}

let failures = 0;
for (const item of tests) {
  try {
    item.fn();
    console.log(`ok - ${item.name}`);
  } catch (error) {
    failures += 1;
    console.error(`not ok - ${item.name}`);
    console.error(error && error.stack ? error.stack : error);
  }
}

if (failures > 0) {
  process.exit(1);
}
