import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { combinedCoverageFaults, combinedCoverageMoonFixture } from "./contract-coverage-combined";
import { localCoverageMoonFixture } from "./contract-coverage-root";
import { changeMoon, type TestMoonTask } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";
import {
  justRecipes,
  moonProjectionClosure,
  moonStaticTaskProjection,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
} from "./harness-contract-graph";

export function contractCoverageLeaves(): void {
  test.each(combinedCoverageFaults)("combined coverage contract rejects %s", (_fault, mutate) => {
    const snapshot = combinedCoverageMoonFixture();
    mutate(snapshot);
    expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
  });

  test.each([
    ["CARGO override", "CARGO={{quote(CARGO)}}", "CARGO=cargo"],
    ["bounded build jobs missing", "CARGO_BUILD_JOBS={{quote(JOBS)}} ", ""],
    ["bounded build jobs changed", "CARGO_BUILD_JOBS={{quote(JOBS)}}", "CARGO_BUILD_JOBS=1"],
    ["thread override", "TEST_THREADS={{quote(TEST_THREADS)}}", "TEST_THREADS=1"],
    ["repo override", '--repo "{{REPO_ROOT}}"', '--repo "tmp/repo"'],
  ])("root coverage delegation rejects %s", (_name, before, after) => {
    const snapshot = combinedCoverageMoonFixture();
    const justfile = snapshot.read("Justfile") ?? "";
    const recipe = justRecipes(justfile).get("root-test-and-coverage") ?? "";
    const bodyStart = recipe.indexOf("\n");
    expect(bodyStart).toBeGreaterThanOrEqual(0);
    const recipeBody = recipe.slice(bodyStart + 1);
    expect(recipeBody).toContain(before);
    expect(justfile).toContain(recipeBody);
    const changedBody = recipeBody.replace(before, after);
    expect(changedBody).not.toBe(recipeBody);
    const changedJustfile = justfile.replace(recipeBody, changedBody);
    expect(changedJustfile).not.toBe(justfile);
    expect(justRecipes(changedJustfile).get("root-test-and-coverage")).toBe(
      recipe.replace(before, after),
    );
    replaceSources(snapshot, { Justfile: changedJustfile });
    expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
  });

  test("local coverage entry preserves static barrier and required heavy closure", () => {
    const snapshot = localCoverageMoonFixture();
    expect(checkHarnessContract(snapshot)).toEqual([]);
    const projection = moonStaticTaskProjection(snapshot.read("moon.yml") ?? "", "krr", "coverage");
    expect(moonProjectionClosure("performance-coverage", projection).has("unit-test")).toBe(false);
    expect(moonProjectionClosure("coverage", projection).has("performance-coverage")).toBe(true);
    expect(snapshot.graph.localRecipes?.has("performance-harness-coverage")).toBe(true);
    expect(snapshot.graph.localRecipes?.has("html-test")).toBe(true);
    expect(snapshot.graph.local.has("scripts/html/main.ts")).toBe(true);
    expect(snapshot.graph.local.has("scripts/quality/owned-validation-contract.ts")).toBe(true);
    const justfile = snapshot.read("Justfile") ?? "";
    expect(justfile).toContain(
      "performance-harness-coverage:\n    CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/hooks/run_locked_command.py --performance-coverage",
    );
    expect(justfile).toMatch(/\[private\]\s*\nperformance-harness-coverage-run:/);
  });

  test.each([
    [
      "automation contract aggregate differs",
      (tasks: Record<string, TestMoonTask>) => {
        const aggregate = tasks["automation-contract-test"];
        if (!aggregate) throw new Error("automation aggregate task missing");
        aggregate.deps = aggregate.deps?.filter((name) => name !== "automation-hooks-test");
      },
    ],
    [
      "automation contract leaf differs: automation-hooks-test",
      (tasks: Record<string, TestMoonTask>) => {
        const leaf = tasks["automation-hooks-test"];
        if (!leaf) throw new Error("automation hooks task missing");
        leaf.deps = [];
      },
    ],
  ] as const)("automation contract rejects %s", (error, mutate) => {
    const snapshot = localCoverageMoonFixture();
    changeMoon(snapshot, mutate);
    expect(checkHarnessContract(snapshot)).toContain(error);
  });

  test.each(RUNTIME_UNUSED_LEAF_IDS)(
    "runtime unused leaf rejects incorrect runner selection: %s",
    (id) => {
      const snapshot = localCoverageMoonFixture();
      changeMoon(snapshot, (tasks) => {
        const task = tasks[`${id}-producer`];
        if (!task) throw new Error(`runtime unused task missing: ${id}`);
        task.command = ["just", "runtime-unused-script-producer-run", id];
      });
      expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
    },
  );

  test.each(RUNTIME_QUALITY_LEAVES)(
    "runtime quality leaf preserves fixed verification and source: %s",
    (id, source) => {
      const snapshot = localCoverageMoonFixture();
      expect(checkHarnessContract(snapshot)).toEqual([]);
      expect(snapshot.graph.local.has(source)).toBe(true);
      changeMoon(snapshot, (tasks) => {
        const task = tasks[`${id}-producer`];
        if (!task) throw new Error(`runtime quality task missing: ${id}`);
        task.command = ["just", "runtime-unused-script-verify-run", "unreviewed"];
      });
      expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
    },
  );
}
