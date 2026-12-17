const path = require("path");
const {
  evaluateAllMutationFreshness,
  evaluateBackendFreshness,
  evaluateFrontendFreshness,
} = require("./mutation-freshness");

const rootDir = path.resolve(__dirname, "..");
const args = new Set(process.argv.slice(2));
const forceAll = args.has("--force-mutation") || process.env.FORCE_MUTATION === "1";
const forceFrontend = forceAll || process.env.FRONTEND_MUTATION_FORCE === "1";
const forceBackend = forceAll || process.env.BACKEND_MUTATION_FORCE === "1";

const result = args.has("--frontend")
  ? { frontend: evaluateFrontendFreshness(rootDir, { force: forceFrontend }) }
  : args.has("--backend")
    ? { backend: evaluateBackendFreshness(rootDir, { force: forceBackend }) }
    : evaluateAllMutationFreshness(rootDir, {
        frontend: { force: forceFrontend },
        backend: { force: forceBackend },
      });

if (args.has("--json")) {
  console.log(JSON.stringify(result, null, 2));
} else {
  for (const [target, decision] of Object.entries(result)) {
    printDecision(target, decision);
  }
}

function printDecision(target, decision) {
  const label = target === "frontend" ? "Frontend Mutation" : "Backend Mutation";
  console.log(`\n${label}`);
  console.log(`Result mode: ${decision.result_mode}`);
  console.log(`Reusable: ${decision.reusable ? "YES" : "NO"}`);
  console.log(`Executed at: ${decision.executed_at || "unknown"}`);
  if (decision.reasons.length > 0) {
    console.log("Reasons:");
    for (const reason of decision.reasons) {
      console.log(`- ${reason}`);
    }
  }
  if (decision.warnings.length > 0) {
    console.log("Warnings:");
    for (const warning of decision.warnings) {
      console.log(`- ${warning}`);
    }
  }
}
