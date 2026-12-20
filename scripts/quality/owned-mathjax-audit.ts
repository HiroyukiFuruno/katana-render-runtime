import fs from "node:fs";
import {
  MATHJAX_UNUSED_AUDIT_COMMAND,
  MATHJAX_UNUSED_AUDIT_RECIPE,
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_AUDIT_TEST,
  MATHJAX_UNUSED_FACT_RECIPE,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
} from "./owned-asset-paths";
import { reviewedRuntimeAggregateBody, runtimeAssetRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext } from "./owned-context";
import { hostEvidenceRegistrationVerified } from "./owned-host-evidence";
import { MATHJAX_UNUSED_INPUTS } from "./owned-input-sets";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";
import { strictStandardGateCommandVerified } from "./owned-strict-ast";
import { auditedStrictInputSelection } from "./owned-strict-selection";
import { safeFile } from "./owned-type-projects";

export function emptyMathJaxUnusedAuditBinding(): OwnedValidationReport["mathJaxUnusedAudit"] {
  // WHY: fixtureと実repoの未検証状態を同じfail-closed値で表し、配列だけは呼出しごとに分離する。
  return {
    sourcePath: MATHJAX_UNUSED_AUDIT_SOURCE,
    testPath: MATHJAX_UNUSED_AUDIT_TEST,
    auditRecipe: MATHJAX_UNUSED_AUDIT_RECIPE,
    auditCommand: MATHJAX_UNUSED_AUDIT_COMMAND,
    standardCommand: MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
    factRecipe: MATHJAX_UNUSED_FACT_RECIPE,
    hostEvidenceExecutionVerified: false,
    inputPaths: [...MATHJAX_UNUSED_INPUTS],
    inputDigest: sha(""),
    sourceSha256: sha(""),
    localCheckRegistered: false,
    ciCheckRegistered: false,
    commandVerified: false,
    inputSelectionVerified: false,
    standardCommandVerified: false,
    standardLocalCheckRegistered: false,
    standardCiCheckRegistered: false,
  };
}

export function mathJaxUnusedAuditBinding(
  context: ContractContext,
): OwnedValidationReport["mathJaxUnusedAudit"] {
  // Small contract fixtures that predate this route do not model the production
  // MathJax input graph.  Keep those fixtures focused on their declared contract;
  // the real repository path below performs the full input and registration checks.
  if (!context.visible.has(MATHJAX_UNUSED_AUDIT_SOURCE)) {
    return emptyMathJaxUnusedAuditBinding();
  }
  const inputPaths = [...MATHJAX_UNUSED_INPUTS];
  const inputRecords: string[] = [];
  for (const name of inputPaths) {
    if (!context.visible.has(name)) {
      add(context, "mathjax-unused-input-missing", name);
      inputRecords.push(`${name}\0missing\n`);
      continue;
    }
    if (!context.tracked.has(name)) {
      add(context, "untracked-authority", name);
    }
    try {
      inputRecords.push(`${name}\0${sha(fs.readFileSync(safeFile(context.root, name)))}\n`);
    } catch (error) {
      add(context, "mathjax-unused-input-unsafe", name, String(error));
      inputRecords.push(`${name}\0unsafe\n`);
    }
  }
  const body = runtimeAssetRecipeBody(context);
  const inputSelectionVerified = auditedStrictInputSelection(context);
  const hostEvidenceRegistered = hostEvidenceRegistrationVerified(context);
  // WHY: audit-only実行は必ずexit 1なので、成功laneは明示gateだけを受理し、audit文字列は台帳に残す。
  const standardCommandVerified =
    strictStandardGateCommandVerified(
      reviewedRuntimeAggregateBody(context),
      inputSelectionVerified,
    ) && hostEvidenceRegistered;
  const standardLocalCheckRegistered =
    standardCommandVerified &&
    inputSelectionVerified &&
    context.localRecipes.has("runtime-asset-script-test");
  const standardCiCheckRegistered =
    standardCommandVerified &&
    inputSelectionVerified &&
    context.ciRecipes.has("runtime-asset-script-test");
  const commandVerified = body
    .split("\n")
    .some((line) => line.trim() === MATHJAX_UNUSED_AUDIT_COMMAND);
  const localCheckRegistered =
    commandVerified &&
    inputSelectionVerified &&
    context.localRecipes.has(MATHJAX_UNUSED_AUDIT_RECIPE);
  const ciCheckRegistered =
    commandVerified && inputSelectionVerified && context.ciRecipes.has(MATHJAX_UNUSED_AUDIT_RECIPE);
  if (!standardCommandVerified)
    add(
      context,
      "mathjax-unused-standard-command-unverified",
      "Justfile",
      MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
    );
  let sourceSha256 = sha("");
  try {
    sourceSha256 = sha(fs.readFileSync(safeFile(context.root, MATHJAX_UNUSED_AUDIT_SOURCE)));
  } catch {
    // Fixture roots may intentionally omit the production audit source.
    // The per-input checks above retain the missing-source evidence.
  }
  return {
    sourcePath: MATHJAX_UNUSED_AUDIT_SOURCE,
    testPath: MATHJAX_UNUSED_AUDIT_TEST,
    auditRecipe: MATHJAX_UNUSED_AUDIT_RECIPE,
    auditCommand: MATHJAX_UNUSED_AUDIT_COMMAND,
    standardCommand: MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
    factRecipe: MATHJAX_UNUSED_FACT_RECIPE,
    hostEvidenceExecutionVerified: false,
    inputPaths,
    inputDigest: sha(inputRecords.join("")),
    sourceSha256,
    localCheckRegistered,
    ciCheckRegistered,
    commandVerified,
    inputSelectionVerified,
    standardCommandVerified,
    standardLocalCheckRegistered,
    standardCiCheckRegistered,
  };
}
