import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import type { RuntimeUnusedContext } from "./runtime-unused-contexts";
import { unusedDiagnosticSchema } from "./runtime-unused-origin";
import {
  inspectSharedUnusedSemantics,
  type SharedUnusedSemanticManifest,
  semanticContextPin,
} from "./runtime-unused-semantic-adapter";
import { type GateRow, gateStageDeclarations } from "./unused-declarations";
import { queryGateStage } from "./unused-query";
import { unusedGateDirectory } from "./unused-raw-schema";

function proveGateStage(
  root: string,
  directory: string,
  context: RuntimeUnusedContext,
  stage: "assembled" | "normalized",
  targets: ReturnType<typeof gateStageDeclarations>,
) {
  const started = performance.now(),
    query = queryGateStage(root, directory, context, stage, targets),
    diagnostics = targets.map(({ row }) => unusedDiagnosticSchema.parse(row.diagnostic)),
    manifest: SharedUnusedSemanticManifest = {
      typescriptVersion: "7.1.2",
      api: "typescript/sync",
      sources: [...context.origin.raw].map(([sourcePath, raw]) => ({
        sourcePath,
        sourceSha256: raw.sha256,
      })),
      contexts: [semanticContextPin(context, stage)],
      candidates: targets.map(({ row, binding }, index) => {
        if (!row.candidate) throw new Error("missing bounded candidate");
        return { ...row.candidate, diagnosticIndex: index, bindings: [binding] };
      }),
    };
  const proof = inspectSharedUnusedSemantics(
    root,
    path.join(directory, "strict"),
    [context],
    { summary: { errors: 0, warnings: diagnostics.length, diagnosticsNotPrinted: 0 }, diagnostics },
    1,
    manifest,
  );
  fs.writeFileSync(path.join(directory, "manifest.json"), JSON.stringify(manifest, null, 2), {
    flag: "wx",
  });
  fs.writeFileSync(path.join(directory, "strict-result.json"), JSON.stringify(proof, null, 2), {
    flag: "wx",
  });
  proof.dispositions.forEach((disposition, index) => {
    const target = targets[index];
    if (!target?.row.candidate) throw new Error("missing strict disposition");
    target.row.candidate.bindings.push(target.binding);
    target.row.proofs.push(disposition);
    if (disposition.provenLive) target.row.status = "resolved";
    else if (target.row.status !== "resolved") target.row.status = "declaration-only";
  });
  return { query, nodeProcessCount: 1, elapsedMs: performance.now() - started };
}

export type GateGroupResult = { realm: string; stage: string; targetCount: number } & (
  | ReturnType<typeof proveGateStage>
  | { failure: string }
);
export function inspectGateContext(
  root: string,
  directory: string,
  context: RuntimeUnusedContext,
  rows: GateRow[],
  groups: GateGroupResult[],
) {
  for (const stage of context.stages) {
    const targets = gateStageDeclarations(context, stage, rows);
    if (!targets.length) continue;
    const selected = path.join(directory, `group-${groups.length}`);
    unusedGateDirectory(root, selected);
    try {
      groups.push({
        realm: context.name,
        stage,
        targetCount: targets.length,
        ...proveGateStage(root, selected, context, stage, targets),
      });
    } catch (error) {
      const failure = String(error);
      groups.push({ realm: context.name, stage, targetCount: targets.length, failure });
      for (const target of targets) target.row.reasons.push(`${context.name}/${stage}: ${failure}`);
    }
  }
}
