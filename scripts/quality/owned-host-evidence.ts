import fs from "node:fs";
import { parseSync, version as swcVersion } from "@swc/core";
import {
  hostEvidenceSourceVerified,
  REVIEWED_SWC_VERSION,
  RUNTIME_UNUSED_FINAL_VERIFY_COMMAND,
  RUNTIME_UNUSED_LEAF_IDS,
  RUNTIME_UNUSED_REGRESSION_TESTS,
} from "../html/harness-contract-graph";
import {
  normalizeMovedRuntimeAssetCommands,
  reviewedSplitRuntimeAssetTestCommands,
  unconditionalRecipeCommands,
} from "./owned-asset-commands";
import {
  CLASSIC_GENERATION_EVIDENCE_PRODUCER,
  CLASSIC_GENERATION_EVIDENCE_RECIPE,
  FROZEN_NATIVE_UNIT_COMMAND,
  HOST_EVIDENCE_INPUTS,
  HOST_EVIDENCE_PRECONDITIONS,
  HOST_EVIDENCE_TEST_COMMAND,
  MATHJAX_UNUSED_AUDIT_TEST,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
  RUNTIME_ASSET_PREFLIGHT_RECIPE,
  RUNTIME_UNUSED_CACHE_KEY_RECIPE,
  RUNTIME_UNUSED_FINAL_VERIFY_RECIPE,
  RUNTIME_UNUSED_REGRESSION,
  SVG_ENGINE_PROVENANCE_TEST_COMMAND,
} from "./owned-asset-paths";
import {
  reviewedRuntimeAggregateBody,
  reviewedRuntimeAssetCommands,
  runtimePreflightRecipeBody,
  runtimeUnusedProducerRecipeBody,
  runtimeUnusedRecipeBody,
  runtimeUnusedVerifyRecipeBody,
} from "./owned-asset-recipes";
import { add, type ContractContext, registered } from "./owned-context";
import { sha } from "./owned-source-safety";
import { safeFile } from "./owned-type-projects";
import { unitRegistered } from "./owned-unit-lane";

const MATHJAX_EVIDENCE_CONSUMER_AST_SHA256 =
  "c38467b320bc7b87eac6aee27510cd22e2c44559256da536b6c15f6f9a7f2fbf";
function mathJaxEvidenceConsumerVerified(source: string): boolean {
  if (swcVersion !== REVIEWED_SWC_VERSION) return false;
  try {
    const ast = parseSync(source, { syntax: "typescript", tsx: false });
    return (
      sha(
        JSON.stringify(ast, (key: string, value: unknown) =>
          ["span", "ctxt", "bodyCtxt", "raw"].includes(key) ? undefined : value,
        ),
      ) === MATHJAX_EVIDENCE_CONSUMER_AST_SHA256
    );
  } catch {
    return false;
  }
}

