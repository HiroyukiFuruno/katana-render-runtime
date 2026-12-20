import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectStandardUnusedRawReport } from "./runtime-unused-check";
import { standardGateFixture } from "./unused-standard-fixture";

export function unusedStandardDiagnosticsTests(): void {
  for (const kind of [
    "clone execution",
    "missing raw",
    "raw drift",
    "source drift",
    "config drift",
    "script drift",
    "stale context map",
  ] as const)
    test(`standard unused gate rejects ${kind}`, () => {
      assertDriftRejected(kind);
    });

  test("standard raw Biome info severity preserves summary and other diagnostics", () => {
    const report: {
        summary: {
          errors: number;
          warnings: number;
          infos: number;
          changed: number;
          unchanged: number;
          skipped: number;
          diagnosticsNotPrinted: number;
        };
        diagnostics: {
          severity: "error" | "warning" | "info";
          category: string;
          message: string;
        }[];
      } = {
        summary: {
          errors: 1,
          warnings: 1,
          infos: 1,
          changed: 0,
          unchanged: 3,
          skipped: 0,
          diagnosticsNotPrinted: 0,
        },
        diagnostics: [
          { severity: "error", category: "format", message: "format error" },
          {
            severity: "warning",
            category: "lint/correctness/noUnusedVariables",
            message: "unused",
          },
          { severity: "info", category: "lint/style/useTemplate", message: "style information" },
        ],
      },
      inspected = inspectStandardUnusedRawReport(report, 1, 3);
    expect(inspected.diagnostics).toEqual(report.diagnostics);

    const countMismatch = { ...report, summary: { ...report.summary, infos: 0 } };
    expect(() => inspectStandardUnusedRawReport(countMismatch, 1, 3)).toThrow();

    const unknownSeverity = {
      ...report,
      diagnostics: report.diagnostics.map((diagnostic, index) =>
        index === 2 ? { ...diagnostic, severity: "notice" } : diagnostic,
      ),
    };
    expect(() => inspectStandardUnusedRawReport(unknownSeverity, 1, 3)).toThrow();
  });
}

function assertDriftRejected(kind: string): void {
  const item = standardGateFixture(),
    run = item.collect();
  if (kind === "clone execution")
    expect(() => item.inspect({ ...run })).toThrow("missing/changed actual");
  else {
    if (kind === "missing raw") fs.renameSync(run.reportPath, `${run.reportPath}.old`);
    if (kind === "raw drift") fs.appendFileSync(run.reportPath, " ");
    if (kind === "source drift")
      fs.appendFileSync(path.join(item.root, item.names[0] ?? ""), "// drift\n");
    if (kind === "config drift") fs.appendFileSync(path.join(item.root, "biome.json"), " ");
    if (kind === "script drift")
      fs.writeFileSync(
        path.join(item.root, "package.json"),
        JSON.stringify({ scripts: { biome: "biome check" } }),
      );
    if (kind === "stale context map") {
      Object.assign(item.context.origin.provenance, {
        assemblyMap: "{}",
        normalizationMap: "{}",
      });
      const result = item.inspect(run);
      expect(result.lintAccepted).toBe(false);
      return;
    }
    expect(() => item.inspect(run)).toThrow();
  }
}
