import { expect } from "bun:test";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { withModulePackage } from "./contract-base-fixtures";
import {
  type TerminalFixture,
  type TerminalReport,
  terminalTimestamp,
} from "./contract-terminal-types";
import { moonRunContract } from "./harness-contract-cli";

export function withTerminalFixture(
  action: (fixture: TerminalFixture) => void,
  entry: "coverage" | "runtime-bundle-check" = "coverage",
): void {
  withModulePackage((root) => {
    const repository = path.resolve(import.meta.dir, "../..");
    const authority = moonRunContract(repository).inputSha256;
    for (const name of Object.keys(authority)) {
      const destination = path.join(root, name);
      fs.mkdirSync(path.dirname(destination), { recursive: true });
      fs.writeFileSync(destination, fs.readFileSync(path.join(repository, name)));
    }
    expect(Bun.spawnSync(["git", "init", "--quiet"], { cwd: root }).exitCode).toBe(0);
    // 隔離fixtureの履歴に、ユーザーの署名・hook設定を持ち込まない。
    expect(
      Bun.spawnSync(
        [
          "git",
          "-c",
          "user.name=Moon Contract Unit",
          "-c",
          "user.email=unit@example.invalid",
          "-c",
          "commit.gpgsign=false",
          "-c",
          "core.hooksPath=",
          "commit",
          "--allow-empty",
          "--quiet",
          "-m",
          "Moon contract fixture",
        ],
        { cwd: root },
      ).exitCode,
    ).toBe(0);
    const git = Bun.spawnSync(["git", "--no-replace-objects", "rev-parse", "HEAD"], { cwd: root });
    expect(git.exitCode).toBe(0);
    const head = git.stdout.toString().trim();
    const contract = moonRunContract(root, entry);
    const order: string[] = [];
    const visit = (name: string): void => {
      if (order.includes(name)) return;
      const task = contract.tasks[name];
      if (!task) throw new Error("terminal fixture task is missing");
      task.deps.forEach(visit);
      order.push(name);
    };
    visit(entry);
    const base = BigInt(Date.now()) * 1_000_000n;
    const report: TerminalReport = {
      status: "completed",
      context: {
        initialTargets: [`krr:${entry}`],
        primaryTargets: [`krr:${entry}`],
        affected: null,
        passthroughArgs: [],
        targetStates: Object.fromEntries(
          order.map((name) => [`krr:${name}`, { state: "passed", hash: "1".repeat(64) }]),
        ),
      },
      actions: order.map((name, index) => ({
        status: "passed",
        allowFailure: false,
        expectFailure: false,
        nodeIndex: index,
        node: {
          action: "run-task",
          params: {
            target: `krr:${name}`,
            args: [],
            env: {},
            interactive: false,
            persistent: false,
          },
        },
        startedAt: terminalTimestamp(base + BigInt(index + 1) * 10_000n),
        finishedAt: terminalTimestamp(base + BigInt(index + 1) * 10_000n + 1000n),
        operations: [
          {
            status: "passed",
            meta:
              contract.tasks[name]?.leaf === null
                ? { type: "no-operation" }
                : { type: "task-execution", exitCode: 0 },
          },
        ],
      })),
    };
    action({
      root,
      contract,
      report,
      request: {
        schema: 1,
        entry,
        preflightText: JSON.stringify({
          schema: 1,
          staticContractOnly: true,
          errors: [],
          moonRunContract: contract,
        }),
        reportText: "",
        reportSha256: "",
        inputSha256Before: { ...contract.inputSha256 },
        inputSha256After: { ...contract.inputSha256 },
        headBefore: head,
        headAfter: head,
        startedNs: String(base),
        finishedNs: String(base + 1_000_000n),
        reportMtimeNs: String(base + 999999n),
      },
    });
  });
}

export function terminalRequest(fixture: TerminalFixture) {
  const reportText = fixture.request.reportText || JSON.stringify(fixture.report);
  return {
    ...fixture.request,
    reportText,
    reportSha256:
      fixture.request.reportSha256 || createHash("sha256").update(reportText).digest("hex"),
  };
}
