import { createHash } from "node:crypto";
import { compositeJob } from "./ci-action-sources";
import { type ContractPolicy, object, type SourceCodeContext } from "./graph-foundation";
import {
  ciCommands,
  ciStaticCommands,
  conditionalCiStaticStep,
  moonCommand,
} from "./graph-moon-barrier";
import { moonClosure, moonStaticLeaf } from "./graph-moon-validation";
import type { MoonTask } from "./graph-recipe-imports";
import { shellWords } from "./graph-shell-syntax";

export function ciStaticTasks(
  moon: NonNullable<ContractPolicy["moon"]>,
  job: Record<string, unknown> | undefined,
  commands: string[],
  tasks: Map<string, MoonTask>,
  read: SourceCodeContext["read"],
): Set<string> {
  const target = `${moon.project}:${moon.ciEntry ?? moon.entry}`;
  const staticCommands = ciStaticCommands(commands, target, read);
  const entryIndex = staticCommands.findIndex((command) =>
    moonCommand(shellWords(command), target),
  );
  if (entryIndex < 0) throw new Error("CI moon entry registration missing");
  const preflightIndex = staticCommands.indexOf("bun scripts/html/harness-contract-cli.ts");
  if (preflightIndex < 0 || preflightIndex >= entryIndex)
    throw new Error("CI contract preflight ordering missing");
  const upstreamSteps = job?.steps;
  if (
    Array.isArray(upstreamSteps) &&
    upstreamSteps.some((step) => conditionalCiStaticStep(step, target))
  )
    throw new Error("conditional CI static entry");
  const staticTasks = moonClosure(moon.ciEntry ?? moon.entry, tasks);
  for (const name of moon.ciRequiredStatic ?? []) {
    if (!staticTasks.has(name) || tasks.get(name)?.leaf !== moonStaticLeaf(name, moon))
      throw new Error(`CI static leaf missing: ${name}`);
  }
  return staticTasks;
}

export function ciDownstreamLeaves(
  moon: NonNullable<ContractPolicy["moon"]>,
  downstream: Record<string, unknown> | undefined,
  recipes: Map<string, string>,
): string[] {
  const needs = typeof downstream?.needs === "string" ? [downstream.needs] : downstream?.needs;
  if (!Array.isArray(needs) || !needs.includes(moon.ciJob))
    throw new Error("CI required static job dependency missing");
  const downstreamCommands = ciCommands(downstream);
  const leaves = downstreamCommands.flatMap((command) => {
    const words = shellWords(command);
    return words[0] === "just" && recipes.has(words[1] ?? "") ? [words[1] ?? ""] : [];
  });
  const firstHeavy = downstreamCommands.findIndex((command) => {
    const words = shellWords(command);
    return (
      (words[0] === "just" &&
        (moon.requiredHeavy.includes(words[1] ?? "") ||
          /(?:test|coverage|fidelity|interaction|package-check)$/.test(words[1] ?? ""))) ||
      (words[0] === "cargo" && ["build", "test", "run"].includes(words[1] ?? ""))
    );
  });
  for (const name of moon.ciBeforeHeavy ?? []) {
    const index = downstreamCommands.indexOf(`just ${name}`);
    if (index < 0 || firstHeavy < 0 || index >= firstHeavy)
      throw new Error(`CI static ordering missing: ${name}`);
  }
  return leaves;
}

export function ciMoonLeaves(
  moon: NonNullable<ContractPolicy["moon"]>,
  workflow: Record<string, unknown>,
  tasks: Map<string, MoonTask>,
  recipes: Map<string, string>,
  fullLeaves: string[],
  bridgeRecipe: string,
  read: SourceCodeContext["read"],
  errors: string[] = [],
): string[] {
  const jobs = object(workflow.jobs);
  const job = compositeJob(object(jobs?.[moon.ciJob]), read, { paths: [], commands: [], errors });
  const commands = ciCommands(job);
  if (!moon.downstreamJob) {
    const target = `${moon.project}:${moon.entry}`;
    if (
      commands.some((command) => moonCommand(shellWords(command), target)) ||
      commands.includes(`just ${bridgeRecipe}`)
    )
      return fullLeaves;
    throw new Error("CI moon entry registration missing");
  }
  const staticTasks = ciStaticTasks(moon, job, commands, tasks, read);
  const leaves = ciDownstreamLeaves(
    moon,
    compositeJob(object(jobs?.[moon.downstreamJob]), read, { paths: [], commands: [], errors }),
    recipes,
  );
  return [...leaves, ...[...staticTasks].flatMap((name) => tasks.get(name)?.leaf ?? [])];
}

export const MOON_TERMINAL_SOURCES = {
  "scripts/hooks/run_parallel_checks.py":
    "243154bf4192bb1e24f218fea13c53b43bc4a7c6a81c7220320a5d81c0152a90",
  "scripts/html/harness-contract-cli.ts":
    "4936fe8b6c50636ffada2938130fddea2bc8e4b68d1d9758a5ba4e87bb33aaf5",
} as const;

export function moonTerminalSourcesRegistered(
  policy: ContractPolicy,
  read: (name: string) => string | undefined,
  root: string,
): boolean {
  return (
    policy.localBridge.source === "scripts/hooks/run_parallel_checks.py" &&
    root.includes(policy.localBridge.source) &&
    Object.entries(MOON_TERMINAL_SOURCES).every(([name, digest]) => {
      const source = read(name);
      // checkout時のCRLFだけを正規化し、Windowsでも同じreview済み意味へ束縛する。
      return (
        source !== undefined &&
        createHash("sha256").update(source.replaceAll("\r\n", "\n")).digest("hex") === digest
      );
    })
  );
}

export function localMoonRegistered(
  policy: ContractPolicy,
  read: (name: string) => string | undefined,
  bridge: string,
  root: string,
  errors: string[],
): boolean {
  const moon = policy.moon;
  if (!moon) throw new Error("moon policy missing");
  if (moon.project === "krr" && moon.entry === "coverage") {
    const registered = moonTerminalSourcesRegistered(policy, read, root);
    if (!registered) errors.push("local terminal report producer binding differs");
    return registered;
  }
  const quoted = [...bridge.matchAll(/["']([^"'\n]+)["']/g)].map((match) => match[1] ?? "");
  const start = quoted.findIndex(
    (word, index) => word === "bun" && quoted[index + 1] === "run" && quoted[index + 2] === "moon",
  );
  const words = quoted.slice(start, start + 9);
  if (words[3] === "--concurrency" && words[4] === "exec") words.splice(4, 0, "JOBS");
  const registered =
    root.includes(policy.localBridge.source) &&
    start >= 0 &&
    bridge.includes("str(jobs)") &&
    moonCommand(words, `${moon.project}:${moon.entry}`);
  if (!registered) errors.push("local moon bridge entry missing");
  if (
    moon.downstreamJob &&
    (!bridge.includes('"scripts/html/harness-contract-cli.ts"') ||
      !bridge.includes("if preflight.returncode != 0:") ||
      !bridge.includes("return preflight.returncode") ||
      bridge.indexOf('"scripts/html/harness-contract-cli.ts"') > bridge.indexOf('"moon"'))
  )
    errors.push("local contract preflight missing");
  return registered;
}
