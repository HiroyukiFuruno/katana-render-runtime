import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { createContext, runInContext } from "node:vm";
import { z } from "zod";
import { createUnusedBiomeConfiguration } from "./runtime-unused-check";
import { sequenceVmPaths } from "./runtime-unused-origin";
import { root } from "./runtime-unused-semantic-adapter_test_common";
import { sequenceVmFixture } from "./runtime-unused-semantic-adapter_test_sequence-fixture";

test("current physical sequence VM literal proves one actual same-symbol read", () => {
  const item = sequenceVmFixture(),
    prepared = item.prepare(),
    config = createUnusedBiomeConfiguration(root, item.directory);
  const rawReport = path.join(item.directory, "raw-biome.json");
  const child = Bun.spawnSync(
    [
      "bunx",
      "--no-install",
      "biome",
      "lint",
      `--config-path=${config}`,
      "--only=correctness/noUnusedVariables",
      "--error-on-warnings",
      "--max-diagnostics=none",
      "--reporter=json",
      `--reporter-file=${rawReport}`,
      path.join(item.selectedRoot, sequenceVmPaths[0]),
    ],
    { cwd: root, timeout: 5000 },
  );
  const actual = z
    .object({
      diagnostics: z.array(
        z.object({
          message: z.string(),
          location: z.object({
            start: z.object({ line: z.number(), column: z.number() }),
            end: z.object({ line: z.number(), column: z.number() }),
          }),
        }),
      ),
    })
    .parse(JSON.parse(fs.readFileSync(rawReport, "utf8")));
  expect(child.exitCode).toBe(1);
  const diagnostic = actual.diagnostics.find((item) =>
    item.message.includes("katanaNormalizeSequenceActivationSvg"),
  );
  expect(diagnostic?.location.start).toEqual(prepared.report.diagnostics[0]?.location.start);
  expect(diagnostic?.location.end).toEqual(prepared.report.diagnostics[0]?.location.end);
  const original = createContext({}),
    projected = createContext({});
  const source = prepared.selected.origin.raw.get(sequenceVmPaths[0]);
  if (!source) throw new Error("missing actual sequence VM producer");
  runInContext(source.code, original);
  const actualValue: unknown = runInContext("katanaNormalizeSequenceActivationSvg", original),
    projectedValue: unknown = runInContext(prepared.selected.origin.assembled, projected);
  expect(typeof actualValue).toBe("function");
  expect(typeof projectedValue).toBe("function");
  if (typeof actualValue !== "function" || typeof projectedValue !== "function")
    throw new Error("sequence VM projection did not return function");
  expect(projectedValue('<svg viewBox="0 0 10 10"></svg>')).toEqual(
    actualValue('<svg viewBox="0 0 10 10"></svg>'),
  );
  const result = prepared.run();
  expect(result.dispositions[0]?.provenLive).toBe(true);
  expect(result.dispositions[0]?.bindings[0]?.readCount).toBe(1);
  expect(result.semanticProcessCount).toBe(1);
  expect(result.scopeComplete).toBe(false);
  expect(result.accepted).toBe(false);
});
