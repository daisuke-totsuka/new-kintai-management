const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

const BACKEND_CONFIGS = [
  {
    key: "auth_service_final",
    config: "backend/cosmic-ray-auth-service.toml",
  },
  {
    key: "work_time_calculation_service_final",
    config: "backend/cosmic-ray-work-time-calculation-service.toml",
  },
  {
    key: "midnight_work_service_final",
    config: "backend/cosmic-ray-midnight-work-service.toml",
  },
  {
    key: "attendance_validation_service_final",
    config: "backend/cosmic-ray-attendance-validation-service.toml",
  },
];

const HASH_GROUPS = ["source_hashes", "test_hashes", "config_hashes"];
const MTIME_TOLERANCE_MS = 2000;
const TEMPORARY_MUTATION_MARKERS = ["CosmicRayTestingException"];

function evaluateAllMutationFreshness(rootDir, options = {}) {
  return {
    frontend: evaluateFrontendFreshness(rootDir, options.frontend || options),
    backend: evaluateBackendFreshness(rootDir, options.backend || options),
  };
}

function evaluateFrontendFreshness(rootDir, options = {}) {
  const force = Boolean(options.force);
  const mutationJsonPath = abs(rootDir, "test-results/frontend/mutation/raw/mutation.json");
  const executionPath = abs(rootDir, "test-results/frontend/mutation/raw/execution.json");
  const manifest = buildFrontendManifest(rootDir);
  const execution = readJsonIfExists(executionPath);
  const mutationJson = readJsonIfExists(mutationJsonPath);
  const executedAt = getMutationExecutedAt(execution);
  const fingerprint = buildInputFingerprint(rootDir, manifest);

  const decision = baseDecision("frontend", {
    rootDir,
    force,
    execution,
    executedAt,
    resultPath: mutationJsonPath,
    resultExists: Boolean(mutationJson),
    resultLabel: "Stryker mutation.json",
    manifest,
    fingerprint,
  });

  if (!mutationJson) {
    return decision;
  }

  const files = mutationJson.files;
  if (!files || typeof files !== "object") {
    decision.reusable = false;
    decision.reasons.push("Stryker mutation.json does not contain a files object");
  }

  finalizeDecision(decision, execution, manifest, fingerprint);
  return decision;
}

function evaluateBackendFreshness(rootDir, options = {}) {
  const force = Boolean(options.force);
  const summaryPath = abs(rootDir, "test-results/backend/mutation/raw/mutation-summary.json");
  const executionPath = abs(rootDir, "test-results/backend/mutation/raw/execution.json");
  const progressPath = abs(rootDir, "test-results/backend/mutation/raw/progress.json");
  const manifest = buildBackendManifest(rootDir);
  const execution = readJsonIfExists(executionPath);
  const summary = readJsonIfExists(summaryPath);
  const progress = readJsonIfExists(progressPath);
  const executedAt = getMutationExecutedAt(execution);
  const fingerprint = buildInputFingerprint(rootDir, manifest);

  const decision = baseDecision("backend", {
    rootDir,
    force,
    execution,
    executedAt,
    resultPath: summaryPath,
    resultExists: Boolean(summary),
    resultLabel: "cosmic-ray mutation-summary.json",
    manifest,
    fingerprint,
  });

  if (!summary) {
    return decision;
  }

  const results = summary.results && typeof summary.results === "object" ? summary.results : {};
  const targets = progress && progress.targets && typeof progress.targets === "object" ? progress.targets : {};

  if (!progress) {
    decision.reusable = false;
    decision.reasons.push("progress.json is missing or unreadable");
  } else if (progress.run_complete !== true) {
    decision.reusable = false;
    decision.reasons.push("progress.json is not complete");
  }

  for (const target of manifest.targets) {
    const summaryResult = results[target.key];
    const progressTarget = targets[target.key];
    if (!summaryResult) {
      decision.reusable = false;
      decision.reasons.push(`${target.key}: summary result is missing`);
      continue;
    }
    if (summaryResult.command_failed === true) {
      decision.reusable = false;
      decision.reasons.push(`${target.key}: previous mutation command failed`);
    }
    if (!progressTarget) {
      decision.reusable = false;
      decision.reasons.push(`${target.key}: progress target is missing`);
      continue;
    }
    if (progressTarget.status !== "completed") {
      decision.reusable = false;
      decision.reasons.push(`${target.key}: progress status is ${progressTarget.status || "unknown"}`);
    }
  }

  for (const sourcePath of manifest.source_files) {
    const markerResult = scanTemporaryMutationMarkers(rootDir, sourcePath);
    if (!markerResult.ok) {
      decision.reusable = false;
      decision.reasons.push(markerResult.reason);
    }
  }

  finalizeDecision(decision, execution, manifest, fingerprint);
  return decision;
}

