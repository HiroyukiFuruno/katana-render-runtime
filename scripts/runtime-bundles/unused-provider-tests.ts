import { expect, test } from "bun:test";
import { inspectOfficialUnusedCallbacks, verifyUnusedSources } from "./runtime-unused-contexts";
import { browserContext, browserPrograms, browserRaw, browserRoot } from "./unused-browser-fixture";
import { diagnosticAt } from "./unused-source-fixture";

export function unusedProviderTests(): void {
  test("official browser provider order and callback modes retain actual producer programs", () => {
    const providers = browserPrograms.filter((program) => program.role === "provider");
    expect(providers).toHaveLength(26);
    expect(providers[0]?.sourcePath.endsWith("/svg_transform_bounds.js")).toBe(true);
    expect(providers[1]?.sourcePath.endsWith("/dom_text_metrics.js")).toBe(true);
    expect(providers[2]?.sourcePath.endsWith("/svg_bounds_attrs.js")).toBe(true);
    expect(providers[25]?.sourcePath.endsWith("/mermaid_zenuml_bridge.js")).toBe(true);
    const physicalProviders = [...browserRaw].filter(([sourcePath]) =>
      sourcePath.startsWith(
        "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/",
      ),
    );
    expect(physicalProviders).toHaveLength(32);
    expect(physicalProviders.filter(([, source]) => source.code.length === 0)).toHaveLength(6);
    expect(providers.every((program) => program.start < program.end)).toBe(true);
    expect(providers.map((program) => program.sourcePath)).toEqual(
      physicalProviders
        .filter(([, source]) => source.code.length > 0)
        .map(([sourcePath]) => sourcePath),
    );
    const callbacks = browserPrograms.filter((program) => program.role === "callback");
    expect(callbacks).toHaveLength(7);
    expect(callbacks.map((program) => program.mode)).toEqual([
      "both",
      "owned-reference",
      "both",
      "both",
      "owned-reference",
      "strictVendorOriginal",
      "owned-reference",
    ]);
    expect(
      callbacks.every(
        (program) =>
          program.runtimeAstSha256?.length === 64 && program.callAstSha256?.length === 64,
      ),
    ).toBe(true);
    expect(browserContext.stages).toEqual(["assembled"]);
    expect(browserContext.codeBytesEqual).toBe(false);
    expect(browserContext.origin.coverage("assembled")).toHaveLength(32);
    verifyUnusedSources(browserRoot, browserRaw);
  });

  test.each(["katanaSvgTextBox", "katanaNormalizeMermaidSvg"])(
    "browser whole diagnostic %s retains actual physical provider",
    (name) => {
      const code = browserContext.origin.assembled;
      const at = code.lastIndexOf(name);
      const origin = browserContext.origin.resolve(
        diagnosticAt(code, at, name.length),
        "assembled",
      );
      const raw = browserRaw.get(origin.sourcePath);
      if (!raw) throw new Error("missing mapped browser raw source");
      expect(raw?.code.slice(origin.start, origin.end)).toBe(name);
      expect(origin.sourceSha256).toBe(raw?.sha256);
    },
  );

  test("actual callback identifier retains original physical TS span after type erasure", () => {
    const code = browserContext.origin.assembled;
    const marker = "__katanaOfficialReference";
    const at = code.lastIndexOf(marker);
    const origin = browserContext.origin.resolve(
      diagnosticAt(code, at, marker.length),
      "assembled",
    );
    expect(origin.sourcePath).toBe("scripts/mermaid/official-renderer.ts");
    expect(browserRaw.get(origin.sourcePath)?.code.slice(origin.start, origin.end)).toBe(marker);
    expect(() =>
      browserContext.origin.resolve(diagnosticAt(code, at, marker.length), "normalized"),
    ).toThrow("not normalized");
    const label = code.indexOf("/* browser callback:");
    expect(() =>
      browserContext.origin.resolve(diagnosticAt(code, label, 4), "assembled"),
    ).toThrow();
  });

  test("known standalone SVG bridge stays outside the callback inventory", () => {
    const code = browserRaw.get("scripts/mermaid/official-renderer.ts")?.code;
    if (!code) throw new Error("missing actual producer");
    const callbacks = inspectOfficialUnusedCallbacks("scripts/mermaid/official-renderer.ts", code);
    expect(code).toContain("installSvgTransformBoundsBridge");
    expect(callbacks).toHaveLength(6);
    expect(callbacks.every((callback) => callback.method.length > 0)).toBe(true);
  });
}
