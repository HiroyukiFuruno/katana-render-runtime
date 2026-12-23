import type { z } from "zod";
import { nativeCoverageProducerForTarget, validateNativeCachedProducers } from "./moon-run-native";
import {
  completedReport,
  type MoonTaskAction,
  timestampNs,
  validateTaskAction,
} from "./moon-run-reports";
import type { MoonRunContract } from "./moon-run-schema";
import {
  runtimeBundleCacheActionAuthorized,
  validateRuntimeBundleCacheManifest,
} from "./moon-runtime-bundle";

export function validateCompletedReport(
  raw: unknown,
  contract: MoonRunContract,
  root: string,
  startedNs: bigint,
  finishedNs: bigint,
): void {
  const report = completedReport.parse(raw);
  const targets = Object.keys(contract.tasks)
    .map((name) => `krr:${name}`)
    .sort();
  const selected = `krr:${contract.entry}`;
  validateReportTargetSet(report, targets, selected);
  const actions = validateReportActions(report, contract, root, targets, startedNs, finishedNs);
  validateReportDependencyOrder(contract.tasks, actions);
}

function validateReportActions(
  report: z.infer<typeof completedReport>,
  contract: MoonRunContract,
  root: string,
  targets: string[],
  startedNs: bigint,
  finishedNs: bigint,
): Map<string, MoonTaskAction> {
  const actions = new Map<string, MoonTaskAction>();
  const indices = new Set<number>();
  const nativeCachedProducers = new Set<"root" | "performance">();
  for (const action of report.actions) {
    const target = action.node.params.target;
    const task = contract.tasks[target.replace(/^krr:/, "")];
    if (!targets.includes(target) || !task || actions.has(target) || indices.has(action.nodeIndex))
      throw new Error(`unknown or duplicate Moon task action: ${target}`);
    const targetState = report.context.targetStates[target];
    if (targetState?.state !== "passed") throw new Error(`Moon target did not pass: ${target}`);
    const nativeProducer = validateOneReportAction(
      action,
      task,
      target,
      contract,
      root,
      targetState.hash,
      startedNs,
      finishedNs,
    );
    if (action.status === "cached" && nativeProducer) nativeCachedProducers.add(nativeProducer);
    actions.set(target, action);
    indices.add(action.nodeIndex);
  }
  if ([...actions.keys()].sort().join("\0") !== targets.join("\0"))
    throw new Error("Moon task actions differ from the coverage closure");
  validateNativeCachedProducers(root, actions, nativeCachedProducers);
  return actions;
}

function validateOneReportAction(
  action: MoonTaskAction,
  task: MoonRunContract["tasks"][string],
  target: string,
  contract: MoonRunContract,
  root: string,
  targetHash: string,
  startedNs: bigint,
  finishedNs: bigint,
): "root" | "performance" | undefined {
  const nativeProducer = nativeCoverageProducerForTarget(contract, target);
  const allowCached =
    runtimeBundleCacheActionAuthorized(contract, target) || nativeProducer !== undefined;
  validateTaskAction(action, task, targetHash, allowCached, startedNs, finishedNs);
  if (action.status === "cached" && runtimeBundleCacheActionAuthorized(contract, target))
    validateRuntimeBundleCacheManifest(root, targetHash);
  return action.status === "cached" ? nativeProducer : undefined;
}

function validateReportDependencyOrder(
  tasks: MoonRunContract["tasks"],
  actions: Map<string, MoonTaskAction>,
): void {
  for (const [name, task] of Object.entries(tasks)) {
    const consumer = actions.get(`krr:${name}`);
    if (!consumer) throw new Error(`missing Moon consumer: ${name}`);
    for (const dependency of task.deps) {
      const parent = actions.get(`krr:${dependency}`);
      if (!parent || timestampNs(parent.finishedAt) > timestampNs(consumer.startedAt))
        throw new Error(`Moon dependency order changed: ${dependency} -> ${name}`);
    }
  }
}

function validateReportTargetSet(
  report: z.infer<typeof completedReport>,
  targets: string[],
  selected: string,
): void {
  if (
    Object.keys(report.context.targetStates).sort().join("\0") !== targets.join("\0") ||
    report.context.initialTargets[0] !== selected ||
    report.context.primaryTargets[0] !== selected
  )
    throw new Error("Moon target states differ from the selected closure");
}
