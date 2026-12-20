import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { changeMoon, moonFixture } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractMoonInputs(): void {
  test.each([
    "python-lint",
    "python-typecheck",
    "duplication-check",
    "owned-validation-contract-check",
  ])("rejects omitted static leaf %s", (name) => {
    const snapshot = moonFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks.static) tasks.static.deps = tasks.static.deps.filter((dep) => dep !== name);
    });
    expect(checkHarnessContract(snapshot)).toContain(`moon static leaf missing: ${name}`);
  });

  test("rejects optional/wait dependency shapes and allow-failure options", () => {
    const snapshot = moonFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks["html-test"]) tasks["html-test"].deps = [{ target: "static", type: "wait" }];
    });
    expect(
      checkHarnessContract(snapshot).some((error) =>
        error.includes("non-required moon dependency"),
      ),
    ).toBe(true);
    changeMoon(snapshot, (tasks) => {
      if (tasks["html-test"]) {
        tasks["html-test"].deps = ["static"];
        tasks["html-test"].options = { allowFailure: true };
      }
    });
    expect(
      checkHarnessContract(snapshot).some((error) => error.includes("unsafe moon task options")),
    ).toBe(true);
  });

  test("rejects CI leaf-only registration rather than assuming same-entry execution", () => {
    const snapshot = moonFixture();
    replaceSources(snapshot, {
      [snapshot.policy.ciWorkflow]: "jobs:\n  test:\n    steps:\n      - run: just html-test\n",
    });
    expect(checkHarnessContract(snapshot)).toContain("CI moon entry registration missing");
  });

  test("accepts managed Python only with both fixed-version static recipes in the graph", () => {
    const snapshot = moonFixture();
    snapshot.declaredCode = ["scripts/html/managed.py"];
    snapshot.tracked.add("scripts/html/managed.py");
    expect(checkHarnessContract(snapshot)).toEqual([]);
    const currentJustfile = snapshot.read("Justfile") ?? "";
    replaceSources(snapshot, {
      Justfile: currentJustfile.replace(
        'HTML_PERFORMANCE_TYPING_PATH := "scripts/release/typings"',
        'HTML_PERFORMANCE_TYPING_PATH := "scripts/release/other-typings"',
      ),
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "Python Ruff + strict type check registration unavailable: scripts/html/managed.py",
    );
    replaceSources(snapshot, { Justfile: currentJustfile });
    replaceSources(snapshot, {
      Justfile: snapshot.read("Justfile")?.replace("mypy --strict scripts", "mypy scripts") ?? "",
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "Python Ruff + strict type check registration unavailable: scripts/html/managed.py",
    );
  });
}
