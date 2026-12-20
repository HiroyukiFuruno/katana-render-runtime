import { createHash } from "node:crypto";
import type { ContractPolicy, SourceCodeContext } from "./graph-foundation";
import { object } from "./graph-foundation";
import {
  moonClosure,
  moonHeavyLeaf,
  moonHostEvidenceOrder,
  moonStaticLeaf,
} from "./graph-moon-validation";
import type { MoonTask } from "./graph-recipe-imports";
import {
  RUNTIME_UNUSED_LEAF_IDS,
  RUNTIME_UNUSED_REGRESSION_TESTS,
  runtimeUnusedLeafRunRecipe,
} from "./graph-recipe-imports";

export function moonRuntimeUnusedProfileVerified(
  id: string,
  index: number,
  tasks: Map<string, MoonTask>,
  recipes: Map<string, string>,
  errors: string[],
): void {
  const test = RUNTIME_UNUSED_REGRESSION_TESTS[index];
  const producer = tasks.get(`${id}-producer`);
  const previous =
    index === 0
      ? "runtime-classic-generation-evidence"
      : `${RUNTIME_UNUSED_LEAF_IDS[index - 1]}-producer`;
  if (!producer || !test || !previous) {
    errors.push(`runtime unused profile missing: ${id}`);
    return;
  }
  if (producer.deps.join("\0") !== previous)
    errors.push(`runtime unused producer dependency differs: ${id}`);
  if (producer.command.join("\0") !== `just\0${runtimeUnusedLeafRunRecipe(id)}\0${id}`)
    errors.push(`runtime unused producer command differs: ${id}`);
  if (recipes.get(`${id}-run`)?.trim() !== `bun test --path-ignore-patterns 'tmp/**' ./${test}`)
    errors.push(`runtime unused leaf recipe differs: ${id}`);
}

export function biomeBootstrapDispatchVerified(recipes: ReadonlyMap<string, string>): boolean {
  return (
    recipes.get("biome")?.trim() === "bun run moon exec krr:biome" &&
    recipes
      .get("biome-run")
      ?.trim()
      .split("\n")
      .map((line) => line.trim())
      .join("\n") ===
      'bun scripts/runtime-bundles/runtime-rust-facts-host.ts verify {{quote(REPO_ROOT)}} {{quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json")}}\nbun scripts/runtime-bundles/runtime-unused-check.ts --gate'
  );
}

export function moonBarrier(
  policy: NonNullable<ContractPolicy["moon"]>,
  tasks: Map<string, MoonTask>,
  errors: string[],
  rust: ContractPolicy["rust"],
): Set<string> {
  const reachable = moonClosure(policy.entry, tasks);
  const staticTasks = moonClosure(policy.barrier, tasks);
  for (const name of policy.requiredStatic) {
    if (!staticTasks.has(name) || tasks.get(name)?.leaf !== moonStaticLeaf(name, policy))
      errors.push(`moon static leaf missing: ${name}`);
  }
  for (const name of policy.requiredHeavy) {
    const task = tasks.get(name);
    if (!reachable.has(name) || !moonHeavyTaskIsValid(name, task))
      errors.push(`moon heavy leaf missing: ${name}`);
    else if (!moonClosure(name, tasks).has(policy.barrier))
      errors.push(`moon static barrier bypass: ${name}`);
  }
  moonHostEvidenceOrder(policy, tasks, errors);
  // staticへの合流だけでは、共有Cargo出力を使うlintの先行開始を防げない。
  if (
    rust &&
    policy.ciEntry &&
    (policy.ciEntry === rust.lintRecipe || !moonClosure(rust.lintRecipe, tasks).has(policy.ciEntry))
  )
    errors.push(`moon cheap static barrier bypass: ${rust.lintRecipe}`);
  return reachable;
}

export function moonHeavyTaskIsValid(name: string, task: MoonTask | undefined): boolean {
  return name === "runtime-asset-script-test"
    ? task?.leaf === "runtime-asset-script-aggregate-run"
    : task?.leaf === moonHeavyLeaf(name);
}

export function moonCommand(words: string[], target: string): boolean {
  const start = words[0] === "moon" ? 1 : words.slice(0, 3).join(" ") === "bun run moon" ? 3 : -1;
  if (start < 0) return false;
  const args = words.slice(start);
  if (args[0] === "--concurrency") args.splice(0, 2);
  return (
    args.join("\0") === ["exec", target, "--on-failure", "continue", "--no-actions"].join("\0")
  );
}

export function ciCommands(job: Record<string, unknown> | undefined): string[] {
  const steps = Array.isArray(job?.steps) ? job.steps : [];
  if (
    !job ||
    job["continue-on-error"] ||
    /always\(|failure\(|cancelled\(/.test(String(job.if ?? ""))
  )
    throw new Error("unsafe/missing CI job");
  return steps.flatMap((value) => {
    const step = object(value);
    if (typeof step?.run !== "string") return [];
    if (step["continue-on-error"] || /always\(|failure\(|cancelled\(/.test(String(step.if ?? ""))) {
      if (
        /^(?:just\s|bun run moon\s|moon\s|bun scripts\/html\/harness-contract-cli|cargo (?:build|test|run)\s)/m.test(
          step.run,
        ) ||
        step.run.includes("python3 scripts/hooks/full_check_admission.py ")
      )
        throw new Error("unsafe CI run step");
      return [];
    }
    return step.run
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
  });
}

export const CI_ADMISSION_PREFLIGHT =
  "python3 scripts/hooks/full_check_admission.py --run-preflight";

export const CI_ADMISSION_ENTRY =
  "python3 scripts/hooks/full_check_admission.py --run-source-static";

export function ciStaticCommands(
  commands: string[],
  target: string,
  read: SourceCodeContext["read"],
): string[] {
  if (target !== "krr:source-static" || !commands.includes(CI_ADMISSION_ENTRY)) return commands;
  const source = read("scripts/hooks/full_check_admission.py");
  if (
    source === undefined ||
    createHash("sha256").update(source.replaceAll("\r\n", "\n")).digest("hex") !==
      "16bf232ff29f4c8bf5e4bc90fa733a9c9829581f4000808a35ec4c3e259481ff"
  )
    throw new Error("CI admission wrapper binding differs");
  const equivalent = new Map([
    [CI_ADMISSION_PREFLIGHT, "bun scripts/html/harness-contract-cli.ts"],
    [
      CI_ADMISSION_ENTRY,
      "bun run moon --concurrency 3 exec krr:source-static --on-failure continue --no-actions",
    ],
  ]);
  return commands.map((command) => equivalent.get(command) ?? command);
}

export function conditionalCiStaticStep(value: unknown, target: string): boolean {
  const step = object(value);
  if (!step || step.if === undefined || typeof step.run !== "string") return false;
  const command = step.run.trim();
  return command.includes(target) || [CI_ADMISSION_ENTRY, CI_ADMISSION_PREFLIGHT].includes(command);
}
