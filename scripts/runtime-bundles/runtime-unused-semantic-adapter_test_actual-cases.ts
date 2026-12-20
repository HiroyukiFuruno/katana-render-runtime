import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";

import {
  entrypointOwnerPaths,
  entrypointReads,
  readEntrypointOwner,
} from "./runtime-unused-entrypoint-owner";
import { actualGeneratedFixture } from "./runtime-unused-semantic-adapter_test_actual";
import { root } from "./runtime-unused-semantic-adapter_test_common";

test("actual generated Mermaid caller five stays generated and verifies real TS owner aliases in one group", () => {
  const item = actualGeneratedFixture(),
    result = item.run();
  expect(result.dispositions.map((row) => row.provenLive)).toEqual([true, true, true, true, true]);
  expect(result.semanticProcessCount).toBe(1);
  expect([
    result.accepted,
    result.scopeComplete,
    result.actualNative,
    result.actualBrowser,
  ]).toEqual([false, false, false, false]);
  const reads = item.manifest.candidates
    .flatMap((candidate) => candidate.bindings.flatMap((binding) => binding.reads))
    .filter((read) => read.kind === "generated-entrypoint");
  expect(reads.length).toBe(5);
  expect(reads.map((read) => read.rawSourcePath)).toEqual([null, null, null, null, null]);
});

for (const key of ["cookedSha256", "generatedValueSha256"] as const)
  test(`generated owner rejects tampered ${key}`, () => {
    const item = actualGeneratedFixture(),
      read = item.manifest.candidates[0]?.bindings[0]?.reads.find(
        (read) => read.kind === "generated-entrypoint",
      );
    if (read?.kind !== "generated-entrypoint") throw new Error("missing generated tamper read");
    read.owner[key] = "0".repeat(64);
    expect(() => item.run()).toThrow("changed generated entrypoint owner/span");
  });

test("generated caller outside current entrypoint range fails closed", () => {
  const item = actualGeneratedFixture(),
    declaration = item.manifest.candidates[0]?.bindings[0]?.declaration;
  if (!declaration) throw new Error("missing actual generated declaration");
  expect(() =>
    entrypointReads(
      root,
      item.context,
      "normalized",
    )(declaration.generatedStart, declaration.generatedEnd),
  ).toThrow("outside entrypoint range");
});

test("physical owned literal source drift fails with the previous generated owner pin", () => {
  const item = actualGeneratedFixture(),
    selectedRoot = item.physicalOwnerFixture();
  fs.appendFileSync(path.join(selectedRoot, entrypointOwnerPaths[0]), "\n");
  expect(() => item.run(undefined, selectedRoot)).toThrow(
    "changed generated entrypoint owner/span",
  );
});

for (const [name, transform] of [
  [
    "wrong constructor arg",
    (code: string) => code.replace("      MERMAID_RUNTIME_ENTRYPOINT,", '      "wrong",'),
  ],
  [
    "wrong constructor export",
    (code: string) => code.replace("new RuntimeBundleDefinition(", "new MissingRuntimeDefinition("),
  ],
] as const)
  test(`owned definition rejects ${name}`, () => {
    const item = actualGeneratedFixture(),
      selectedRoot = item.physicalOwnerFixture(),
      file = path.join(selectedRoot, entrypointOwnerPaths[1]);
    fs.writeFileSync(file, transform(fs.readFileSync(file, "utf8")));
    expect(() => readEntrypointOwner(selectedRoot)).toThrow();
  });

test("real TS imported export shadow is rejected even with recomputed matching owner metadata", () => {
  const item = actualGeneratedFixture(),
    selectedRoot = item.physicalOwnerFixture(),
    file = path.join(selectedRoot, entrypointOwnerPaths[1]);
  fs.writeFileSync(
    file,
    fs
      .readFileSync(file, "utf8")
      .replace(
        "create(): RuntimeBundleDefinition",
        "create(MERMAID_RUNTIME_ENTRYPOINT: string): RuntimeBundleDefinition",
      ),
  );
  item.refreshOwnerPins(selectedRoot);
  expect(() => item.run(undefined, selectedRoot)).toThrow();
});

for (const [name, transform] of [
  [
    "spread create override",
    (code: string) =>
      code.replace("  },\n};", '  },\n  ...{ create() { return { entrypoint: "" }; } },\n};'),
  ],
  [
    "post declaration create override",
    (code: string) =>
      `${code}\nMermaidRuntimeBundleDefinition.create = () => new RuntimeBundleDefinition("mermaid", "mermaid-runtime.min.js", [], "");\n`,
  ],
  [
    "duplicate create override",
    (code: string) =>
      code.replace("  },\n};", '  },\n  create() { return { entrypoint: "" }; },\n};'),
  ],
] as const)
  test(`physical factory ${name} fails closed with current physical owner SHA`, async () => {
    const item = actualGeneratedFixture(),
      selectedRoot = item.physicalOwnerFixture();
    const file = path.join(selectedRoot, entrypointOwnerPaths[1]);
    fs.writeFileSync(file, transform(fs.readFileSync(file, "utf8")));
    expect(
      z.object({ entrypoint: z.string() }).parse(await item.actualPhysicalFactory(selectedRoot))
        .entrypoint,
    ).toBe("");
    item.refreshOwnerPins(selectedRoot);
    expect(() => item.run(undefined, selectedRoot)).toThrow("unknown owned definition");
  });

test("physical constructor non-null bundled entry default fails with current owner SHA", async () => {
  const item = actualGeneratedFixture(),
    selectedRoot = item.physicalOwnerFixture();
  const file = path.join(selectedRoot, entrypointOwnerPaths[2]);
  fs.writeFileSync(
    file,
    fs
      .readFileSync(file, "utf8")
      .replace(
        "readonly bundledEntryPath: string | null = null",
        'readonly bundledEntryPath: string | null = "alternate.js"',
      ),
  );
  expect(
    z.object({ bundledEntryPath: z.string() }).parse(await item.actualPhysicalFactory(selectedRoot))
      .bundledEntryPath,
  ).toBe("alternate.js");
  item.refreshOwnerPins(selectedRoot);
  expect(() => item.run(undefined, selectedRoot)).toThrow(
    "owned constructor classic default differs",
  );
});