function hostEvidenceInputRegistered(context: ContractContext, name: string): boolean {
  if (!context.visible.has(name) || !context.tracked.has(name)) return false;
  try {
    const source = fs.readFileSync(safeFile(context.root, name), "utf8");
    return name.endsWith("_test.ts")
      ? unitRegistered(context, name, "bun", context.local) &&
          unitRegistered(context, name, "bun", context.ci)
      : hostEvidenceSourceVerified(name, source);
  } catch {
    return false;
  }
}
function hostEvidenceRecipesRegistered(context: ContractContext): boolean {
  const commands = reviewedRuntimeAssetCommands(context) ?? [];
  const preflight = unconditionalRecipeCommands(runtimePreflightRecipeBody(context));
  const result =
    context.recipes.get("runtime-asset-script-test")?.trim() ===
      "bun run moon exec krr:runtime-asset-script-test" &&
    context.recipes.get(CLASSIC_GENERATION_EVIDENCE_RECIPE)?.trim() ===
      CLASSIC_GENERATION_EVIDENCE_PRODUCER &&
    context.recipes.get(RUNTIME_UNUSED_REGRESSION)?.trim() ===
      "bun run moon exec krr:runtime-unused-script-regression" &&
    runtimeUnusedProducerRecipeBody(context).trim() ===
      "python3 scripts/release/runtime_script_cache_cli.py run --repo {{ quote(REPO_ROOT) }} --producer {{ quote(producer) }}" &&
    runtimeUnusedVerifyRecipeBody(context).trim() ===
      "python3 scripts/release/runtime_script_cache_cli.py ensure --repo {{ quote(REPO_ROOT) }} --producer {{ quote(producer) }}" &&
    context.recipes.get(RUNTIME_UNUSED_CACHE_KEY_RECIPE)?.trim() ===
      "python3 scripts/release/runtime_script_cache_cli.py key --repo {{ quote(REPO_ROOT) }} --producer {{ quote(producer) }}" &&
    context.recipes.get(RUNTIME_UNUSED_FINAL_VERIFY_RECIPE)?.trim() ===
      RUNTIME_UNUSED_FINAL_VERIFY_COMMAND &&
    reviewedRuntimeAggregateBody(context) === MATHJAX_UNUSED_STANDARD_GATE_COMMAND &&
    preflight.length === HOST_EVIDENCE_PRECONDITIONS.length + 1 &&
    HOST_EVIDENCE_PRECONDITIONS.every((command, index) => preflight[index] === command) &&
    preflight.at(-1) === FROZEN_NATIVE_UNIT_COMMAND &&
    registered(context, RUNTIME_ASSET_PREFLIGHT_RECIPE) &&
    unusedRegressionRecipeVerified(context) &&
    runtimeUnusedLeafRecipesVerified(context) &&
    (commands[0] === HOST_EVIDENCE_TEST_COMMAND ||
      normalizeMovedRuntimeAssetCommands(
        commands.filter((line) => line !== SVG_ENGINE_PROVENANCE_TEST_COMMAND),
      )?.[0] === HOST_EVIDENCE_TEST_COMMAND) &&
    reviewedSplitRuntimeAssetTestCommands(context) !== undefined &&
    [
      [
        "rust-facts-host-prebuild",
        'bun scripts/runtime-bundles/runtime-rust-facts-host.ts prepare {{quote(REPO_ROOT)}} {{quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json")}}',
      ],
      [
        "mathjax-owned-evidence",
        "NODE_ENV=test bun scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts",
      ],
    ].every(
      ([name, expected]) =>
        name !== undefined &&
        context.recipes.get(name)?.trim() === expected &&
        registered(
          context,
          name === "mathjax-owned-evidence" ? RUNTIME_ASSET_PREFLIGHT_RECIPE : name,
        ),
    );
  return result;
}
export function unusedRegressionRecipeVerified(context: ContractContext): boolean {
  const commands = unconditionalRecipeCommands(runtimeUnusedRecipeBody(context));
  const expectedTest = `bun test --path-ignore-patterns 'tmp/**' ${RUNTIME_UNUSED_REGRESSION_TESTS.map((name) => `./${name}`).join(" ")}`;
  return commands.length === 1 && commands[0] === expectedTest;
}
function runtimeUnusedLeafRecipesVerified(context: ContractContext): boolean {
  return RUNTIME_UNUSED_LEAF_IDS.every((id, index) => {
    const recipe = context.recipes.get(`${id}-run`)?.trim();
    const test = RUNTIME_UNUSED_REGRESSION_TESTS[index];
    return recipe === `bun test --path-ignore-patterns 'tmp/**' ./${test}`;
  });
}
export function hostEvidenceRegistrationVerified(context: ContractContext): boolean {
  const recipesVerified = hostEvidenceRecipesRegistered(context);
  const consumerVerified = mathJaxEvidenceConsumerVerified(context.read(MATHJAX_UNUSED_AUDIT_TEST));
  let verified =
    recipesVerified &&
    HOST_EVIDENCE_INPUTS.every((name) => hostEvidenceInputRegistered(context, name));
  try {
    verified = verified && consumerVerified;
  } catch {
    verified = false;
  }
  if (!verified) add(context, "mathjax-host-evidence-registration-unverified", "Justfile");
  return verified;
}
