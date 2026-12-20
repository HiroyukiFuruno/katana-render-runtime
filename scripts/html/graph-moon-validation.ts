import type { ContractPolicy } from "./graph-foundation";
import { object } from "./graph-foundation";
import { moonTasks } from "./graph-moon-tasks";
import type { MoonSchedulerTask, MoonTask } from "./graph-recipe-imports";
import { yamlRecord } from "./graph-recipe-imports";
import { MOON_QUALITY_INPUTS } from "./moon-quality-inputs";

export function validateRuntimeBundleInputs(task: Record<string, unknown>): void {
  const expectedInputs = MOON_QUALITY_INPUTS;
  if (!Array.isArray(task.inputs) || task.inputs.join("\0") !== expectedInputs.join("\0"))
    throw new Error("runtime bundle cache inputs changed");
  if (task.outputs !== undefined && (!Array.isArray(task.outputs) || task.outputs.length !== 0))
    throw new Error("runtime bundle cache outputs must remain empty");
}

export function validateRuntimeBundleFingerprint(task: Record<string, unknown>): void {
  const checks = task.checks;
  if (
    !Array.isArray(checks) ||
    checks.length !== 1 ||
    !object(checks[0]) ||
    Object.keys(object(checks[0]) ?? {})
      .sort()
      .join("\0") !== "check\0hash\0script" ||
    object(checks[0])?.check !== "fingerprint" ||
    object(checks[0])?.script !==
      "bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts" ||
    object(checks[0])?.hash !== "stdout"
  )
    throw new Error("runtime bundle cache fingerprint check changed");
}

export function moonClosureFromDependencies(
  name: string,
  dependencies: (name: string) => string[] | undefined,
  stack: string[] = [],
): Set<string> {
  if (stack.includes(name)) throw new Error(`moon dependency cycle ${name}`);
  const taskDependencies = dependencies(name);
  if (!taskDependencies) throw new Error(`missing moon task ${name}`);
  return new Set([
    name,
    ...taskDependencies.flatMap((dep) => [
      ...moonClosureFromDependencies(dep, dependencies, [...stack, name]),
    ]),
  ]);
}

export function moonClosure(
  name: string,
  tasks: Map<string, MoonTask>,
  stack: string[] = [],
): Set<string> {
  return moonClosureFromDependencies(name, (taskName) => tasks.get(taskName)?.deps, stack);
}

export function moonProjectionClosure(
  name: string,
  tasks: Record<string, MoonSchedulerTask>,
): Set<string> {
  return moonClosureFromDependencies(name, (taskName) => tasks[taskName]?.deps);
}

export function moonStaticTaskProjection(
  source: string,
  project: string,
  entry: string,
): Record<string, MoonSchedulerTask> {
  const tasks = moonTasks(yamlRecord(source), project);
  return Object.fromEntries(
    [...moonClosure(entry, tasks)].sort().map((name) => {
      const task = tasks.get(name);
      if (!task) throw new Error(`missing moon task ${name}`);
      return [
        name,
        { deps: [...new Set(task.deps)].sort(), leaf: task.leaf ?? null, options: task.options },
      ];
    }),
  );
}

export function moonBootstrapOrder(
  policy: NonNullable<ContractPolicy["moon"]>,
  tasks: Map<string, MoonTask>,
  errors: string[],
): void {
  const foundation = "source-static-foundation",
    capacity = "capacity-admission",
    bootstrap = "rust-facts-host-prebuild";
  const independent = (policy.ciRequiredStatic ?? []).filter(
    (name) => !["biome", capacity, bootstrap].includes(name),
  );
  const foundationTasks = moonClosure(foundation, tasks);
  for (const name of independent)
    if (!foundationTasks.has(name) || tasks.get(name)?.leaf !== name)
      errors.push(`moon foundation leaf missing: ${name}`);
  if (foundationTasks.has("biome") || foundationTasks.has(bootstrap))
    errors.push("moon foundation requires host-dependent static task");
  if (foundationTasks.has(capacity))
    errors.push("moon foundation requires capacity admission downstream");
  for (const [before, after] of [
    [foundation, capacity],
    [capacity, bootstrap],
    [bootstrap, "biome"],
    [foundation, "source-static"],
    ["biome", "source-static"],
    [bootstrap, "mathjax-owned-evidence"],
  ] as const)
    if (!tasks.get(after)?.deps.includes(before))
      errors.push(`moon host bootstrap order bypass: ${before} -> ${after}`);
}

export function moonHostEvidenceOrder(
  policy: NonNullable<ContractPolicy["moon"]>,
  tasks: Map<string, MoonTask>,
  errors: string[],
): void {
  if (!policy.requiredStatic.includes("rust-facts-host-prebuild")) return;
  moonBootstrapOrder(policy, tasks, errors);
  const sequence = [
    policy.barrier,
    "mathjax-owned-evidence",
    "runtime-asset-script-preflight",
    "runtime-classic-generation-evidence",
    "runtime-asset-script-test",
    "unit-test",
  ];
  for (let index = 1; index < sequence.length; index += 1) {
    const before = sequence[index - 1],
      after = sequence[index];
    if (!before || !after || !moonClosure(after, tasks).has(before))
      errors.push(`moon host evidence order bypass: ${before} -> ${after}`);
  }
}

export function moonStaticLeaf(name: string, policy: NonNullable<ContractPolicy["moon"]>): string {
  return name === "biome" && policy.requiredStatic.includes("rust-facts-host-prebuild")
    ? "biome-run"
    : name;
}

export function moonHeavyLeaf(name: string): string {
  const leaves: Record<string, string> = {
    "unit-test": "root-test-and-coverage",
    "performance-coverage": "performance-harness-coverage",
    coverage: "coverage-result-check",
  };
  return leaves[name] ?? name;
}
