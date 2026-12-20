import fs from "node:fs";
import { CLASSIC_FACTS_TEST } from "../html/harness-contract-graph";
import {
  MATHJAX_UNUSED_AUDIT_COMMAND,
  MATHJAX_UNUSED_AUDIT_RECIPE,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
} from "./owned-asset-paths";
import { unconditionalRecipeCommands } from "./owned-asset-pipeline";
import { runtimeAggregateRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext } from "./owned-context";
import {
  NATIVE_WIDTH_HASH_INPUTS,
  NATIVE_WIDTH_HASH_RECIPE,
  NATIVE_WIDTH_HASH_SOURCE,
  NATIVE_WIDTH_HASH_TEST,
} from "./owned-input-sets";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";
import { safeFile } from "./owned-type-projects";
import { unitCommand } from "./owned-unit-commands";
import {
  nativeWidthHashAuditCommands,
  nativeWidthHashInputDigest,
  nativeWidthHashProcessRouteVerified,
  nativeWidthHashRecipeVerified,
  nativeWidthHashTestCommandVerified,
} from "./owned-width-commands";

export function nativeWidthHashFactsBinding(
  context: ContractContext,
): OwnedValidationReport["nativeWidthHashFacts"] {
  const empty: OwnedValidationReport["nativeWidthHashFacts"] = {
    sourcePath: NATIVE_WIDTH_HASH_SOURCE,
    testPath: NATIVE_WIDTH_HASH_TEST,
    factRecipe: NATIVE_WIDTH_HASH_RECIPE,
    auditRecipe: MATHJAX_UNUSED_AUDIT_RECIPE,
    inputPaths: [...NATIVE_WIDTH_HASH_INPUTS],
    inputDigest: sha(""),
    factRecipeVerified: false,
    testCommandVerified: false,
    localCheckRegistered: false,
    ciCheckRegistered: false,
    nativeExecutionVerified: false,
    performanceVerified: false,
  };
  if (!context.visible.has(NATIVE_WIDTH_HASH_SOURCE)) return empty;

  const inputDigest = nativeWidthHashInputDigest(context);
  const processRouteVerified = nativeWidthHashProcessRouteVerified(context);
  const factRecipeVerified = processRouteVerified && nativeWidthHashRecipeVerified(context);
  if (!factRecipeVerified)
    add(context, "native-width-hash-fact-recipe-unverified", "Justfile", NATIVE_WIDTH_HASH_RECIPE);

  const auditCommands = nativeWidthHashAuditCommands(context);
  const auditCommandVerified = unconditionalRecipeCommands(
    runtimeAggregateRecipeBody(context),
  ).includes(MATHJAX_UNUSED_STANDARD_GATE_COMMAND);
  const classicTestInputVerified = classicFactsTestInputVerified(context, auditCommands);
  const testCommandVerified =
    processRouteVerified && nativeWidthHashTestCommandVerified(context) && classicTestInputVerified;
  if (!testCommandVerified)
    add(context, "native-width-hash-test-unregistered", "Justfile", NATIVE_WIDTH_HASH_TEST);
  if (!auditCommandVerified)
    add(context, "native-width-hash-audit-unregistered", "Justfile", MATHJAX_UNUSED_AUDIT_COMMAND);

  const localCheckRegistered =
    factRecipeVerified &&
    testCommandVerified &&
    auditCommandVerified &&
    context.localRecipes.has(MATHJAX_UNUSED_AUDIT_RECIPE);
  const ciCheckRegistered =
    factRecipeVerified &&
    testCommandVerified &&
    auditCommandVerified &&
    context.ciRecipes.has(MATHJAX_UNUSED_AUDIT_RECIPE);
  if (!localCheckRegistered)
    add(context, "native-width-hash-check-unregistered", MATHJAX_UNUSED_AUDIT_RECIPE, "local");
  if (!ciCheckRegistered)
    add(context, "native-width-hash-check-unregistered", MATHJAX_UNUSED_AUDIT_RECIPE, "CI");

  return {
    ...empty,
    inputDigest,
    factRecipeVerified,
    testCommandVerified,
    localCheckRegistered,
    ciCheckRegistered,
  };
}

function classicFactsTestInputVerified(
  context: ContractContext,
  commands: readonly string[],
): boolean {
  const source = CLASSIC_FACTS_TEST.replace("_test.ts", ".ts");
  const productionNamespace = context.visible.has(source) || context.tracked.has(source);
  const registrations = commands.flatMap((command) =>
    unitCommand(command).filter((word) => word === `./${CLASSIC_FACTS_TEST}`),
  ).length;
  // 実readerの登録があるときは、新suiteの欠落を旧fixture互換として扱わない。
  if (!productionNamespace && registrations === 0) return true;
  let verified =
    registrations === 1 &&
    context.visible.has(CLASSIC_FACTS_TEST) &&
    context.tracked.has(CLASSIC_FACTS_TEST);
  try {
    verified = verified && fs.lstatSync(safeFile(context.root, CLASSIC_FACTS_TEST)).isFile();
    if (productionNamespace)
      verified =
        verified &&
        context.visible.has(source) &&
        context.tracked.has(source) &&
        fs.lstatSync(safeFile(context.root, source)).isFile();
  } catch {
    verified = false;
  }
  if (!verified) add(context, "rust-classic-script-test-unregistered", CLASSIC_FACTS_TEST);
  return verified;
}
