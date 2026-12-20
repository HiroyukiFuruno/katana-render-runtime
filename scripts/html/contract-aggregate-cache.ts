import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { terminalRequest, withTerminalFixture } from "./contract-terminal-fixture";
import { terminalAction } from "./contract-terminal-types";
import { verifyMoonRun } from "./harness-contract-cli";
import { moonStaticTaskProjection } from "./harness-contract-graph";
import { MOON_QUALITY_INPUTS } from "./moon-quality-inputs";

export function contractAggregateCache(): void {
  test("native local cache hit requires the uncached aggregate and a physical current receipt", () => {
    withTerminalFixture((fixture) => {
      const action = terminalAction(fixture, "krr:unit-test");
      action.status = "cached";
      const targetHash = fixture.report.context.targetStates[action.node.params.target]?.hash;
      if (!targetHash) throw new Error("native cached target hash is missing");
      action.operations = [
        { status: "cached", meta: { type: "hash-generation", hash: targetHash } },
        { status: "cached", meta: { type: "output-hydration" } },
      ];
      expect(() => verifyMoonRun(fixture.root, terminalRequest(fixture))).toThrow(
        "local native coverage receipt validation failed: root",
      );
    });
  });

  test("native local cache hit is rejected when aggregate validation is cached", () => {
    withTerminalFixture((fixture) => {
      const producer = terminalAction(fixture, "krr:unit-test");
      producer.status = "cached";
      const targetHash = fixture.report.context.targetStates[producer.node.params.target]?.hash;
      if (!targetHash) throw new Error("native cached target hash is missing");
      producer.operations = [
        { status: "cached", meta: { type: "hash-generation", hash: targetHash } },
        { status: "cached", meta: { type: "output-hydration" } },
      ];
      const aggregate = terminalAction(fixture, "krr:coverage");
      aggregate.status = "cached";
      aggregate.operations = [
        { status: "cached", meta: { type: "hash-generation", hash: "1".repeat(64) } },
        { status: "cached", meta: { type: "output-hydration" } },
      ];
      expect(() => verifyMoonRun(fixture.root, terminalRequest(fixture))).toThrow(
        "cached Moon action is not authorized by the selected leaf contract",
      );
    });
  });

  test("runtime bundle named entry binds the one cache-enabled fingerprint leaf", () => {
    const source = fs.readFileSync(path.join(import.meta.dir, "../../moon.yml"), "utf8");
    const config = Bun.YAML.parse(source) as {
      tasks: Record<string, Record<string, unknown>>;
    };
    const projection = moonStaticTaskProjection(source, "krr", "runtime-bundle-check");
    expect(Object.keys(projection)).toEqual(["runtime-bundle-check"]);
    expect(projection["runtime-bundle-check"]).toMatchObject({
      deps: [],
      leaf: "runtime-bundle-check",
      options: {
        cache: true,
        shell: false,
        allowFailure: false,
        expectFailure: false,
        runInCI: "always",
      },
    });
    expect(config.tasks["runtime-bundle-check"]?.inputs).toEqual([
      "**/*",
      "!/docs/quality-gate-improvement-tasks.md",
      "!/tmp/**",
      "!/.moon/cache/**",
      "!/target/**",
      "!/crates/katana-render-runtime/target/**",
      "!**/.ruff_cache/**",
      "!**/.mypy_cache/**",
      "!**/.pytest_cache/**",
      "!**/__pycache__/**",
      "!/tests/fixtures/quality-cache/.moon/cache/**",
      "!/tests/fixtures/quality-cache/.outputs/**",
    ]);

    const candidate = structuredClone(config);
    const runtimeTask = candidate.tasks["runtime-bundle-check"];
    if (!runtimeTask) throw new Error("runtime bundle task missing");
    runtimeTask.checks = [
      {
        check: "fingerprint",
        script: "bun scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts",
        hash: "stdout",
      },
    ];
    runtimeTask.options = { cache: false };
    expect(() =>
      moonStaticTaskProjection(JSON.stringify(candidate), "krr", "runtime-bundle-check"),
    ).toThrow("runtime bundle cache task options changed");

    runtimeTask.options = { cache: true };
    runtimeTask.inputs = ["**/*", "!/tmp/**", "!/.moon/cache/**"];
    expect(() =>
      moonStaticTaskProjection(JSON.stringify(candidate), "krr", "runtime-bundle-check"),
    ).toThrow("runtime bundle cache inputs changed");
    const ledgerExclusion = "!/docs/quality-gate-improvement-tasks.md";
    const outputExclusion = "!/tests/fixtures/quality-cache/.outputs/**";
    const bytecodeExclusion = "!**/__pycache__/**";
    const invalidInputProjections = [
      MOON_QUALITY_INPUTS.filter((input) => input !== ledgerExclusion),
      [
        MOON_QUALITY_INPUTS[0],
        "!/docs/**",
        ...MOON_QUALITY_INPUTS.slice(1).filter((input) => input !== ledgerExclusion),
      ],
      MOON_QUALITY_INPUTS.filter((input) => input !== outputExclusion),
      MOON_QUALITY_INPUTS.filter((input) => input !== bytecodeExclusion),
    ];
    for (const inputs of invalidInputProjections) {
      runtimeTask.inputs = inputs;
      expect(() =>
        moonStaticTaskProjection(JSON.stringify(candidate), "krr", "runtime-bundle-check"),
      ).toThrow("runtime bundle cache inputs changed");
    }
    runtimeTask.inputs = config.tasks["runtime-bundle-check"]?.inputs;
    runtimeTask.checks = [{ check: "unknown", script: "true", hash: "stdout" }];
    expect(() =>
      moonStaticTaskProjection(JSON.stringify(candidate), "krr", "runtime-bundle-check"),
    ).toThrow("runtime bundle cache fingerprint check changed");

    const otherTask = candidate.tasks.lint;
    if (!otherTask) throw new Error("lint task missing");
    otherTask.options = { cache: true };
    expect(() =>
      moonStaticTaskProjection(JSON.stringify(candidate), "krr", "runtime-bundle-check"),
    ).toThrow("unsafe moon task options lint");
  });
}
