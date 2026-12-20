import { expect, test } from "bun:test";
import fs from "node:fs";
import { inspectMathJaxDefaultStaticClosure } from "./runtime-unused-check";
import { incompleteUnusedConsumers } from "./runtime-unused-contexts";
import {
  canonicalMathJaxInspector,
  checkedBundles,
  MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  mathJaxInspectionCopy,
} from "./unused-mathjax-fixture";
import { repositoryRoot } from "./unused-source-fixture";

export function unusedMathjaxGraphTests(): void {
  test("MathJax adapter binds the canonical Rollup graph, map, and global", async () => {
    const result = (await canonicalMathJaxInspector()).inspect(await mathJaxInspectionCopy());
    expect(result).toMatchObject({
      acceptedConsumerClosure: false,
      auditOnly: true,
      input: "\0krr-runtime-bundle:mathjax.js",
      moduleCount: 220,
      staticImportCount: 5,
      sourceMapSourceCount: 219,
      externalNodeCount: 0,
      dynamicNodeCount: 0,
      canonicalInspectionGlobalVerified: true,
      rustCallerVerified: false,
      overrideRouteVerified: false,
    });
    expect(result.physicalSources).toHaveLength(219);
    expect(result.physicalInputPins).toHaveLength(3);
    expect(result.global.sourcePath).toBe(
      "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js",
    );
  });

  test("MathJax trusted origin is immutable across repeated inspection", async () => {
    const inspector = await canonicalMathJaxInspector();
    const origin = inspector.inspect(await mathJaxInspectionCopy());
    expect(Object.isFrozen(origin)).toBe(true);
    expect(Object.isFrozen(origin.physicalSources)).toBe(true);
    expect(Object.isFrozen(origin.physicalSources[0])).toBe(true);
    expect(Object.isFrozen(origin.physicalInputPins)).toBe(true);
    expect(Object.isFrozen(origin.physicalInputPins[0])).toBe(true);
    expect(Object.isFrozen(origin.global)).toBe(true);
    expect(Reflect.set(origin as object, "auditOnly", false)).toBe(false);
    expect(inspector.inspectCanonical().auditOnly).toBe(true);
  });

  test(
    "checked production bundles expose immutable bytes only after the full canonical check",
    async () => {
      const bundles = await checkedBundles();
      expect(Object.isFrozen(bundles)).toBe(true);
      expect(bundles.map(({ definition }) => definition.name)).toEqual([
        "mermaid",
        "drawio",
        "zenuml",
        "mathjax",
      ]);
      const mathjax = bundles.find(({ definition }) => definition.name === "mathjax");
      if (!mathjax) throw new Error("checked MathJax bundle is missing");
      expect(mathjax.definition.outputFile).toBe("mathjax-runtime.min.js");
      expect(mathjax.definition.fragments).toHaveLength(0);
      expect(mathjax.definition.bundledEntryPath).toBe(
        "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js",
      );
      expect(Object.isFrozen(mathjax)).toBe(true);
      expect(Object.isFrozen(mathjax.definition)).toBe(true);
      expect(Object.isFrozen(mathjax.definition.fragments)).toBe(true);
      expect(fs.readFileSync(mathjax.outputPath, "utf8")).toBe(mathjax.content);
      expect(Reflect.set(mathjax as object, "content", "forged")).toBe(false);
      expect(Reflect.set(mathjax.definition as object, "bundledEntryPath", "forged.js")).toBe(
        false,
      );
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );

  test(
    "MathJax default static closure is collected from canonical repository inputs",
    async () => {
      const proof = await inspectMathJaxDefaultStaticClosure(repositoryRoot);
      expect(proof).toEqual({
        defaultStaticClosed: true,
        incompleteConsumers: [...incompleteUnusedConsumers],
        acceptedConsumerClosure: false,
        generatedGlobalVerified: false,
        externalOverrideVerified: false,
        nativeRuntimeVerified: false,
      });
    },
    MATHJAX_PRODUCER_INTEGRATION_TIMEOUT_MS,
  );
}
