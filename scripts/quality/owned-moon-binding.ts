import {
  moonProjectionClosure,
  moonStaticTaskProjection,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
  RUNTIME_UNUSED_VERIFY_RUN_RECIPE,
} from "../html/harness-contract-graph";
import { add, type ContractContext } from "./owned-context";
import {
  MOON_CACHE_FIXTURE,
  MOON_CACHE_OWNER,
  MOON_CACHE_OWNER_AST,
  MOON_CACHE_RECIPE,
} from "./owned-input-paths";
import {
  moonCacheFixtureInputsRegistered,
  moonCacheOwnerCheckRecipe,
  moonFixtureSourceVerified,
  moonOwnerCommandRegistered,
  moonRootDagVerified,
} from "./owned-moon-dag";
import { moonOwnerAstBinding } from "./owned-parser-binding";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";

export function runtimeScriptCacheProducer(name: string): boolean {
  if (!name.endsWith("-producer")) return false;
  const id = name.slice(0, -"-producer".length);
  return (
    RUNTIME_UNUSED_LEAF_IDS.some((name) => name === id) ||
    RUNTIME_QUALITY_LEAVES.some(([name]) => name === id)
  );
}

export function moonOwnerLeafMatches(
  name: string,
  actual: string | null,
  expected: string | null,
): boolean {
  if (!name.endsWith("-producer")) return actual === expected;
  if (!runtimeScriptCacheProducer(name)) return actual === expected;
  const selected = RUNTIME_UNUSED_VERIFY_RUN_RECIPE;
  return actual === selected && expected === selected;
}

export function moonCoverageSharesRootRun(
  source: string,
  project: string,
  unitTasks: ReturnType<typeof moonStaticTaskProjection>,
): boolean {
  try {
    const coverage = moonStaticTaskProjection(source, project, "coverage");
    const rootTask = unitTasks["unit-test"];
    const coverageTask = coverage.coverage;
    const performanceTask = coverage["performance-coverage"];
    if (
      rootTask?.leaf !== "root-test-and-coverage" ||
      rootTask.deps.join("\0") !== "performance-coverage" ||
      rootTask.options.cache !== "local" ||
      !moonProjectionClosure("unit-test", unitTasks).has("runtime-asset-script-test") ||
      coverageTask?.leaf !== "coverage-result-check" ||
      coverageTask.deps.join("\0") !== "unit-test" ||
      coverageTask.options.cache !== false ||
      performanceTask?.leaf !== "performance-harness-coverage" ||
      performanceTask.deps.join("\0") !== "check\0heavy-native" ||
      moonProjectionClosure("performance-coverage", coverage).has("unit-test")
    )
      return false;
    const chain: Record<string, string> = {
      "runtime-package-asset-check": "runtime-asset-script-test",
      "runtime-bundle-package-check": "runtime-package-asset-check",
      "html-runtime-package-check": "runtime-bundle-package-check",
      "plantuml-runtime-package-check": "html-runtime-package-check",
      "heavy-native": "plantuml-runtime-package-check",
    };
    return (
      Object.entries(chain).every(
        ([task, dependency]) => coverage[task]?.deps.join("\0") === dependency,
      ) && coverage["unit-test"]?.leaf === "root-test-and-coverage"
    );
  } catch {
    return false;
  }
}

export function moonCacheFixtureBinding(
  context: ContractContext,
): OwnedValidationReport["moonCacheFixture"] {
  const inputsRegistered = moonCacheFixtureInputsRegistered(context);
  const fixtureSource = context.read(MOON_CACHE_FIXTURE);
  const ownerSource = context.read(MOON_CACHE_OWNER);
  const ownerAstSource = context.read(MOON_CACHE_OWNER_AST);
  const rootConfig = context.policy.moon?.config ?? "moon.yml";
  const rootSource = context.read(rootConfig);
  const ownerAst = inputsRegistered ? moonOwnerAstBinding(context.root, ownerSource) : undefined;
  const ownerAstVerified = ownerAst !== undefined;
  const rootDagVerified = moonRootDagVerified(
    context,
    ownerAst?.schedulerTasks ?? null,
    rootSource,
  );
  if (!rootDagVerified)
    add(
      context,
      "moon-cache-fixture-root-dag-unverified",
      context.policy.moon?.config ?? "moon.yml",
    );
  const ownerVerified = inputsRegistered && ownerAstVerified && rootDagVerified;
  const fixtureVerified = moonFixtureSourceVerified(fixtureSource);
  if (!ownerVerified)
    add(context, "moon-cache-fixture-owner-unverified", MOON_CACHE_FIXTURE, MOON_CACHE_OWNER);
  if (!fixtureVerified)
    add(context, "moon-cache-fixture-input-unverified", MOON_CACHE_FIXTURE, MOON_CACHE_OWNER);

  const ownerCommandPresent = moonOwnerCommandRegistered(context);
  if (!ownerCommandPresent)
    add(context, "moon-cache-fixture-owner-command-unverified", "Justfile", MOON_CACHE_RECIPE);
  const ownerCheckRecipe = moonCacheOwnerCheckRecipe(context);
  const localCheckRegistered =
    ownerVerified &&
    fixtureVerified &&
    ownerCommandPresent &&
    (context.localRecipes?.has(ownerCheckRecipe) ?? false);
  const ciCheckRegistered =
    ownerVerified &&
    fixtureVerified &&
    ownerCommandPresent &&
    (context.ciRecipes?.has(ownerCheckRecipe) ?? false);
  if (!localCheckRegistered)
    add(context, "moon-cache-fixture-owner-unregistered", MOON_CACHE_RECIPE, "local");
  if (!ciCheckRegistered)
    add(context, "moon-cache-fixture-owner-unregistered", MOON_CACHE_RECIPE, "CI");
  const binding: OwnedValidationReport["moonCacheFixture"] = {
    path: MOON_CACHE_FIXTURE,
    owner: MOON_CACHE_OWNER,
    ownerAstHelper: MOON_CACHE_OWNER_AST,
    ownerAstContract: "moon-owner-host-evidence-barrier-v3",
    fixtureSha256: sha(fixtureSource),
    ownerSha256: sha(ownerSource),
    ownerAstHelperSha256: sha(ownerAstSource),
    rootConfig,
    rootConfigSha256: sha(rootSource),
    fixtureVerified,
    ownerVerified,
    ownerAstVerified,
    rootDagVerified,
    localCheckRegistered,
    ciCheckRegistered,
  };
  context.moonCacheFixtureBinding = binding;
  return binding;
}
