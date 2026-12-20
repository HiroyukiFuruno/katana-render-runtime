import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { splitCiFixture } from "./contract-ci-fixtures";
import { changeMoon } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractMoonPrerequisites(): void {
  test.each([
    ["missing ancestor", "moon cheap static barrier bypass: lint"],
    ["optional ancestor", "non-required moon dependency lint"],
    ["wait ancestor", "non-required moon dependency lint"],
    ["allow failure", "unsafe moon task options source-static"],
    ["expected failure", "unsafe moon task options source-static"],
    ["cycle", "moon dependency cycle lint"],
    ["self barrier", "moon cheap static barrier bypass: lint"],
  ] as const)("rejects %s", (kind, expected) => {
    const snapshot = splitCiFixture();
    changeMoon(snapshot, (tasks) => {
      const lint = tasks.lint;
      const cheap = tasks["source-static"];
      if (!lint || !cheap) throw new Error("cheap static fixture tasks missing");
      switch (kind) {
        case "missing ancestor":
          lint.deps = [];
          break;
        case "optional ancestor":
          lint.deps = [{ target: "source-static", type: "optional" }];
          break;
        case "wait ancestor":
          lint.deps = [{ target: "source-static", type: "wait" }];
          break;
        case "allow failure":
          cheap.options = { allowFailure: true };
          break;
        case "expected failure":
          cheap.options = { expectFailure: true };
          break;
        case "cycle":
          cheap.deps.push("lint");
          break;
        case "self barrier":
          if (!snapshot.policy.moon) throw new Error("Moon fixture policy missing");
          snapshot.policy.moon.ciEntry = "lint";
          break;
      }
    });
    expect(checkHarnessContract(snapshot).some((error) => error.includes(expected))).toBe(true);
  });

  test("accepts both prerequisites while format remains independent of cheap static", () => {
    const snapshot = splitCiFixture();
    changeMoon(snapshot, (tasks) => {
      tasks["fmt-check"] = { command: "noop", deps: [] };
      if (!tasks.lint) throw new Error("lint fixture task missing");
      tasks.lint.deps = ["fmt-check", "source-static"];
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test("the actual Cargo analysis chain runs AST before Clippy after cheap static", () => {
    const config = z
      .object({
        taskOptions: z.object({
          cache: z.literal(false),
          runInCI: z.literal("always"),
          shell: z.literal(false),
        }),
        tasks: z.record(
          z.string(),
          z.object({
            command: z.union([z.string(), z.array(z.string())]),
            deps: z.array(z.string()).optional(),
          }),
        ),
      })
      .parse(Bun.YAML.parse(fs.readFileSync(path.join(import.meta.dir, "../../moon.yml"), "utf8")));
    expect(config.tasks.lint?.deps).toEqual(["ast-lint"]);
    expect(config.tasks["ast-lint"]?.deps).toEqual(["fmt-check", "source-static"]);
    expect(config.tasks["dependency-leak"]?.deps).toEqual(["lint"]);
    expect(config.tasks["fmt-check"]?.command).toEqual(["just", "fmt-check"]);
    expect(config.tasks["fmt-check"]?.deps).toBeUndefined();
    expect(config.tasks.static?.deps).toEqual(["source-static", "dependency-leak"]);
    expect(config.tasks["source-static"]?.command).toBe("noop");
    expect(config.taskOptions).toEqual({ cache: false, runInCI: "always", shell: false });
  });
}
