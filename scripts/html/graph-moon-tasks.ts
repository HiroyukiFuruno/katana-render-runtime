import { object } from "./graph-foundation";
import {
  validateRuntimeBundleFingerprint,
  validateRuntimeBundleInputs,
} from "./graph-moon-validation";
import type { MoonTask } from "./graph-recipe-imports";
import {
  moonDependencies,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
  runtimeUnusedLeafRunRecipe,
} from "./graph-recipe-imports";
import {
  nativeCoverageCacheTask,
  validateNativeCoverageCacheTask,
} from "./native-coverage-cache-contract";

export function moonTaskLeaf(task: Record<string, unknown>, name: string): string | undefined {
  if (task.command === "noop") return undefined;
  if (task.args !== undefined && (!Array.isArray(task.args) || task.args.length !== 0))
    throw new Error(`unsupported moon task arguments ${name}`);
  const command = task.command;
  if (
    !Array.isArray(command) ||
    (command.length !== 2 && command.length !== 3) ||
    command[0] !== "just" ||
    typeof command[1] !== "string" ||
    (command.length === 3 && typeof command[2] !== "string")
  )
    throw new Error(`unsupported moon task command ${name}`);
  return command[1];
}

export function validateRuntimeUnusedScriptProducerTask(
  config: Record<string, unknown>,
  name: string,
  task: Record<string, unknown>,
): void {
  validateRuntimeBundleTaskKeys(task);
  const options = object(task.options);
  if (options?.cache !== "local") throw new Error("runtime unused producer cache differs");
  const id = name.endsWith("-producer") ? name.slice(0, -"-producer".length) : "";
  if (
    !(RUNTIME_UNUSED_LEAF_IDS as readonly string[]).includes(id) &&
    !RUNTIME_QUALITY_LEAVES.some(([quality]) => quality === id)
  )
    throw new Error(`unknown runtime unused producer profile ${name}`);
  if (
    !Array.isArray(task.command) ||
    task.command.length !== 3 ||
    task.command[0] !== "just" ||
    task.command[1] !== runtimeUnusedLeafRunRecipe(id) ||
    task.command[2] !== id
  )
    throw new Error(`runtime unused producer command differs: ${id}`);
  const qualityInputs = object(config.tasks)?.["fmt-check"];
  const expectedInputs = object(qualityInputs)?.inputs;
  if (JSON.stringify(task.inputs) !== JSON.stringify(expectedInputs))
    throw new Error("runtime unused producer inputs differ");
  if (
    JSON.stringify(task.outputs) !==
    JSON.stringify([
      `tmp/quality/runtime-script-results/${id}.json`,
      `tmp/quality/runtime-script-results/${id}-current-group-001.xml`,
    ])
  )
    throw new Error("runtime unused producer outputs differ");
  if (
    JSON.stringify(task.checks) !==
    JSON.stringify([
      {
        check: "fingerprint",
        script: `just runtime-unused-script-cache-key ${id}`,
        hash: "stdout",
      },
    ])
  )
    throw new Error("runtime unused producer fingerprint differs");
}

export function moonTaskOptionsValid(
  name: string,
  options: Record<string, unknown>,
  nativeCache: boolean,
): boolean {
  return (
    options.allowFailure === false &&
    options.expectFailure === false &&
    options.runInCI === "always" &&
    options.shell === false &&
    (options.cache === false ||
      nativeCache ||
      (name === "runtime-bundle-check" && options.cache === true) ||
      ([...RUNTIME_UNUSED_LEAF_IDS, ...RUNTIME_QUALITY_LEAVES.map(([id]) => id)].some(
        (id) => name === `${id}-producer`,
      ) &&
        options.cache === "local"))
  );
}

export function moonTasks(config: Record<string, unknown>, project: string): Map<string, MoonTask> {
  const tasks = object(config.tasks);
  const defaults = object(config.taskOptions) ?? {};
  if (!tasks) throw new Error("moon tasks missing");
  return new Map(
    Object.entries(tasks).map(([name, value]) => {
      const task = object(value);
      if (!task) throw new Error(`invalid moon task ${name}`);
      if (task.options !== undefined && !object(task.options))
        throw new Error(`invalid moon task options ${name}`);
      const options: Record<string, unknown> = {
        allowFailure: false,
        expectFailure: false,
        ...defaults,
        ...object(task.options),
      };
      const nativeCache = nativeCoverageCacheTask(name, task);
      if (nativeCache) validateNativeCoverageCacheTask(config, name, task);
      if (name.endsWith("-producer")) validateRuntimeUnusedScriptProducerTask(config, name, task);
      if (!moonTaskOptionsValid(name, options, nativeCache))
        throw new Error(`unsafe moon task options ${name}`);
      if (name === "runtime-bundle-check") validateRuntimeBundleCacheTask(config, task);
      const normalized = moonDependencies(task.deps, name, project);
      const command = Array.isArray(task.command)
        ? task.command.filter((value): value is string => typeof value === "string")
        : [];
      return [name, { deps: normalized, leaf: moonTaskLeaf(task, name), options, command }];
    }),
  );
}

export function validateRuntimeBundleCacheTask(
  config: Record<string, unknown>,
  task: Record<string, unknown>,
): void {
  validateRuntimeBundleTaskKeys(task);
  validateRuntimeBundleGlobalOptions(config);
  validateRuntimeBundleTaskOptions(task);
  validateRuntimeBundleCommand(task);
  validateRuntimeBundleInputs(task);
  validateRuntimeBundleFingerprint(task);
}

export function validateRuntimeBundleTaskKeys(task: Record<string, unknown>): void {
  const allowedTaskKeys = new Set(["command", "deps", "inputs", "outputs", "checks", "options"]);
  if (Object.keys(task).some((key) => !allowedTaskKeys.has(key)))
    throw new Error("runtime bundle cache task contains an unknown setting");
}

export function validateRuntimeBundleGlobalOptions(config: Record<string, unknown>): void {
  const defaults = object(config.taskOptions);
  if (defaults?.cache !== false || defaults?.runInCI !== "always" || defaults?.shell !== false)
    throw new Error("runtime bundle cache requires strict global task options");
}

export function validateRuntimeBundleTaskOptions(task: Record<string, unknown>): void {
  const options = object(task.options);
  if (!options || Object.keys(options).sort().join("\0") !== "cache" || options.cache !== true)
    throw new Error("runtime bundle cache task options changed");
}

export function validateRuntimeBundleCommand(task: Record<string, unknown>): void {
  if (
    !Array.isArray(task.command) ||
    task.command.length !== 2 ||
    task.command[0] !== "just" ||
    task.command[1] !== "runtime-bundle-check" ||
    (task.deps !== undefined && (!Array.isArray(task.deps) || task.deps.length !== 0))
  )
    throw new Error("runtime bundle cache command or dependencies changed");
}
