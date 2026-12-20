import fs from "node:fs";
import path from "node:path";
import { actualOfficialStrictInputs } from "./runtime-unused-contexts";

export { inspectUnusedBiomeReport } from "./runtime-unused-biome";

import { auditRuntimeUnused } from "./unused-audit";
import { unusedGateDirectory } from "./unused-raw-schema";

export { auditRuntimeUnused } from "./unused-audit";
export { createUnusedBiomeConfiguration, runUnusedContextDiagnostics } from "./unused-diagnostics";
export { unusedProgramMetadata } from "./unused-program-metadata";
export { collectStandardUnusedRawBiome, inspectStandardUnusedRawReport } from "./unused-raw-report";
export type { StandardUnusedRawRun } from "./unused-raw-schema";
export {
  inspectMathJaxDefaultStaticClosure,
  MATHJAX_GENERATED_OUTPUT_PATH,
} from "./unused-static-closure";

import { runStandardUnusedGate } from "./unused-standard-gate";

export { inspectStandardUnusedGate, runStandardUnusedGate } from "./unused-standard-gate";

if (import.meta.main) {
  const root = fs.realpathSync(process.cwd());
  const gate = process.argv.slice(2).includes("--gate");
  const base = path.join(
    root,
    gate
      ? "tmp/quality/runtime-unused-standard-gate/runs"
      : "tmp/quality/native-unused-coordinator-runtime",
  );
  unusedGateDirectory(root, base);
  const directory = fs.mkdtempSync(path.join(base, gate ? "gate-" : "audit-"));
  try {
    if (gate) {
      if (process.argv.slice(2).join("\0") !== "--gate")
        throw new Error("unknown/duplicate standard gate arguments");
      const report = runStandardUnusedGate(root, directory);
      const unresolvedCount =
        report.counts["declaration-only"] +
        report.counts.unknown +
        report.counts["other-diagnostic"];
      const unresolvedDiagnostics = report.rows
        .filter((row) => row.status !== "resolved")
        .map(({ diagnosticIndex, status, diagnostic, reasons }) => ({
          diagnosticIndex,
          status,
          diagnostic,
          reasons,
        }));
      console.log(
        JSON.stringify(
          {
            kind: report.kind,
            lintAccepted: report.lintAccepted,
            rawExitCode: report.rawExitCode,
            rawSummarySource: "standard-biome-report",
            rawSummary: report.rawSummary,
            counts: report.counts,
            unresolvedCount,
            unresolvedDiagnostics,
            rawInputCount: report.rawInputCount,
            contextFailureCount: report.contextFailures.length,
            acceptedConsumerClosure: report.acceptedConsumerClosure,
            fullRuntimeAcceptance: report.fullRuntimeAcceptance,
            artifactDirectory: directory,
            fullReportPath: path.join(directory, "gate.json"),
          },
          null,
          2,
        ),
      );
      process.exitCode = report.lintAccepted ? 0 : 1;
    } else {
      const report = await auditRuntimeUnused(root, directory, actualOfficialStrictInputs());
      fs.writeFileSync(path.join(directory, "audit.json"), JSON.stringify(report, null, 2));
      console.log(
        JSON.stringify({ ...report, artifactDirectory: path.relative(root, directory) }, null, 2),
      );
      process.exitCode = 1;
    }
  } catch (error) {
    const failure = {
      ...(gate ? { kind: "owned-raw-unused-gate", lintAccepted: false } : { auditOnly: true }),
      accepted: false,
      artifactDirectory: directory,
      failure: String(error),
    };
    fs.writeFileSync(path.join(directory, "failure.json"), JSON.stringify(failure, null, 2), {
      flag: "wx",
    });
    console.error(JSON.stringify(failure));
    process.exitCode = 1;
  }
}