function baseDecision(target, values) {
  const {
    force,
    execution,
    executedAt,
    resultPath,
    resultExists,
    resultLabel,
    rootDir,
    manifest,
    fingerprint,
  } = values;
  const reasons = [];
  const warnings = [];
  let reusable = true;

  if (force) {
    reusable = false;
    reasons.push("force mutation requested");
  }
  if (!resultExists) {
    reusable = false;
    reasons.push(`${resultLabel} is missing or unreadable`);
  }
  if (!execution) {
    reusable = false;
    reasons.push("execution.json is missing or unreadable");
  } else {
    const status = String(execution.status || "").toUpperCase();
    if (status !== "PASS" && status !== "COMPLETED") {
      reusable = false;
      reasons.push(`execution status is ${execution.status || "unknown"}`);
    }
    if (Number(execution.exit_code || 0) !== 0) {
      reusable = false;
      reasons.push(`execution exit_code is ${execution.exit_code}`);
    }
  }

  if (!executedAt || Number.isNaN(executedAt.getTime())) {
    reusable = false;
    reasons.push("mutation executed_at cannot be determined");
  }

  const missingFiles = allManifestFiles(manifest).filter((filePath) => !fs.existsSync(abs(rootDir, filePath)));
  if (missingFiles.length > 0) {
    reusable = false;
    for (const filePath of missingFiles) {
      reasons.push(`${filePath}: input file is missing`);
    }
  }

  const fingerprintDecision = compareFingerprint(execution, fingerprint);
  if (fingerprintDecision.checked) {
    if (!fingerprintDecision.ok) {
      reusable = false;
      reasons.push(...fingerprintDecision.reasons);
    }
  } else if (executedAt && !Number.isNaN(executedAt.getTime())) {
    const mtimeDecision = compareMtimes(rootDir, manifest, executedAt);
    if (!mtimeDecision.ok) {
      reusable = false;
      reasons.push(...mtimeDecision.reasons);
    }
    warnings.push("input_fingerprint is not available; used mtime freshness fallback");
  }

  return {
    target,
    reusable,
    result_mode: reusable ? "previous_result_reused" : "mutation_required",
    checked_at: new Date().toISOString(),
    executed_at:
      getMutationExecutedAtText(execution) ||
      (executedAt && !Number.isNaN(executedAt.getTime()) ? executedAt.toISOString() : ""),
    result_path: relativePath(rootDir, resultPath),
    reasons,
    warnings,
    manifest,
    input_fingerprint: fingerprint,
  };
}

function finalizeDecision(decision, execution, manifest, fingerprint) {
  if (!decision.reusable) {
    decision.result_mode = "mutation_required";
    return;
  }
  if (decision.reasons.length === 0) {
    decision.reasons.push("latest valid mutation result found");
  }
  decision.execution = {
    status: execution.status || "",
    exit_code: execution.exit_code,
    execution_mode: execution.execution_mode || "",
    mutation_executed: execution.mutation_executed !== false,
  };
  decision.input_files = {
    source: manifest.source_files,
    test: manifest.test_files,
    config: manifest.config_files,
  };
  decision.input_fingerprint = fingerprint;
}

function buildFrontendManifest(rootDir) {
  const configPath = abs(rootDir, "frontend/stryker.conf.json");
  const config = readJsonIfExists(configPath) || {};
  const frontendRoot = path.join(rootDir, "frontend");
  const sourceFiles = expandGlobPatterns(frontendRoot, config.mutate || []);
  const testFiles = expandGlobPatterns(frontendRoot, config.testFiles || []);
  const configFiles = ["frontend/stryker.conf.json"];
  if (config.vitest && config.vitest.configFile) {
    configFiles.push(normalizeRelative(path.join("frontend", config.vitest.configFile)));
  }

  return {
    target: "frontend",
    targets: [
      {
        key: "frontend",
        source_files: sourceFiles.map((filePath) => normalizeRelative(path.join("frontend", filePath))),
        test_files: testFiles.map((filePath) => normalizeRelative(path.join("frontend", filePath))),
        config_files: configFiles,
      },
    ],
    source_files: sourceFiles.map((filePath) => normalizeRelative(path.join("frontend", filePath))),
    test_files: testFiles.map((filePath) => normalizeRelative(path.join("frontend", filePath))),
    config_files: configFiles,
  };
}

