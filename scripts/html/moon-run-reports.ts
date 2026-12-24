import { z } from "zod";
import { type moonTask, sha256 } from "./moon-run-schema";

const moonTimestamp = z.iso
  .datetime({ local: true })
  .regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z?$/);
const operation = z.looseObject({
  status: z.enum([
    "cached",
    "cached-from-remote",
    "failed",
    "invalid",
    "passed",
    "running",
    "skipped",
    "timed-out",
    "aborted",
  ]),
  meta: z.looseObject({ type: z.string(), hash: sha256.optional() }),
});
export const taskAction = z.looseObject({
  status: z.enum(["passed", "cached"]),
  allowFailure: z.literal(false),
  expectFailure: z.literal(false),
  error: z.never().optional(),
  nodeIndex: z.number().int().nonnegative(),
  node: z.looseObject({
    action: z.literal("run-task"),
    params: z.looseObject({
      target: z.string(),
      args: z.array(z.string()).length(0),
      env: z.record(z.string(), z.string()).refine((env) => Object.keys(env).length === 0),
      interactive: z.literal(false),
      persistent: z.literal(false),
    }),
  }),
  startedAt: moonTimestamp,
  finishedAt: moonTimestamp,
  operations: z.array(operation).min(1),
});
export const completedReport = z.looseObject({
  status: z.literal("completed"),
  context: z.looseObject({
    initialTargets: z.array(z.string()).length(1),
    primaryTargets: z.array(z.string()).length(1),
    affected: z.null(),
    passthroughArgs: z.array(z.string()).length(0),
    ignoredDependencies: z
      .record(z.string(), z.array(z.string()))
      .refine((deps) => Object.keys(deps).length === 0)
      .optional(),
    targetStates: z.record(
      z.string(),
      z.discriminatedUnion("state", [
        z.strictObject({ state: z.literal("passed"), hash: sha256 }),
        z.strictObject({ state: z.literal("passthrough") }),
      ]),
    ),
  }),
  actions: z.array(taskAction).min(1),
});

export type MoonTaskAction = z.infer<typeof taskAction>;

export function timestampNs(value: string): bigint {
  const withoutZone = moonTimestamp.parse(value).replace(/Z$/, "");
  const [seconds, fraction = ""] = withoutZone.split(".");
  if (!seconds) throw new Error("missing Moon timestamp seconds");
  return BigInt(Date.parse(`${seconds}Z`)) * 1_000_000n + BigInt(fraction.padEnd(9, "0"));
}

export function validateTaskAction(
  action: MoonTaskAction,
  task: z.infer<typeof moonTask>,
  targetHash: string,
  allowCached: boolean,
  startedNs: bigint,
  finishedNs: bigint,
): void {
  const started = timestampNs(action.startedAt);
  const finished = timestampNs(action.finishedAt);
  if (started < startedNs || finished < started || finished > finishedNs)
    throw new Error(`Moon task time is outside its invocation: ${action.node.params.target}`);
  const processKinds = [
    "no-operation",
    "output-hydration",
    "process-execution",
    "sync-operation",
    "task-execution",
  ];
  const final = [...action.operations].reverse().find((op) => processKinds.includes(op.meta.type));
  if (action.status === "cached") {
    validateCachedTaskAction(action, task, targetHash, allowCached, final);
    return;
  }
  if (final?.status !== "passed") throw new Error("Moon final task operation did not pass");
  const terminalMeta =
    task.leaf === null
      ? z.looseObject({ type: z.literal("no-operation") })
      : z.looseObject({ type: z.literal("task-execution"), exitCode: z.literal(0) });
  terminalMeta.parse(final.meta);
}

function validateCachedTaskAction(
  action: MoonTaskAction,
  task: z.infer<typeof moonTask>,
  targetHash: string,
  allowCached: boolean,
  final: MoonTaskAction["operations"][number] | undefined,
): void {
  if (
    !allowCached ||
    (task.options.cache !== true && task.options.cache !== "local") ||
    final?.status !== "cached"
  )
    throw new Error("cached Moon action is not authorized by the selected leaf contract");
  if (
    action.operations.some(
      (operation) => operation.status !== "passed" && operation.status !== "cached",
    )
  )
    throw new Error("cached Moon action contains a failed or skipped operation");
  if (final.meta.type !== "output-hydration" && final.meta.type !== "task-execution")
    throw new Error("unknown cached Moon terminal operation");
  const hashes = action.operations
    .filter((operation) => operation.meta.type === "hash-generation")
    .map((operation) => operation.meta.hash);
  if (hashes.length !== 1 || hashes[0] !== targetHash)
    throw new Error("cached Moon action hash differs from the current target state");
}
