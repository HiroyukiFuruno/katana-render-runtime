import type { z } from "zod";
import { moonStaticTaskProjection } from "../html/harness-contract-graph";
import {
  reviewedSplitRuntimeAssetTestCommands,
  unconditionalRecipeCommands,
} from "./owned-asset-commands";
import {
  CLASSIC_GENERATION_EVIDENCE_PRODUCER,
  CLASSIC_GENERATION_EVIDENCE_RECIPE,
  RUNTIME_ASSET_OTHER_RECIPE,
} from "./owned-asset-paths";
import { runtimeAssetRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext } from "./owned-context";
import {
  MOON_CACHE_FIXTURE,
  MOON_CACHE_OWNER,
  MOON_CACHE_OWNER_AST,
  MOON_CACHE_OWNER_COMMAND,
  MOON_CACHE_RECIPE,
} from "./owned-input-paths";
import {
  moonCoverageSharesRootRun,
  moonOwnerLeafMatches,
  runtimeScriptCacheProducer,
} from "./owned-moon-binding";
import type { MoonOwnerSchedulerTask, moonOwnerAstResult } from "./owned-policy-schemas";
import type { OwnedValidationReport } from "./owned-report";
import { unitRegistered } from "./owned-unit-lane";

export function unitIssues(context: ContractContext, units: OwnedValidationReport["units"]): void {
  for (const language of ["bun", "python", "playwright"] as const)
    for (const name of units[language]) {
      if (!unitRegistered(context, name, language, context.local))
        add(context, "unit-local-missing", name, language);
      if (!unitRegistered(context, name, language, context.ci))
        add(context, "unit-ci-missing", name, language);
    }
}

export function moonCacheFixtureInputsRegistered(context: ContractContext): boolean {
  let valid = true;
  for (const name of [
    MOON_CACHE_FIXTURE,
    MOON_CACHE_OWNER,
    MOON_CACHE_OWNER_AST,
    context.policy.moon?.config ?? "moon.yml",
  ]) {
    if (!context.visible.has(name)) {
      add(context, "moon-cache-fixture-input-missing", name);
      valid = false;
    } else if (!context.tracked.has(name)) {
      add(context, "untracked-authority", name);
      valid = false;
    }
  }
  return valid;
}
export function moonFixtureSourceVerified(fixtureSource: string): boolean {
  const fixtureRequirements = [
    'import { expect, test } from "bun:test"',
    "process.env.CONTRACT_ROOT",
    "process.env.CONTRACT_PHASE",
    'test("real Bun test executes the declared input"',
  ];
  return fixtureRequirements.every((fragment) => fixtureSource.includes(fragment));
}
export function moonOwnerCommandRegistered(context: ContractContext): boolean {
  const bodies = [runtimeAssetRecipeBody(context), context.recipes.get(MOON_CACHE_RECIPE) ?? ""];
  const matches = bodies.flatMap((body) =>
    unconditionalRecipeCommands(body).filter((line) => line === MOON_CACHE_OWNER_COMMAND),
  );
  const classicProducerRegistered =
    context.recipes.get(CLASSIC_GENERATION_EVIDENCE_RECIPE)?.trim() ===
    CLASSIC_GENERATION_EVIDENCE_PRODUCER;
  // Moonの起動経路にはBun以外も含まれるため、Python ownerは独立した経路で検証する。
  return (
    matches.length === 1 &&
    classicProducerRegistered &&
    reviewedSplitRuntimeAssetTestCommands(context) !== undefined
  );
}
export function moonCacheOwnerCheckRecipe(context: ContractContext): string {
  return context.recipes.has(RUNTIME_ASSET_OTHER_RECIPE)
    ? RUNTIME_ASSET_OTHER_RECIPE
    : MOON_CACHE_RECIPE;
}
export function moonRootDagVerified(
  context: ContractContext,
  expected: z.infer<typeof moonOwnerAstResult>["schedulerTasks"],
  rootSource: string,
): boolean {
  if (!expected) return false;
  try {
    const moon = context.policy.moon;
    const project = moon?.project ?? "krr";
    const actual = moonStaticTaskProjection(rootSource, project, "runtime-asset-script-test");
    const names = Object.keys(expected)
      .filter((name) => name !== "unit-test")
      .sort();
    if (Object.keys(actual).sort().join("\0") !== names.join("\0")) return false;
    return (
      expected["unit-test"] !== undefined &&
      names.every((name) => moonOwnerTaskMatches(name, actual[name], expected[name])) &&
      moonCoverageSharesRootRun(
        rootSource,
        project,
        moonStaticTaskProjection(rootSource, project, "unit-test"),
      )
    );
  } catch {
    return false;
  }
}

function moonOwnerTaskMatches(
  name: string,
  actual: ReturnType<typeof moonStaticTaskProjection>[string] | undefined,
  expected: MoonOwnerSchedulerTask | undefined,
): boolean {
  if (!actual || !expected) return false;
  const expectedOptions = Object.entries(expected.options).sort();
  const actualOptions = Object.entries(actual.options).sort();
  const cacheLeafException =
    expected.options.cache === false &&
    ((name === "runtime-bundle-check" && actual.options.cache === true) ||
      (runtimeScriptCacheProducer(name) && actual.options.cache === "local")) &&
    JSON.stringify(expectedOptions.filter(([key]) => key !== "cache")) ===
      JSON.stringify(actualOptions.filter(([key]) => key !== "cache"));
  const leafMatches = moonOwnerLeafMatches(name, actual.leaf, expected.leaf);
  return (
    leafMatches &&
    actual.deps.join("\0") === expected.deps.join("\0") &&
    (cacheLeafException || JSON.stringify(actualOptions) === JSON.stringify(expectedOptions))
  );
}