function buildBackendManifest(rootDir) {
  const targets = BACKEND_CONFIGS.map((target) => {
    const config = parseCosmicConfig(abs(rootDir, target.config));
    return {
      key: target.key,
      source_files: config.modulePath ? [config.modulePath] : [],
      test_files: config.testFiles,
      config_files: [target.config],
    };
  });

  return {
    target: "backend",
    targets,
    source_files: unique(targets.flatMap((target) => target.source_files)),
    test_files: unique(targets.flatMap((target) => target.test_files)),
    config_files: unique(targets.flatMap((target) => target.config_files)),
  };
}

function buildInputFingerprint(rootDir, manifest) {
  return {
    generated_at: new Date().toISOString(),
    source_hashes: hashFiles(rootDir, manifest.source_files),
    test_hashes: hashFiles(rootDir, manifest.test_files),
    config_hashes: hashFiles(rootDir, manifest.config_files),
  };
}

function compareFingerprint(execution, currentFingerprint) {
  const recorded = execution && execution.input_fingerprint;
  if (!recorded || typeof recorded !== "object") {
    return { checked: false, ok: false, reasons: [] };
  }

  const reasons = [];
  for (const group of HASH_GROUPS) {
    const recordedGroup = recorded[group] && typeof recorded[group] === "object" ? recorded[group] : {};
    const currentGroup =
      currentFingerprint[group] && typeof currentFingerprint[group] === "object" ? currentFingerprint[group] : {};
    const recordedKeys = Object.keys(recordedGroup).sort();
    const currentKeys = Object.keys(currentGroup).sort();
    if (recordedKeys.join("\n") !== currentKeys.join("\n")) {
      reasons.push(`${group}: input file set changed`);
      continue;
    }
    for (const key of currentKeys) {
      if (recordedGroup[key] !== currentGroup[key]) {
        reasons.push(`${group}: ${key} hash changed`);
      }
    }
  }

  return {
    checked: true,
    ok: reasons.length === 0,
    reasons,
  };
}

function compareMtimes(rootDir, manifest, executedAt) {
  const reasons = [];
  for (const filePath of allManifestFiles(manifest)) {
    const absolute = abs(rootDir, filePath);
    if (!fs.existsSync(absolute)) {
      reasons.push(`${filePath}: input file is missing`);
      continue;
    }
    const stat = fs.statSync(absolute);
    if (stat.mtimeMs > executedAt.getTime() + MTIME_TOLERANCE_MS) {
      reasons.push(`${filePath}: modified after mutation execution (${stat.mtime.toISOString()})`);
    }
  }
  return { ok: reasons.length === 0, reasons };
}

function createReuseExecution(target, decision, startedAt = new Date(), finishedAt = new Date()) {
  const name = target === "frontend" ? "Frontend Mutation" : "Backend Mutation";
  const resultPath =
    target === "frontend"
      ? "test-results/frontend/mutation/raw/mutation.json"
      : "test-results/backend/mutation/raw/mutation-summary.json";
  return {
    step: `${target}_mutation`,
    name,
    command: "Mutation execution skipped by freshness check",
    started_at: startedAt.toISOString(),
    finished_at: finishedAt.toISOString(),
    reused_at: finishedAt.toISOString(),
    executed_at: decision.executed_at,
    mutation_executed_at: decision.executed_at,
    exit_code: 0,
    status: "PASS",
    execution_mode: "previous_result_reused",
    result_mode: "previous_result_reused",
    mutation_executed: false,
    result_path: resultPath,
    reuse_reason: decision.reasons.join("; "),
    freshness: {
      checked_at: decision.checked_at,
      reasons: decision.reasons,
      warnings: decision.warnings,
      input_files: decision.input_files,
    },
  };
}

function getMutationExecutedAt(execution) {
  if (!execution || typeof execution !== "object") {
    return null;
  }
  const value =
    execution.mutation_executed_at ||
    execution.referenced_executed_at ||
    execution.original_executed_at ||
    execution.executed_at ||
    execution.finished_at;
  if (!value) {
    return null;
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function getMutationExecutedAtText(execution) {
  if (!execution || typeof execution !== "object") {
    return "";
  }
  return (
    execution.mutation_executed_at ||
    execution.referenced_executed_at ||
    execution.original_executed_at ||
    execution.executed_at ||
    execution.finished_at ||
    ""
  );
}

function parseCosmicConfig(configPath) {
  if (!fs.existsSync(configPath)) {
    return { modulePath: "", testFiles: [] };
  }
  const text = fs.readFileSync(configPath, "utf8");
  const moduleMatch = text.match(/^\s*module-path\s*=\s*"([^"]+)"/m);
  const testCommandMatch = text.match(/^\s*test-command\s*=\s*"([^"]+)"/m);
  return {
    modulePath: moduleMatch ? normalizeRelative(moduleMatch[1]) : "",
    testFiles: testCommandMatch ? extractTestFilesFromCommand(testCommandMatch[1]) : [],
  };
}

