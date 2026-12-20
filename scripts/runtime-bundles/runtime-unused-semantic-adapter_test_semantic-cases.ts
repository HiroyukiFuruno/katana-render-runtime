import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  createUnusedBiomeConfiguration,
  runUnusedContextDiagnostics,
} from "./runtime-unused-check";
import { RuntimeUnusedOrigin } from "./runtime-unused-origin";
import { semanticContextPin } from "./runtime-unused-semantic-adapter";
import { root } from "./runtime-unused-semantic-adapter_test_common";
import { fixture } from "./runtime-unused-semantic-adapter_test_support";

test("real TypeScript 7 reference engine proves one exact UTF16 cross-fragment read without gate acceptance", () => {
  const result = fixture().run();
  expect(result.dispositions[0]?.provenLive).toBe(true);
  expect(result.dispositions[0]?.bindings[0]?.readCount).toBe(1);
  expect([
    result.accepted,
    result.scopeComplete,
    result.actualNative,
    result.actualBrowser,
    result.dispositions[0]?.deadProved,
  ]).toEqual([false, false, false, false, false]);
  expect(result.typescriptVersion).toBe("7.1.2");
});

test("real Biome nonBMP diagnostic binds its codepoint column to TS UTF16 span", () => {
  const item = fixture();
  const config = createUnusedBiomeConfiguration(root, item.directory);
  const result = runUnusedContextDiagnostics(
    root,
    item.directory,
    config,
    "producer",
    "/*😀*/ function candidate() { return 1; }",
  );
  expect(result.diagnostics.length).toBe(1);
  const actualReport = {
    summary: { errors: 0, warnings: 1, diagnosticsNotPrinted: 0 },
    diagnostics: result.diagnostics,
  };
  expect(item.run(item.manifest, actualReport, result.exit).dispositions[0]?.provenLive).toBe(true);
});

test("two real symbols in one realm use one Node semantic process", () => {
  const producer = "function candidate() { return 1; } function second() { return 2; }";
  const item = fixture("candidate(); second();", producer),
    code = item.context.origin.assembled;
  const first = item.manifest.candidates[0]?.bindings[0];
  if (!first) throw new Error("missing first grouped binding");
  first.reads.push(item.binding(code.lastIndexOf("candidate")));
  const declaration = item.binding(code.indexOf("second"), 6),
    read = item.binding(code.lastIndexOf("second"), 6);
  const {
    kind: _kind,
    occurrence: _occurrence,
    generatedStart: _start,
    generatedEnd: _end,
    ...raw
  } = declaration;
  item.manifest.candidates.push({
    diagnosticIndex: 1,
    symbol: "second",
    raw,
    bindings: [{ realm: "mermaid", stage: "assembled", declaration, reads: [read] }],
  });
  const result = runUnusedContextDiagnostics(
    root,
    item.directory,
    createUnusedBiomeConfiguration(root, item.directory),
    "producer",
    producer,
  );
  const inspected = item.run(
    item.manifest,
    {
      summary: { errors: 0, warnings: result.diagnostics.length, diagnosticsNotPrinted: 0 },
      diagnostics: result.diagnostics,
    },
    result.exit,
  );
  expect(inspected.semanticProcessCount).toBe(1);
  expect(inspected.dispositions.map((entry) => entry.provenLive)).toEqual([true, true]);
  const requests = fs
    .readdirSync(path.join(item.directory, "semantic"))
    .filter((name) => name.endsWith("-request.json"));
  expect(requests.length).toBe(1);
  const request = requests[0];
  if (!request) throw new Error("missing grouped request");
  expect(
    JSON.parse(fs.readFileSync(path.join(item.directory, "semantic", request), "utf8")).declarations
      .length,
  ).toBe(2);
});

test("output symlink fails before writing semantic evidence", () => {
  const item = fixture(),
    target = path.join(item.directory, "other");
  fs.mkdirSync(target);
  fs.symlinkSync(target, path.join(item.directory, "semantic"));
  expect(() => item.run()).toThrow("destination symlink");
  expect(fs.readdirSync(target)).toEqual([]);
});

test("current map mutation with recomputed manifest cannot reuse cached old Origin mapping", () => {
  const item = fixture();
  if (!(item.context.origin instanceof RuntimeUnusedOrigin))
    throw new Error("wrong regression origin");
  const before = semanticContextPin(item.context, "assembled");
  Object.assign(item.context.origin.provenance, { assemblyMap: "{}", normalizationMap: "{}" });
  const after = semanticContextPin(item.context, "assembled");
  expect(after.originSha256).not.toBe(before.originSha256);
  item.manifest.contexts = [after];
  expect(() => item.run()).toThrow();
});
