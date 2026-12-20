import fs from "node:fs";
import path from "node:path";
import { getLineInfo } from "acorn";
import type { RuntimeBundleDefinition } from "#shared/runtime_bundle";
import { RuntimeFragmentLoader } from "./runtime-fragment-loader";
import type { RuntimeUnusedContext } from "./runtime-unused-contexts";
import {
  physicalUnusedSource,
  RuntimeUnusedOrigin,
  type UnusedDiagnostic,
} from "./runtime-unused-origin";
import {
  inspectSharedUnusedSemantics,
  type SharedUnusedSemanticManifest,
  semanticContextPin,
} from "./runtime-unused-semantic-adapter";
import { root, suiteDirectory } from "./runtime-unused-semantic-adapter_test_common";

export function position(code: string, at: number) {
  const info = getLineInfo(code, at);
  return { line: info.line, column: Array.from(code.slice(at - info.column, at)).length + 1 };
}

export function fixture(
  consumer = "candidate();",
  producer = "/*😀*/ function candidate() { return 1; }",
) {
  const directory = fs.mkdtempSync(path.join(suiteDirectory, "case-"));
  const sourcePaths = ["producer.js", "consumer.js"].map((name) =>
    path.relative(root, path.join(directory, name)).split(path.sep).join("/"),
  );
  const raw = new Map(
    sourcePaths.map((name, index) => {
      const code = index === 0 ? producer : consumer;
      fs.writeFileSync(path.join(root, name), code);
      return [name, physicalUnusedSource(Buffer.from(code))] as const;
    }),
  );
  const definition: RuntimeBundleDefinition = {
    name: "mermaid",
    outputFile: "fixture.js",
    bundledEntryPath: null,
    fragments: sourcePaths.map((sourcePath) => ({
      sourcePath,
      label: sourcePath,
      transform: "verbatim",
    })),
    entrypoint: "",
  };
  const provenance = new RuntimeFragmentLoader(root).loadDefinitionWithProvenance(definition);
  const context: RuntimeUnusedContext = {
    name: "mermaid",
    stages: ["assembled"],
    origin: new RuntimeUnusedOrigin(provenance, raw),
    codeBytesEqual: true,
  };
  const code = context.origin.assembled;
  const producerPath = sourcePaths[0];
  if (!producerPath) throw new Error("missing fixture producer");
  const source = raw.get(producerPath);
  if (!source) throw new Error("missing fixture source");
  const start = source.code.indexOf("candidate"),
    end = start + 9;
  const location = (at: number) => position(source.code, at);
  const diagnostic: UnusedDiagnostic = {
    severity: "warning",
    category: "lint/correctness/noUnusedVariables",
    message: "unused",
    location: { path: producerPath, start: location(start), end: location(end) },
  };
  const binding = (generatedStart: number, length = 9) => ({
    kind: "raw" as const,
    ...context.origin.resolve(
      {
        ...diagnostic,
        location: {
          path: "@context",
          start: position(code, generatedStart),
          end: position(code, generatedStart + length),
        },
      },
      "assembled",
    ),
    generatedStart,
    generatedEnd: generatedStart + length,
  });
  const declaration = binding(code.indexOf("candidate"));
  const reads = consumer === "candidate();" ? [binding(code.lastIndexOf("candidate"))] : [];
  const manifest: SharedUnusedSemanticManifest = {
    typescriptVersion: "7.1.2",
    api: "typescript/sync",
    sources: [...raw].map(([sourcePath, item]) => ({ sourcePath, sourceSha256: item.sha256 })),
    contexts: [semanticContextPin(context, "assembled")],
    candidates: [
      {
        diagnosticIndex: 0,
        symbol: "candidate",
        raw: { sourcePath: producerPath, sourceSha256: source.sha256, start, end },
        bindings: [{ realm: "mermaid", stage: "assembled", declaration, reads }],
      },
    ],
  };
  const report = {
    summary: { errors: 0, warnings: 1, diagnosticsNotPrinted: 0 },
    diagnostics: [diagnostic],
  };
  const run = (input: unknown = manifest, rawReport: unknown = report, exit = 1) =>
    inspectSharedUnusedSemantics(
      root,
      path.join(directory, "semantic"),
      [context],
      rawReport,
      exit,
      input,
    );
  return { run, manifest, report, context, directory, sourcePaths, binding };
}