function extractTestFilesFromCommand(command) {
  const tokens = tokenizeCommand(command);
  return unique(
    tokens
      .map((token) => token.replace(/^['"]|['"]$/g, ""))
      .filter((token) => /^backend[\\/].*\.py$/.test(token))
      .map(normalizeRelative),
  );
}

function tokenizeCommand(command) {
  const tokens = [];
  const pattern = /"([^"]*)"|'([^']*)'|(\S+)/g;
  let match = pattern.exec(command);
  while (match) {
    tokens.push(match[1] || match[2] || match[3] || "");
    match = pattern.exec(command);
  }
  return tokens;
}

function expandGlobPatterns(baseDir, patterns) {
  const allFiles = listFiles(baseDir).map((filePath) => normalizeRelative(path.relative(baseDir, filePath)));
  const regexes = patterns.map((pattern) => globToRegex(normalizeRelative(pattern)));
  return unique(allFiles.filter((filePath) => regexes.some((regex) => regex.test(filePath)))).sort();
}

function globToRegex(pattern) {
  let output = "^";
  for (let index = 0; index < pattern.length; index += 1) {
    if (pattern.startsWith("**/", index)) {
      output += "(?:.*\\/)?";
      index += 2;
      continue;
    }
    if (pattern.startsWith("**", index)) {
      output += ".*";
      index += 1;
      continue;
    }
    const char = pattern[index];
    if (char === "*") {
      output += "[^/]*";
    } else if (char === "?") {
      output += "[^/]";
    } else {
      output += escapeRegExp(char);
    }
  }
  output += "$";
  return new RegExp(output);
}

function listFiles(baseDir) {
  if (!fs.existsSync(baseDir)) {
    return [];
  }
  const entries = fs.readdirSync(baseDir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const filePath = path.join(baseDir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === "node_modules" || entry.name === ".next" || entry.name === ".stryker-tmp") {
        continue;
      }
      files.push(...listFiles(filePath));
    } else if (entry.isFile()) {
      files.push(filePath);
    }
  }
  return files;
}

function scanTemporaryMutationMarkers(rootDir, relativeFilePath) {
  const filePath = abs(rootDir, relativeFilePath);
  if (!fs.existsSync(filePath)) {
    return { ok: false, reason: `${relativeFilePath}: source file is missing` };
  }
  const text = fs.readFileSync(filePath, "utf8");
  for (const marker of TEMPORARY_MUTATION_MARKERS) {
    if (text.includes(marker)) {
      return {
        ok: false,
        reason: `${relativeFilePath}: temporary mutation marker remains (${marker})`,
      };
    }
  }
  return { ok: true, reason: "" };
}

function allManifestFiles(manifest) {
  return unique([...(manifest.source_files || []), ...(manifest.test_files || []), ...(manifest.config_files || [])]);
}

function hashFiles(rootDir, files) {
  const hashes = {};
  for (const filePath of files || []) {
    const absolute = abs(rootDir, filePath);
    if (!fs.existsSync(absolute)) {
      continue;
    }
    hashes[normalizeRelative(filePath)] = crypto.createHash("sha256").update(fs.readFileSync(absolute)).digest("hex");
  }
  return hashes;
}

function readJsonIfExists(filePath) {
  if (!fs.existsSync(filePath)) {
    return null;
  }
  try {
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch (_error) {
    return null;
  }
}

function unique(values) {
  return [...new Set((values || []).filter(Boolean).map(normalizeRelative))];
}

function abs(rootDir, relativeFilePath) {
  return path.join(rootDir, relativeFilePath);
}

function relativePath(rootDir, value) {
  return normalizeRelative(path.relative(rootDir, value));
}

function normalizeRelative(value) {
  return String(value || "").replace(/\\/g, "/").replace(/^\.\//, "");
}

function escapeRegExp(value) {
  return value.replace(/[|\\{}()[\]^$+?.]/g, "\\$&");
}

module.exports = {
  BACKEND_CONFIGS,
  buildBackendManifest,
  buildFrontendManifest,
  buildInputFingerprint,
  createReuseExecution,
  evaluateAllMutationFreshness,
  evaluateBackendFreshness,
  evaluateFrontendFreshness,
  expandGlobPatterns,
  getMutationExecutedAt,
};
