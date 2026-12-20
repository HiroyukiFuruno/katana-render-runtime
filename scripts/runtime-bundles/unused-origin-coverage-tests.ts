import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { getLineInfo } from "acorn";
import { SourceMapGenerator } from "source-map-js";
import { z } from "zod";
import { inspectUnusedBiomeReport } from "./runtime-unused-check";
import { readUnusedPhysicalSource, verifyUnusedSources } from "./runtime-unused-contexts";
import { physicalUnusedSource, RuntimeUnusedOrigin } from "./runtime-unused-origin";
import { diagnosticAt, directory, fixture, nextFixtureId } from "./unused-source-fixture";

export function unusedOriginCoverageTests(): void {
  test("same raw path keeps real fragment occurrence rather than filename-only attribution", () => {
    const f = fixture("function unusedMarker(){}", "verbatim", "", 2);
    expect(
      f.origin.resolve(
        diagnosticAt(f.origin.assembled, f.origin.assembled.lastIndexOf("unusedMarker")),
        "assembled",
      ).occurrence,
    ).toBe(1);
    expect(
      f.origin.resolve(
        diagnosticAt(f.provenance.code, f.provenance.code.indexOf("unusedMarker")),
        "normalized",
      ).occurrence,
    ).toBe(1);
  });

  test.each(["gap", "transform"])("exact mapping %s cannot borrow a nearby raw anchor", (kind) => {
    const f = fixture(
      kind === "transform"
        ? "katanaInstallDrawioRuntimeAdapter();\nconst unusedMarker=1;"
        : "const unusedMarker=1;",
      kind === "transform" ? "drawio-runtime-adapter-without-installer" : "verbatim",
    );
    const map = new SourceMapGenerator();
    const code = f.origin.assembled;
    const raw = f.raw.get(f.sourcePath);
    if (!raw) throw new Error("missing fixture raw");
    map.setSourceContent(f.sourcePath, raw.code);
    map.addMapping({
      generated: getLineInfo(code, code.indexOf("unusedMarker")),
      original: getLineInfo(raw.code, kind === "transform" ? 0 : raw.code.indexOf("unusedMarker")),
      source: f.sourcePath,
    });
    const origin = new RuntimeUnusedOrigin({ ...f.provenance, assemblyMap: map.toString() }, f.raw);
    expect(() =>
      origin.resolve(diagnosticAt(code, code.indexOf("unusedMarker")), "assembled"),
    ).toThrow();
  });

  test.each(["source", "sha", "frame", "map-source"])("changed %s rejects provenance", (kind) => {
    const f = fixture("const unusedMarker=1;");
    const raw = f.raw.get(f.sourcePath);
    if (!raw) throw new Error("missing fixture raw");
    if (kind === "source") f.raw.set(f.sourcePath, { ...raw, code: "const changed=2;" });
    if (kind === "sha") f.raw.set(f.sourcePath, { ...raw, sha256: "0".repeat(64) });
    const map = z.record(z.string(), z.unknown()).parse(JSON.parse(f.provenance.assemblyMap));
    if (kind === "map-source") map.sources = ["unknown.js"];
    const provenance = {
      ...f.provenance,
      assemblyMap: JSON.stringify(map),
      rawInputs:
        kind === "frame"
          ? f.provenance.rawInputs.map((input) => ({ ...input, occurrence: 2 }))
          : f.provenance.rawInputs,
    };
    expect(() => new RuntimeUnusedOrigin(provenance, f.raw)).toThrow();
  });

  test.each([0, -1, 100000, 1.5])("invalid Biome column %s fails without coercion", (column) => {
    const f = fixture("const unusedMarker=1;");
    const diagnostic = diagnosticAt(f.provenance.code, f.provenance.code.indexOf("unusedMarker"));
    diagnostic.location.start.column = column;
    expect(() => f.origin.resolve(diagnostic, "normalized")).toThrow();
  });

  test("raw coverage retains transformed/deleted and unmapped spans as incomplete", () => {
    const f = fixture(
      "katanaInstallDrawioRuntimeAdapter();\nconst unusedMarker=1;",
      "drawio-runtime-adapter-without-installer",
    );
    const coverage = f.origin.coverage("normalized")[0];
    expect(coverage?.uncoveredUtf16).toBeGreaterThan(0);
    expect(coverage?.transformOut).toHaveLength(1);
  });

  test("physical source drift/symlink/unsafe path and malformed UTF8 reject", () => {
    const f = fixture("const unusedMarker=1;");
    fs.appendFileSync(path.join(directory, f.sourcePath), " ");
    expect(() => verifyUnusedSources(directory, f.raw)).toThrow("physical raw source changed");
    expect(() => readUnusedPhysicalSource(directory, "../outside.js")).toThrow();
    const linked = path.join(directory, `link-${nextFixtureId()}.js`);
    fs.symlinkSync(path.join(directory, f.sourcePath), linked);
    expect(() => readUnusedPhysicalSource(directory, path.basename(linked))).toThrow("symlink");
    for (const byte of [0xff, 0xfe])
      expect(() => physicalUnusedSource(Uint8Array.of(byte))).toThrow();
  });

  test.each(["truncated", "unknown-category", "count", "exit", "missing"])(
    "Biome %s report remains failclosed",
    (kind) => {
      const diagnostic = diagnosticAt("unusedMarker", 0);
      const report = {
        summary: {
          warnings: kind === "count" ? 2 : 1,
          errors: 0,
          diagnosticsNotPrinted: kind === "truncated" ? 1 : 0,
        },
        diagnostics: kind === "missing" ? [] : [diagnostic],
      };
      if (kind === "unknown-category") diagnostic.category = "lint/unknown";
      expect(() => inspectUnusedBiomeReport(report, kind === "exit" ? 0 : 1)).toThrow();
    },
  );
}
