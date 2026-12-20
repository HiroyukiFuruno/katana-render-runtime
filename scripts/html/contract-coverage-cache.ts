import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { replaceSources } from "./contract-base-fixtures";
import { localCoverageMoonFixture } from "./contract-coverage-root";
import { changeMoon } from "./contract-moon-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { moonStaticTaskProjection } from "./harness-contract-graph";

export function contractCoverageCache(): void {
  test.each(["root before performance", "artifact producer after root"])(
    "local coverage route rejects %s ordering",
    (mutation) => {
      const snapshot = localCoverageMoonFixture();
      changeMoon(snapshot, (tasks) => {
        if (mutation === "root before performance") {
          const root = tasks["unit-test"];
          if (!root) throw new Error("fixture root coverage task missing");
          root.deps = ["runtime-asset-script-test"];
          return;
        }
        const coverage = tasks.coverage;
        if (!coverage) throw new Error("fixture coverage task missing");
        tasks["late-artifact-cleanup"] = {
          command: ["just", "capacity-clean"],
          deps: ["unit-test"],
        };
        coverage.deps = ["unit-test", "late-artifact-cleanup"];
      });
      if (mutation === "root before performance") {
        expect(() =>
          moonStaticTaskProjection(snapshot.read("moon.yml") ?? "", "krr", "coverage"),
        ).toThrow();
        return;
      }
      const errors = checkHarnessContract(snapshot);
      expect(errors).toContain("moon coverage aggregation must follow root coverage directly");
    },
  );

  test.each(["old bridge", "old entry", "noop coverage", "redirected coverage", "barrier bypass"])(
    "local coverage route rejects %s",
    (kind) => {
      const snapshot = localCoverageMoonFixture();
      if (kind === "old bridge")
        replaceSources(snapshot, {
          [snapshot.policy.localBridge.source]:
            snapshot
              .read(snapshot.policy.localBridge.source)
              ?.replace("krr:coverage", "krr:check") ?? "",
        });
      else if (kind === "old entry") {
        if (!snapshot.policy.moon) throw new Error("fixture moon policy missing");
        snapshot.policy.moon.entry = "check";
        replaceSources(snapshot, {});
      } else
        changeMoon(snapshot, (tasks) => {
          const coverage = tasks.coverage;
          if (!coverage) throw new Error("fixture coverage task missing");
          if (kind === "barrier bypass") coverage.deps = ["static"];
          else coverage.command = kind === "noop coverage" ? "noop" : ["just", "html-test"];
        });
      expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
    },
  );

  test("actual local bridge and policy select coverage after all shared Cargo consumers", () => {
    const root = path.resolve(import.meta.dir, "../..");
    const policy = z
      .object({
        moon: z.object({ entry: z.literal("coverage"), requiredHeavy: z.array(z.string()) }),
      })
      .parse(
        JSON.parse(
          fs.readFileSync(path.join(root, "scripts/html/harness-contract-policy.json"), "utf8"),
        ),
      );
    const config = z
      .object({
        tasks: z.object({
          coverage: z.object({
            command: z.tuple([z.literal("just"), z.literal("coverage-result-check")]),
            deps: z.tuple([z.literal("unit-test")]),
          }),
          "unit-test": z.object({ deps: z.tuple([z.literal("performance-coverage")]) }),
          check: z.object({ deps: z.array(z.string()) }),
        }),
      })
      .parse(Bun.YAML.parse(fs.readFileSync(path.join(root, "moon.yml"), "utf8")));
    expect(policy.moon.requiredHeavy).toContain("coverage");
    expect(config.tasks.coverage).toEqual({
      command: ["just", "coverage-result-check"],
      deps: ["unit-test"],
    });
    expect(config.tasks["unit-test"]?.deps).toEqual(["performance-coverage"]);
    expect(config.tasks.check?.deps).toContain("heavy-native");
    const bridge = fs.readFileSync(path.join(root, "scripts/hooks/run_parallel_checks.py"), "utf8");
    expect(bridge).toContain('"krr:coverage"');
    expect(bridge).not.toContain('"krr:check"');
    const justfile = fs.readFileSync(path.join(root, "Justfile"), "utf8");
    expect(justfile).toContain("just performance-harness-coverage");
    expect(justfile).toContain("python3 scripts/release/native_coverage_local_aggregate.py");
    expect(justfile).toContain("--coverage-domain performance-baseline");
    expect(justfile).toContain("--coverage-domain performance-candidate");
  });
}
