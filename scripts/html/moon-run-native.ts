import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { type MoonTaskAction, taskAction } from "./moon-run-reports";
import type { MoonRunContract } from "./moon-run-schema";
import { nativeCoverageCacheTask } from "./native-coverage-cache-contract";

export function nativeCoverageProducerForTarget(
  contract: MoonRunContract,
  target: string,
): "root" | "performance" | undefined {
  const name =
    target === "krr:unit-test"
      ? "unit-test"
      : target === "krr:performance-coverage"
        ? "performance-coverage"
        : undefined;
  if (!name) return undefined;
  const expected = name === "unit-test" ? "root-test-and-coverage" : "performance-harness-coverage";
  const task = contract.tasks[name];
  if (!task || task.leaf !== expected || task.options.cache !== "local") return undefined;
  if (!nativeCoverageCacheTask(name, { command: ["just", expected] })) return undefined;
  const aggregate = contract.tasks.coverage;
  const root = contract.tasks["unit-test"];
  if (
    contract.entry !== "coverage" ||
    aggregate?.leaf !== "coverage-result-check" ||
    aggregate.options.cache !== false ||
    aggregate.deps.join("\0") !== "unit-test" ||
    root?.deps.join("\0") !== "performance-coverage"
  )
    return undefined;
  return name === "unit-test" ? "root" : "performance";
}

export function validateNativeCachedProducers(
  root: string,
  actions: Map<string, MoonTaskAction>,
  producers: Set<"root" | "performance">,
): void {
  if (producers.size === 0) return;
  if (actions.get("krr:coverage")?.status !== "passed")
    throw new Error("cached native coverage requires an uncached aggregate validation");
  for (const producer of producers) validateNativeCoverageReceipt(root, producer);
}

type Producer = "root" | "performance";

export function validateReceiptOutput(stdout: string, producer: Producer): void {
  const rows = stdout.split(/\r?\n/).filter((line) => line.trimStart().startsWith("{"));
  const [row] = rows;
  if (!row || rows.length !== 1) throw new Error("expected a single coverage receipt");
  z.strictObject({
    schema: z.literal("krr-native-local-coverage-collection-receipt-v2"),
    valid: z.literal(true),
    cacheable: z.literal(true),
    producer: z.literal(producer),
  }).parse(JSON.parse(row));
}

function reportStamp(root: string, file: string): bigint | undefined {
  if (!fs.existsSync(file)) return undefined;
  const info = fs.lstatSync(file, { bigint: true });
  if (!info.isFile() || fs.realpathSync(file) !== file || !file.startsWith(root + path.sep))
    throw new Error("external Moon receipt report");
  return info.mtimeNs;
}

function validateReceiptAction(file: string, target: string): void {
  const { actions } = z
    .looseObject({
      status: z.literal("completed"),
      actions: z.tuple([taskAction]),
    })
    .parse(JSON.parse(fs.readFileSync(file, "utf8")));
  const [action] = actions;
  const last = action.operations.findLast((operation) => operation.meta.type === "task-execution");
  if (
    action.node.params.target !== target ||
    action.status !== "passed" ||
    !last ||
    last.status !== "passed" ||
    !z.looseObject({ exitCode: z.literal(0) }).safeParse(last.meta).success
  )
    throw new Error("expected an uncached successful coverage receipt check");
}

function validateNativeCoverageReceipt(root: string, producer: Producer): void {
  // 同じMoon環境で作成元・実行条件・実測値を照合する。ciは主検査のrunReportを上書きしない。
  const target = `receipts:validate-${producer}-receipt`;
  const file = path.join(root, ".moon/cache/ciReport.json");
  const before = reportStamp(root, file);
  const result = Bun.spawnSync(["bun", "run", "moon", "ci", target, "--no-actions", "--stdin"], {
    cwd: root,
    // 入れ子の実行でも、親の作業場所ではなく検証対象にレポートを生成する。
    env: { ...process.env, MOON_WORKSPACE_ROOT: root },
    stdin: Buffer.from("scripts/quality/receipts/moon.yml\n"),
    stdout: "pipe",
    stderr: "pipe",
  });
  if (result.exitCode !== 0) {
    const stderr = result.stderr.toString("utf8").slice(-2048);
    throw new Error(
      `local native coverage receipt validation failed: ${producer}; actualExit=${result.exitCode}; stderr=${stderr}`,
    );
  }
  const after = reportStamp(root, file);
  if (after === undefined || after === before) throw new Error("stale Moon receipt report");
  validateReceiptAction(file, target);
  validateReceiptOutput(result.stdout.toString("utf8"), producer);
}
