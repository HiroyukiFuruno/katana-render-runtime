import {
  moonProjectionClosure,
  moonStaticTaskProjection,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
  RUNTIME_UNUSED_VERIFY_RUN_RECIPE,
} from "../html/harness-contract-graph";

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
