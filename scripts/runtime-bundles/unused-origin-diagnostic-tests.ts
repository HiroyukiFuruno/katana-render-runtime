import { expect, test } from "bun:test";
import { getLineInfo } from "acorn";
import { SourceMapGenerator } from "source-map-js";
import { inspectUnusedBiomeReport } from "./runtime-unused-check";
import { RuntimeUnusedOrigin } from "./runtime-unused-origin";
import { diagnosticAt, fixture } from "./unused-source-fixture";

export function unusedOriginDiagnosticTests(): void {
  test("real warning report remains a warning and empty success has complete summary", () => {
    const diagnostic = diagnosticAt("unusedMarker", 0);
    expect(
      inspectUnusedBiomeReport(
        {
          summary: { warnings: 1, errors: 0, diagnosticsNotPrinted: 0 },
          diagnostics: [diagnostic],
        },
        1,
      ),
    ).toHaveLength(1);
    expect(
      inspectUnusedBiomeReport(
        { summary: { warnings: 0, errors: 0, diagnosticsNotPrinted: 0 }, diagnostics: [] },
        0,
      ),
    ).toEqual([]);
  });

  test("conflicting exact mappings are ambiguous even at the same generated point", () => {
    const f = fixture("const unusedMarker=1;");
    const map = new SourceMapGenerator();
    const raw = f.rawSource.code;
    const generated = getLineInfo(f.origin.assembled, f.origin.assembled.indexOf("unusedMarker"));
    map.setSourceContent(f.sourcePath, raw);
    for (const offset of [raw.indexOf("unusedMarker"), raw.indexOf("unusedMarker") + 1])
      map.addMapping({ generated, original: getLineInfo(raw, offset), source: f.sourcePath });
    expect(
      () => new RuntimeUnusedOrigin({ ...f.provenance, assemblyMap: map.toString() }, f.raw),
    ).toThrow("ambiguous exact mapping");
  });

  test("generated metadata inside raw-looking code still cannot become raw origin", () => {
    const f = fixture("const unusedMarker=1;");
    const start = f.origin.assembled.indexOf("unusedMarker");
    const origin = new RuntimeUnusedOrigin(
      {
        ...f.provenance,
        generatedSpans: [
          ...f.provenance.generatedSpans,
          {
            kind: "separator",
            start,
            end: start + 12,
            startPosition: getLineInfo(f.origin.assembled, start),
            endPosition: getLineInfo(f.origin.assembled, start + 12),
          },
        ],
      },
      f.raw,
    );
    expect(() =>
      origin.resolve(
        diagnosticAt(f.provenance.code, f.provenance.code.indexOf("unusedMarker")),
        "normalized",
      ),
    ).toThrow();
  });

  test.each(["\r", "\u2028", "\u2029"])(
    "unobserved line terminator remains unknown",
    (separator) => {
      expect(() => fixture(`const first=1;${separator}const unusedMarker=1;`)).toThrow(
        "unsupported line terminator",
      );
    },
  );

  test("boolean position and empty reversed spans are rejected", () => {
    const f = fixture("const unusedMarker=1;");
    const diagnostic = diagnosticAt(f.provenance.code, f.provenance.code.indexOf("unusedMarker"));
    expect(() =>
      inspectUnusedBiomeReport(
        {
          summary: { warnings: 1, errors: 0, diagnosticsNotPrinted: 0 },
          diagnostics: [
            {
              ...diagnostic,
              location: { ...diagnostic.location, start: { line: true, column: 1 } },
            },
          ],
        },
        1,
      ),
    ).toThrow();
    diagnostic.location.end = diagnostic.location.start;
    expect(() => f.origin.resolve(diagnostic, "normalized")).toThrow("invalid diagnostic span");
  });

  test.each(["assembly", "normalization"])(
    "changed %s mapping cannot borrow an identical later token",
    (stage) => {
      const f = fixture("const unusedMarker=1; function later(){return unusedMarker;}");
      const source = stage === "assembly" ? f.rawSource.code : f.origin.assembled;
      const generatedCode = stage === "assembly" ? f.origin.assembled : f.provenance.code;
      const name = stage === "assembly" ? f.sourcePath : "@runtime/assembled";
      const map = new SourceMapGenerator();
      map.setSourceContent(name, source);
      for (let index = 0; index < 12; index++)
        map.addMapping({
          generated: getLineInfo(generatedCode, generatedCode.indexOf("unusedMarker") + index),
          original: getLineInfo(source, source.lastIndexOf("unusedMarker") + index),
          source: name,
        });
      const provenance = {
        ...f.provenance,
        [stage === "assembly" ? "assemblyMap" : "normalizationMap"]: map.toString(),
      };
      const origin = new RuntimeUnusedOrigin(provenance, f.raw);
      expect(() =>
        origin.resolve(
          diagnosticAt(generatedCode, generatedCode.indexOf("unusedMarker")),
          stage === "assembly" ? "assembled" : "normalized",
        ),
      ).toThrow();
    },
  );
}
