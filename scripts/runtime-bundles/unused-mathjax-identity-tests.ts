import { expect, test } from "bun:test";
import { canonicalMathJaxInspector, mathJaxInspectionCopy } from "./unused-mathjax-fixture";
import { diagnosticAt, fixture } from "./unused-source-fixture";

export function unusedMathjaxIdentityTests(): void {
  test("MathJax adapter compares source-map metadata semantically across key order", async () => {
    const value = await mathJaxInspectionCopy();
    const source = value.sourceMapAsset.source;
    if (typeof source !== "string") throw new Error("fixture source asset is not text");
    const map = JSON.parse(source) as Record<string, unknown>;
    value.sourceMapAsset.source = JSON.stringify(Object.fromEntries(Object.entries(map).reverse()));
    await expect(
      canonicalMathJaxInspector().then((inspector) => inspector.inspect(value)),
    ).resolves.toMatchObject({
      moduleCount: 220,
    });
  });

  test.each([
    "/*😀𐐀e\u0301*/ const unusedMarker=1;\n",
    "// header\r\n/*😀𐐀e\u0301*/ const unusedMarker=1;\r\n",
    "/*😀𐐀🧪*/ const unusedMarker=1;",
    "/*e\u0301a\u0308*/ const unusedMarker=1;",
    "\ufeffconst unusedMarker=1;",
  ])("exact Unicode/CRLF/BOM diagnostic span retains physical origin", (source) => {
    const f = fixture(source);
    for (const stage of ["assembled", "normalized"] as const) {
      const code = stage === "assembled" ? f.origin.assembled : f.provenance.code;
      const mapped = f.origin.resolve(diagnosticAt(code, code.indexOf("unusedMarker")), stage);
      expect(mapped).toEqual({
        sourcePath: f.sourcePath,
        sourceSha256: f.rawSource.sha256,
        occurrence: 0,
        start: source.indexOf("unusedMarker"),
        end: source.indexOf("unusedMarker") + 12,
      });
    }
  });

  test.each(["label", "separator", "entrypoint", "replacement"])(
    "%s never becomes raw origin",
    (kind) => {
      const source =
        kind === "replacement"
          ? "function same(){return 1;}\nfunction same(){return 2;}"
          : "const unusedMarker=1;";
      const f = fixture(source, "verbatim", "virtualEntry();");
      const label = f.provenance.generatedSpans.find((span) => span.kind === "label");
      if (!label) throw new Error("missing label");
      const separator = f.provenance.generatedSpans.find((span) => span.kind === "separator");
      if (!separator) throw new Error("missing separator");
      const offsets = {
        label: f.provenance.code.indexOf("fixture.js"),
        separator: separator.start,
        entrypoint: f.provenance.code.indexOf("virtualEntry"),
        replacement: label.end,
      };
      expect(() =>
        f.origin.resolve(diagnosticAt(f.provenance.code, offsets[kind], 1), "normalized"),
      ).toThrow();
    },
  );
}
