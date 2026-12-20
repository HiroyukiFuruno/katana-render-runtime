import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { nativeWidthUnusedContext } from "./runtime-unused-contexts";
import { MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS } from "./unused-mathjax-fixture";
import { diagnosticAt } from "./unused-source-fixture";
import {
  nativeHelper,
  nativeScripts,
  nativeTrace,
  nativeWidthFixture,
  nativeWidthSources,
} from "./unused-width-fixture";

export function unusedWidthScriptMutationTests(): void {
  const nativeScriptRouteMutations = [
    [
      "constructor",
      "mermaid-scripts:entry",
      (source: string) =>
        source.replace(
          'DiagramRuntimeScript::borrowed("mermaid-runtime.min.js", MERMAID_RUNTIME)',
          'DiagramRuntimeScript::owned("mermaid-runtime.min.js", MERMAID_RUNTIME)',
        ),
    ],
    [
      "call",
      "mermaid-scripts:forward",
      (source: string) =>
        source.replace(
          "diagram_type == MermaidDiagramType::Zenuml",
          "diagram_type != MermaidDiagramType::Zenuml",
        ),
    ],
    [
      "bundle",
      "mermaid-scripts:entry-code",
      (source: string) =>
        source.replace('"mermaid.min.js", bundle', '"mermaid.min.js", zenuml_bundle'),
    ],
    [
      "entrypoint",
      "mermaid-scripts:format",
      (source: string) => source.replace("katanaRunMermaidRuntime", "changedMermaidRuntime"),
    ],
  ] as const;

  test.each(nativeScriptRouteMutations)(
    "native width rejects Mermaid script %s tampering through existing Rust facts",
    (_kind, expectedFactError, mutate) => {
      const { nativeRoot } = nativeWidthSources();
      const target = path.join(nativeRoot, nativeScripts);
      const before = fs.readFileSync(target);
      const original = before.toString();
      const changed = mutate(original);
      expect(changed).not.toBe(original);
      try {
        fs.writeFileSync(target, changed);
        expect(() => nativeWidthUnusedContext(nativeRoot, new Map())).toThrow(expectedFactError);
      } finally {
        fs.writeFileSync(target, before);
      }
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );

  test.each(["trace declaration", "Rust result call"])(
    "native width mapping restores %s full raw span",
    (site) => {
      const { nativeRaw, nativeOrigin } = nativeWidthFixture();
      const code = nativeOrigin.assembled;
      const marker = "nativeWidthProbeResult";
      const start = site === "trace declaration" ? code.indexOf(marker) : code.lastIndexOf(marker);
      const origin = nativeOrigin.resolve(diagnosticAt(code, start, marker.length), "assembled");
      expect(origin.sourcePath).toBe(site === "trace declaration" ? nativeTrace : nativeHelper);
      expect(nativeRaw.get(origin.sourcePath)?.code.slice(origin.start, origin.end)).toBe(marker);
      expect(() =>
        nativeOrigin.resolve(diagnosticAt(code, start, marker.length), "normalized"),
      ).toThrow();
    },
  );
}
