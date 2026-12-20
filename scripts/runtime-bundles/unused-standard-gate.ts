import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { runtimeBundleDefinitions } from "./runtime-bundle-definitions";
import { RuntimeFragmentLoader } from "./runtime-fragment-loader";
import {
  nativeWidthUnusedContext,
  officialMermaidUnusedContext,
  type RuntimeUnusedContext,
  readUnusedPhysicalSource,
  sequenceVmUnusedContext,
} from "./runtime-unused-contexts";
import {
  inspectSharedSvgCaptureProgram,
  RuntimeUnusedOrigin,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import { gateCandidate } from "./unused-declarations";
import { type GateGroupResult, inspectGateContext } from "./unused-proof";
import { collectStandardUnusedRawBiome, gateRawReport } from "./unused-raw-report";
import { type StandardUnusedRawRun, unusedGateDirectory } from "./unused-raw-schema";

export function inspectStandardUnusedGate(
  root: string,
  directory: string,
  run: StandardUnusedRawRun,
  contexts: readonly RuntimeUnusedContext[],
  contextFailures: readonly { name: string; failure: string }[] = [],
) {
  unusedGateDirectory(root, directory);
  const started = performance.now(),
    raw = gateRawReport(root, run),
    rows = raw.diagnostics.map((diagnostic, index) => gateCandidate(root, diagnostic, index, run)),
    groups: GateGroupResult[] = [];
  for (const context of contexts) inspectGateContext(root, directory, context, rows, groups);
  gateRawReport(root, run);
  for (const row of rows)
    if (row.status !== "resolved" && contextFailures.length)
      row.reasons.push(...contextFailures.map((item) => `${item.name}: ${item.failure}`));
  const counts = { resolved: 0, "declaration-only": 0, unknown: 0, "other-diagnostic": 0 };
  for (const row of rows) counts[row.status]++;
  const lintAccepted = rows.every((row) => row.status === "resolved");
  return {
    kind: "owned-raw-unused-gate" as const,
    lintAccepted,
    rawExitCode: run.exitCode,
    rawSummary: raw.summary,
    rawInputCount: run.snapshot.sources.length,
    rows,
    counts,
    groups,
    contextFailures,
    rawScannerElapsedMs: run.elapsedMs,
    semanticElapsedMs: performance.now() - started,
    acceptedConsumerClosure: false as const,
    fullRuntimeAcceptance: false as const,
  };
}

function standardGateContexts(root: string) {
  const definitions = runtimeBundleDefinitions().filter(
    (definition) => definition.bundledEntryPath === null,
  );
  if (definitions.map((definition) => definition.name).join("/") !== "mermaid/drawio/zenuml")
    throw new Error("unknown canonical unused registry");
  const raw = new Map(
      definitions.flatMap((definition) =>
        definition.fragments.map(
          ({ sourcePath }) => [sourcePath, readUnusedPhysicalSource(root, sourcePath)] as const,
        ),
      ),
    ),
    loader = new RuntimeFragmentLoader(root),
    contexts: RuntimeUnusedContext[] = definitions.map((definition) => {
      const provenance = loader.loadDefinitionWithProvenance(definition);
      if (loader.loadDefinition(definition) !== provenance.code)
        throw new Error("changed canonical unused bytes");
      return {
        name: definition.name,
        origin: new RuntimeUnusedOrigin(provenance, raw),
        stages: ["normalized"],
        codeBytesEqual: true,
      };
    }),
    failures: { name: string; failure: string }[] = [];
  for (const [name, build] of [
    ["official-mermaid-browser", () => officialMermaidUnusedContext(root, new Map())],
    ["rust-native-width-test-result", () => nativeWidthUnusedContext(root, new Map())],
    ["sequence-vm-test", () => sequenceVmUnusedContext(root)],
  ] as const) {
    try {
      contexts.push(build());
    } catch (error) {
      failures.push({ name, failure: String(error) });
    }
  }
  return { contexts, failures };
}

export function runStandardUnusedGate(root: string, directory: string) {
  const sharedSvgRaw = new Map(
    sharedSvgCaptureRoute.map(({ sourcePath }) => [
      sourcePath,
      readUnusedPhysicalSource(root, sourcePath),
    ]),
  );
  inspectSharedSvgCaptureProgram(sharedSvgRaw);
  const run = collectStandardUnusedRawBiome(root, directory),
    raw = gateRawReport(root, run),
    { contexts, failures } = raw.diagnostics.some(
      (diagnostic) =>
        diagnostic.category === "lint/correctness/noUnusedVariables" &&
        diagnostic.severity === "warning",
    )
      ? standardGateContexts(root)
      : { contexts: [], failures: [] },
    report = inspectStandardUnusedGate(
      root,
      path.join(directory, "semantic"),
      run,
      contexts,
      failures,
    );
  fs.writeFileSync(path.join(directory, "gate.json"), JSON.stringify(report, null, 2), {
    flag: "wx",
  });
  return report;
}
