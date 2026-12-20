import fs from "node:fs";
import path from "node:path";
import { parseSync } from "@swc/core";
import { z } from "zod";
import type { RuntimeBundleDefinition } from "#shared/runtime_bundle";
import { runtimeBundleDefinitions } from "./runtime-bundle-definitions";
import { RuntimeFragmentLoader } from "./runtime-fragment-loader";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./runtime-unused-contexts";
import { entrypointOwnerPaths, entrypointReads } from "./runtime-unused-entrypoint-owner";
import {
  astObject,
  astSpan,
  browserAstNodes,
  RuntimeUnusedOrigin,
  type UnusedDiagnostic,
} from "./runtime-unused-origin";
import {
  inspectSharedUnusedSemantics,
  type SharedUnusedSemanticManifest,
  semanticContextPin,
  sharedUnusedSemanticPoint,
} from "./runtime-unused-semantic-adapter";
import { root, suiteDirectory } from "./runtime-unused-semantic-adapter_test_common";
import { position } from "./runtime-unused-semantic-adapter_test_support";

function prepareActualGeneratedFixture() {
  const definition = runtimeBundleDefinitions().find((item) => item.name === "mermaid");
  if (!definition) throw new Error("missing actual Mermaid definition");
  const raw = new Map(
    definition.fragments.map((fragment) => [
      fragment.sourcePath,
      readUnusedPhysicalSource(root, fragment.sourcePath),
    ]),
  );
  const origin = new RuntimeUnusedOrigin(
    new RuntimeFragmentLoader(root).loadDefinitionWithProvenance(definition),
    raw,
  );
  const context: RuntimeUnusedContext = {
    name: "mermaid",
    stages: ["normalized"],
    origin,
    codeBytesEqual: true,
  };
  const code = origin.provenance.code,
    bytes = Buffer.from(code),
    nodes = browserAstNodes(parseSync(code, { syntax: "ecmascript" }));
  const offset = (at: number) =>
    new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(0, at - 1)).length;
  const symbols = [
    "katanaMermaidDiagramType",
    "katanaRestoreMermaidI18nText",
    "katanaNormalizeMermaidSourceI18n",
    "katanaPrepareMermaidSource",
    "katanaNormalizeMermaidSvg",
  ];
  const readEntrypoint = entrypointReads(root, context, "normalized");
  const diagnostics: UnusedDiagnostic[] = [];
  const candidates = symbols.map((symbol, diagnosticIndex) => {
    const node = nodes.find(
      ({ node }) =>
        node.type === "FunctionDeclaration" && astObject.parse(node.identifier).value === symbol,
    )?.node;
    if (!node) throw new Error("missing actual generated callee declaration");
    const range = astSpan.parse(astObject.parse(node.identifier).span);
    const declaration = sharedUnusedSemanticPoint(
      context,
      "normalized",
      offset(range.start),
      offset(range.end),
    );
    const source = raw.get(declaration.sourcePath);
    if (!source) throw new Error("missing generated callee physical source");
    diagnostics.push({
      severity: "warning",
      category: "lint/correctness/noUnusedVariables",
      message: "bounded generated-caller regression",
      location: {
        path: declaration.sourcePath,
        start: position(source.code, declaration.start),
        end: position(source.code, declaration.end),
      },
    });
    const reads = nodes
      .filter(({ node }) => node.type === "Identifier" && node.value === symbol)
      .flatMap(
        ({
          node,
        }): SharedUnusedSemanticManifest["candidates"][number]["bindings"][number]["reads"] => {
          const span = astSpan.parse(node.span),
            start = offset(span.start),
            end = offset(span.end);
          if (start === declaration.generatedStart && end === declaration.generatedEnd) return [];
          try {
            return [sharedUnusedSemanticPoint(context, "normalized", start, end)];
          } catch {
            return [readEntrypoint(start, end)];
          }
        },
      );
    const {
      kind: _kind,
      occurrence: _occurrence,
      generatedStart: _start,
      generatedEnd: _end,
      ...rawPoint
    } = declaration;
    return {
      diagnosticIndex,
      symbol,
      raw: rawPoint,
      bindings: [{ realm: "mermaid" as const, stage: "normalized" as const, declaration, reads }],
    };
  });
  const manifest: SharedUnusedSemanticManifest = {
    typescriptVersion: "7.1.2",
    api: "typescript/sync",
    sources: [...raw].map(([sourcePath, source]) => ({ sourcePath, sourceSha256: source.sha256 })),
    contexts: [semanticContextPin(context, "normalized")],
    candidates,
  };
  const report = {
    summary: { errors: 0, warnings: diagnostics.length, diagnosticsNotPrinted: 0 },
    diagnostics,
  };
  return { raw, context, manifest, report };
}

let actualGeneratedInput: ReturnType<typeof prepareActualGeneratedFixture> | undefined;

export function actualGeneratedFixture() {
  const directory = fs.mkdtempSync(path.join(suiteDirectory, "generated-"));
  // 同じ入力の構文解析を共有し、改変するmanifestはケースごとに複製する。
  actualGeneratedInput ??= prepareActualGeneratedFixture();
  const prepared = actualGeneratedInput;
  const { raw, context, report } = prepared;
  const manifest = structuredClone(prepared.manifest);
  const run = (input: unknown = manifest, selectedRoot = root) =>
    inspectSharedUnusedSemantics(
      selectedRoot,
      path.join(directory, selectedRoot === root ? "semantic" : "fixture-root/tmp/semantic"),
      [context],
      report,
      1,
      input,
    );
  const physicalOwnerFixture = () => {
    const selectedRoot = path.join(directory, "fixture-root");
    for (const name of [...raw.keys(), ...entrypointOwnerPaths]) {
      const file = path.join(selectedRoot, name);
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, fs.readFileSync(path.join(root, name)));
    }
    return selectedRoot;
  };
  const refreshOwnerPins = (selectedRoot: string) => {
    for (const candidate of manifest.candidates)
      for (const binding of candidate.bindings)
        for (const read of binding.reads)
          if (read.kind === "generated-entrypoint")
            read.owner.pins = read.owner.pins.map((pin) => ({
              ...pin,
              sourceSha256: readUnusedPhysicalSource(selectedRoot, pin.sourcePath).sha256,
            }));
  };
  const actualPhysicalFactory = async (selectedRoot: string) => {
    const dom =
      "crates/katana-render-runtime/src/markdown/diagram_runtime/source/shared/dom_fragments.ts";
    fs.copyFileSync(path.join(root, dom), path.join(selectedRoot, dom));
    const loaded: unknown = await import(path.join(selectedRoot, entrypointOwnerPaths[1]));
    const create = z
      .object({
        MermaidRuntimeBundleDefinition: z.object({
          create: z.custom<() => RuntimeBundleDefinition>((value) => typeof value === "function"),
        }),
      })
      .parse(loaded).MermaidRuntimeBundleDefinition.create;
    return create();
  };
  return {
    manifest,
    context,
    report,
    run,
    directory,
    physicalOwnerFixture,
    refreshOwnerPins,
    actualPhysicalFactory,
  };
}
