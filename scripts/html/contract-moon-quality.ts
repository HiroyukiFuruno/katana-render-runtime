import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { changeCi, splitCiFixture } from "./contract-ci-fixtures";
import { changeMoon, moonFixture } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractMoonQuality(): void {
  test.each([
    "scripts/quality/duplication-check.ts",
    "scripts/build/validate.ts",
    "crates/renderer/src/runtime.ts",
  ])("rejects an untracked invoked source under a managed code root: %s", (name) => {
    const snapshot = moonFixture();
    snapshot.tracked.delete(name);
    replaceSources(snapshot, {
      [name]: "export const validation = true;",
      Justfile:
        snapshot
          .read("Justfile")
          ?.replace("bun scripts/quality/duplication-check.ts", `bun ${name}`) ?? "",
    });
    expect(snapshot.graph.local.has(name)).toBe(true);
    expect(snapshot.graph.ci.has(name)).toBe(true);
    expect(checkHarnessContract(snapshot)).toContain(`untracked code: ${name}`);
  });

  test("checks static coverage for invoked managed code outside HTML", () => {
    const snapshot = moonFixture();
    snapshot.biomeIncludes = ["scripts/html/**/*.ts"];
    snapshot.typeIncludes = ["scripts/html/**/*.ts"];
    const errors = checkHarnessContract(snapshot);
    expect(errors).toContain("lint scope missing: scripts/quality/duplication-check.ts");
    expect(errors).toContain("type scope missing: scripts/quality/duplication-check.ts");
  });

  test.each(["redirected", "noop"])("rejects a required heavy leaf changed to %s", (change) => {
    const snapshot = moonFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks["html-test"])
        tasks["html-test"].command = change === "noop" ? "noop" : ["just", "lint"];
    });
    expect(checkHarnessContract(snapshot)).toContain("moon heavy leaf missing: html-test");
  });

  test("observes CI source-static job success dependency and actual downstream leaves", () => {
    expect(checkHarnessContract(splitCiFixture())).toEqual([]);
  });

  test.each(["needs", "entry", "preflight", "ordering", "always", "continue", "conditional"])(
    "rejects unsafe split CI registration: %s",
    (fault) => {
      const snapshot = splitCiFixture();
      changeCi(snapshot, (jobs) => {
        const upstream = jobs["static-quality"];
        const downstream = jobs.test;
        if (!upstream || !downstream) throw new Error("fixture CI jobs missing");
        const step = upstream.steps[1];
        if (!step) throw new Error("fixture static entry missing");
        switch (fault) {
          case "needs":
            downstream.needs = "unrelated";
            break;
          case "entry":
            step.run = `echo ${step.run}`;
            break;
          case "preflight":
            upstream.steps.reverse();
            break;
          case "ordering":
            downstream.steps.reverse();
            break;
          case "always":
            downstream.if = "always()";
            break;
          case "continue":
            step["continue-on-error"] = true;
            break;
          case "conditional":
            step.if = "false";
            break;
        }
      });
      expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
    },
  );

  test("does not grant unexecuted CI heavy leaves from local moon reachability", () => {
    const snapshot = splitCiFixture();
    changeCi(snapshot, (jobs) => {
      if (jobs.test) jobs.test.steps = [{ run: "just lint" }, { run: "cargo build" }];
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "CI registration missing: scripts/html/main.ts",
    );
  });

  test("rejects missing CI source-static leaf", () => {
    const snapshot = splitCiFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks["source-static"]) tasks["source-static"].deps = ["biome"];
    });
    expect(checkHarnessContract(snapshot)).toContain("CI static leaf missing: typecheck");
  });

  test("rejects missing CI owned-validation static leaf", () => {
    const snapshot = splitCiFixture();
    changeMoon(snapshot, (tasks) => {
      if (tasks["source-static"])
        tasks["source-static"].deps = tasks["source-static"].deps.filter(
          (dependency) => dependency !== "owned-validation-contract-check",
        );
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "CI static leaf missing: owned-validation-contract-check",
    );
  });

  test.each(["local", "ci"])(
    "rejects the owned-validation gate redirected to a different leaf in %s",
    (registration) => {
      const snapshot = registration === "ci" ? splitCiFixture() : moonFixture();
      changeMoon(snapshot, (tasks) => {
        const task = tasks["owned-validation-contract-check"];
        if (task) task.command = ["just", "duplication-check"];
      });
      expect(checkHarnessContract(snapshot)).toContain(
        registration === "ci"
          ? "CI static leaf missing: owned-validation-contract-check"
          : "moon static leaf missing: owned-validation-contract-check",
      );
    },
  );
}
