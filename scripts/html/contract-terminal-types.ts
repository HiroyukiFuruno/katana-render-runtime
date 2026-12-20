import type { moonRunContract } from "./harness-contract-cli";

export type TerminalAction = {
  status: string;
  allowFailure: boolean;
  expectFailure: boolean;
  nodeIndex: number;
  node: {
    action: string;
    params: {
      target: string;
      args: string[];
      env: Record<string, string>;
      interactive: boolean;
      persistent: boolean;
    };
  };
  startedAt: string;
  finishedAt: string;
  operations: Array<{ status: string; meta: { type: string; exitCode?: number; hash?: string } }>;
};

export type TerminalReport = {
  status: string;
  context: {
    initialTargets: string[];
    primaryTargets: string[];
    affected: null;
    passthroughArgs: string[];
    targetStates: Record<string, { state: string; hash?: string }>;
  };
  actions: TerminalAction[];
};

export type TerminalFixture = {
  root: string;
  contract: ReturnType<typeof moonRunContract>;
  report: TerminalReport;
  request: {
    schema: number;
    entry?: "coverage" | "runtime-bundle-check";
    preflightText: string;
    reportText: string;
    reportSha256: string;
    inputSha256Before: ReturnType<typeof moonRunContract>["inputSha256"];
    inputSha256After: ReturnType<typeof moonRunContract>["inputSha256"];
    headBefore: string;
    headAfter: string;
    startedNs: string;
    finishedNs: string;
    reportMtimeNs: string;
  };
};

export function terminalTimestamp(ns: bigint): string {
  return `${new Date(Number(ns / 1_000_000_000n) * 1000).toISOString().slice(0, 19)}.${String(ns % 1_000_000_000n).padStart(9, "0")}`;
}

export function terminalAction(fixture: TerminalFixture, target?: string): TerminalAction {
  const action = target
    ? fixture.report.actions.find((action) => action.node.params.target === target)
    : fixture.report.actions[0];
  if (!action) throw new Error("terminal fixture action is missing");
  return action;
}
