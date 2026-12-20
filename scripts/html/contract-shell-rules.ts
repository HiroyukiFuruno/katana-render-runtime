import { expect, test } from "bun:test";
import { z } from "zod";
import { currentMoonConfig } from "./contract-moon-config";
import { moonStaticTaskProjection } from "./harness-contract-graph";

export function contractShellRules(): void {
  test.each([
    ["coverage", "coverage-result-check", ["unit-test"]],
    [
      "performance-coverage-acceptance",
      "performance-coverage-result-check",
      ["performance-coverage"],
    ],
  ])("native coverage caches keep %s validator uncached", (entry, leaf, dependencies) => {
    const tasks = moonStaticTaskProjection(JSON.stringify(currentMoonConfig()), "krr", entry);
    expect(tasks["performance-coverage"]?.options.cache).toBe("local");
    expect(tasks[entry]?.options.cache).toBe(false);
    expect(tasks[entry]?.leaf).toBe(leaf);
    expect(tasks[entry]?.deps).toEqual(dependencies);
    if (entry === "coverage") {
      expect(tasks["unit-test"]?.options.cache).toBe("local");
      expect(tasks["unit-test"]?.deps).toEqual(["performance-coverage"]);
    }
  });

  test.each([
    ["options", { cache: true }],
    ["outputs", []],
    ["checks", []],
    ["inputs", []],
    ["deps", []],
    ["env", { COVERAGE_MIN_LINES: "99" }],
  ])("native coverage cache rejects altered %s", (field, value) => {
    for (const name of ["unit-test", "performance-coverage"]) {
      const config = currentMoonConfig();
      const tasks = z.record(z.string(), z.unknown()).parse(config.tasks);
      const task = z.record(z.string(), z.unknown()).parse(tasks[name]);
      task[String(field)] = value;
      tasks[name] = task;
      config.tasks = tasks;
      expect(() => moonStaticTaskProjection(JSON.stringify(config), "krr", "coverage")).toThrow();
    }
  });
}
