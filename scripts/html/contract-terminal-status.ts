import { type TerminalFixture, terminalAction } from "./contract-terminal-types";

export const terminalStatusCases: Array<[string, (fixture: TerminalFixture) => void, boolean]> = [
  ["synthetic completed exact closure", () => {}, true],
  ...["failed", "skipped", "cached", "cached-from-remote"].map(
    (status): [string, (fixture: TerminalFixture) => void, boolean] => [
      `dependency ${status}`,
      (fixture) => {
        terminalAction(fixture).status = status;
      },
      false,
    ],
  ),
  [
    "expected failure exit one",
    (fixture) => {
      const action = terminalAction(fixture);
      action.expectFailure = true;
      action.operations = [{ status: "passed", meta: { type: "task-execution", exitCode: 1 } }];
    },
    false,
  ],
  [
    "target state skipped",
    (fixture) => {
      fixture.report.context.targetStates[terminalAction(fixture).node.params.target] = {
        state: "skipped",
      };
    },
    false,
  ],
  [
    "duplicate action",
    (fixture) => {
      fixture.report.actions.push(structuredClone(terminalAction(fixture)));
    },
    false,
  ],
  [
    "partial actions",
    (fixture) => {
      fixture.report.actions.pop();
    },
    false,
  ],
  [
    "hash operation only",
    (fixture) => {
      terminalAction(fixture).operations = [
        { status: "passed", meta: { type: "hash-generation" } },
      ];
    },
    false,
  ],
  [
    "non-approved leaf cached",
    (fixture) => {
      const action = terminalAction(fixture, "krr:coverage");
      action.status = "cached";
      action.operations = [
        { status: "passed", meta: { type: "hash-generation", hash: "1".repeat(64) } },
        { status: "cached", meta: { type: "task-execution" } },
      ];
    },
    false,
  ],
  [
    "noop is execution",
    (fixture) => {
      const action = fixture.report.actions.find(
        (action) => fixture.contract.tasks[action.node.params.target.slice(4)]?.leaf === null,
      );
      if (!action) throw new Error("noop fixture is missing");
      action.operations = [{ status: "passed", meta: { type: "task-execution", exitCode: 0 } }];
    },
    false,
  ],
  [
    "auxiliary operation tail",
    (fixture) => {
      terminalAction(fixture).operations.push({
        status: "skipped",
        meta: { type: "hash-generation" },
      });
    },
    true,
  ],
];
