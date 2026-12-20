import type { ContractPolicy } from "./graph-foundation";
import { moonTasks } from "./graph-moon-tasks";
import { type MoonSchedulerTask, type MoonTask, yamlRecord } from "./graph-recipe-imports";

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
