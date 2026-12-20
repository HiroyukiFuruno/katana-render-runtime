import { beforeAll, describe, expect, test } from "bun:test";
import fs from "node:fs";
import { z } from "zod";
import { inspectStandardUnusedRawReport } from "./runtime-unused-check";
import { EXTERNAL_FACTS_SETUP_TIMEOUT_MS } from "./unused-source-fixture";
import { standardGateFixture } from "./unused-standard-fixture";

export function unusedStandardBiomeTests(): void {
  describe("standard default raw Biome run", () => {
    let defaultFixture: ReturnType<typeof standardGateFixture> | undefined;
    let defaultRawRun: ReturnType<ReturnType<typeof standardGateFixture>["collect"]> | undefined;

    beforeAll(
      () => {
        const fixture = standardGateFixture();
        defaultFixture = fixture;
        defaultRawRun = fixture.collect();
      },
      { timeout: EXTERNAL_FACTS_SETUP_TIMEOUT_MS },
    );

    const defaultFixtureOrThrow = () => {
      if (!defaultFixture || !defaultRawRun)
        throw new Error("default raw fixture was not collected");
      return { item: defaultFixture, run: defaultRawRun };
    };

    test("standard unused gate resolves actual full Biome cross-fragment diagnostic in one batched pair", () => {
      const { item, run } = defaultFixtureOrThrow(),
        result = item.inspect(run);
      expect(run.exitCode).toBe(1);
      expect(run.argv).toEqual([
        "bun",
        "run",
        "biome",
        "--reporter=json",
        `--reporter-file=${run.reportPath}`,
        "--max-diagnostics=none",
      ]);
      expect(result.lintAccepted).toBe(true);
      expect(result.counts.resolved).toBe(1);
      expect(result.groups.length).toBe(1);
      expect(result.acceptedConsumerClosure).toBe(false);
      expect(result.fullRuntimeAcceptance).toBe(false);
    });

    describe("standard raw Biome boundary validation", () => {
      type RawBoundaryKind =
        "missing" | "count" | "truncated" | "exit" | "outside scan" | "unknown severity";
      const rawBoundaryRunOrThrow = () => {
        return defaultFixtureOrThrow().run;
      };

      const tamperRawBoundaryReport = (
        kind: RawBoundaryKind,
        parsed: {
          summary: Record<string, unknown>;
          diagnostics: Record<string, unknown>[];
        },
        sourceCount: number,
      ) => {
        switch (kind) {
          case "missing":
            delete parsed.summary.warnings;
            break;
          case "count":
            parsed.summary.warnings = 10;
            break;
          case "truncated":
            parsed.summary.diagnosticsNotPrinted = 1;
            break;
          case "outside scan":
            parsed.summary.unchanged = sourceCount + 1;
            break;
          case "unknown severity":
            if (parsed.diagnostics[0]) parsed.diagnostics[0].severity = "unknown";
            break;
          case "exit":
            break;
        }
      };

      for (const kind of [
        "missing",
        "count",
        "truncated",
        "exit",
        "outside scan",
        "unknown severity",
      ] as const)
        test(`standard unused gate raw boundary rejects ${kind}`, () => {
          const run = rawBoundaryRunOrThrow(),
            report: unknown = JSON.parse(fs.readFileSync(run.reportPath, "utf8")),
            parsed = z
              .object({
                summary: z.record(z.string(), z.unknown()),
                diagnostics: z.array(z.record(z.string(), z.unknown())),
              })
              .parse(report);
          tamperRawBoundaryReport(kind, parsed, run.snapshot.sources.length);
          expect(() =>
            inspectStandardUnusedRawReport(
              parsed,
              kind === "exit" ? 0 : run.exitCode,
              run.snapshot.sources.length,
            ),
          ).toThrow();
        });
    });
  });
}
