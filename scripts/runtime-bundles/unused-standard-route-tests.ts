import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectStandardUnusedGate, runStandardUnusedGate } from "./runtime-unused-check";
import { sequenceVmUnusedContext } from "./runtime-unused-contexts";
import { sequenceVmPaths, sharedSvgCaptureRoute } from "./runtime-unused-origin";
import { repositoryRoot } from "./unused-source-fixture";
import { standardGateFixture } from "./unused-standard-fixture";

export function unusedStandardRouteTests(): void {
  test("standard unused gate resolves the actual finite VM literal consumer", () => {
    const item = standardGateFixture("", "console.log(1);\n");
    for (const sourcePath of sequenceVmPaths) {
      const target = path.join(item.root, sourcePath);
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.copyFileSync(path.join(repositoryRoot, sourcePath), target);
    }
    const context = sequenceVmUnusedContext(item.root),
      run = item.collect(),
      result = inspectStandardUnusedGate(item.root, path.join(item.root, "tmp/semantic"), run, [
        context,
      ]);
    expect(result.counts.resolved).toBe(1);
    expect(result.lintAccepted).toBe(true);
    expect(result.rows[0]?.candidate?.symbol).toBe("katanaNormalizeSequenceActivationSvg");
    expect(result.rows[0]?.proofs[0]?.provenLive).toBe(true);
  });

  test.each([
    "missing alias",
    "replaced alias",
    "changed wrapper",
    "Bun lookup",
    "binary override",
  ])("standard unused gate rejects actual installed tool drift: %s", (kind) => {
    assertToolDriftRejected(kind);
  });

  for (const [name, consumer, producer] of [
    ["declaration only", "", "function candidate() {\n  return 1;\n}\n"],
    ["write only", "candidate = 1;\n", "function candidate() {\n  return 1;\n}\n"],
    [
      "shadow",
      "function shadow(candidate) {\n  return candidate();\n}\n",
      "function candidate() {\n  return 1;\n}\n",
    ],
    ["self only", "", "function candidate() {\n  return candidate();\n}\n"],
  ] as const)
    test(`standard unused gate keeps ${name} warnings`, () => {
      const item = standardGateFixture(consumer, producer),
        result = item.inspect(item.collect());
      expect(result.lintAccepted).toBe(false);
      expect(result.counts.resolved).toBe(0);
      expect(result.counts["declaration-only"]).toBeGreaterThan(0);
    });

  test("standard unused gate passes actual zero raw diagnostics without requiring consumer closure", () => {
    const item = standardGateFixture("", "console.log(1);\n"),
      result = runStandardUnusedGate(item.root, item.directory);
    expect(result.lintAccepted).toBe(true);
    expect(result.rawExitCode).toBe(0);
    expect(result.rows).toHaveLength(0);
    expect(result.groups).toHaveLength(0);
    expect(result.fullRuntimeAcceptance).toBe(false);
  });

  test("standard unused gate rejects stale shared SVG capture before running raw Biome", () => {
    const item = standardGateFixture("", "console.log(1);\n");
    const binding = sharedSvgCaptureRoute[2];
    if (!binding) throw new Error("missing shared SVG capture binding");
    fs.mkdirSync(item.directory, { recursive: true });
    fs.appendFileSync(
      path.join(item.root, binding.sourcePath),
      "\n// stale shared capture source\n",
    );

    expect(() => runStandardUnusedGate(item.root, item.directory)).toThrow(
      `changed/missing shared SVG consumer: ${binding.sourcePath}`,
    );
    expect(fs.existsSync(path.join(item.directory, "raw-biome.json"))).toBe(false);
  });

  test("standard unused gate never resolves actual nonunused formatting/error diagnostics", () => {
    const item = standardGateFixture("candidate();\n", "function candidate(){return 1}\n"),
      run = item.collect(),
      result = item.inspect(run);
    expect(run.exitCode).toBe(1);
    expect(result.lintAccepted).toBe(false);
    expect(result.counts["other-diagnostic"]).toBeGreaterThan(0);
  });

  test("standard unused gate keeps unsupported current source warning unknown", () => {
    const item = standardGateFixture(),
      run = item.collect(),
      result = inspectStandardUnusedGate(item.root, path.join(item.root, "tmp/semantic"), run, []);
    expect(result.lintAccepted).toBe(false);
    expect(result.counts.unknown).toBe(1);
  });
}

function assertToolDriftRejected(kind: string): void {
  const item = standardGateFixture(undefined, undefined, true),
    run = item.collect(),
    alias = path.join(item.root, "node_modules/.bin/biome"),
    originalPath = process.env.PATH,
    originalOverride = process.env.BIOME_BINARY;
  try {
    if (kind === "missing alias" || kind === "replaced alias") fs.renameSync(alias, `${alias}.old`);
    if (kind === "replaced alias") fs.writeFileSync(alias, "changed executable\n");
    if (kind === "changed wrapper")
      fs.appendFileSync(
        path.join(item.root, "node_modules/@biomejs/biome/bin/biome"),
        "\n// drift\n",
      );
    if (kind === "Bun lookup") {
      const selected = path.join(item.root, "bin");
      fs.mkdirSync(selected);
      fs.symlinkSync(process.execPath, path.join(selected, "bun"));
      process.env.PATH = `${selected}${path.delimiter}${originalPath ?? ""}`;
    }
    if (kind === "binary override") process.env.BIOME_BINARY = "unknown-biome";
    expect(() => item.inspect(run)).toThrow();
  } finally {
    if (originalPath === undefined) delete process.env.PATH;
    else process.env.PATH = originalPath;
    if (originalOverride === undefined) delete process.env.BIOME_BINARY;
    else process.env.BIOME_BINARY = originalOverride;
  }
}
