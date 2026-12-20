import path from "node:path";
import { isDeepStrictEqual } from "node:util";
import type { FileRecord } from "../mermaid/native-build-receipt";
import {
  bindMathJaxOwnedDiagnostics,
  MATHJAX_OWNED_DIAGNOSTIC_NAME,
  type MathJaxDiagnosticsResult,
  type MathJaxDiagnosticsRunner,
  type MathJaxOwnedRawBinding,
  type MathJaxOwnedRawReport,
} from "./mathjax-diagnostic-contract";
import {
  createMathJaxModuleInspector,
  validateTrustedMathJaxInspection,
} from "./mathjax-module-inspection";
import {
  MATHJAX_SOURCE_PATH,
  type MathJaxModuleInspectionInput,
  type MathJaxModuleOrigin,
} from "./mathjax-module-schema";
import { readSource } from "./mathjax-source-files";
import { inspectUnusedBiomeDiagnostics } from "./runtime-unused-biome";
import type { RawUnusedSource } from "./runtime-unused-origin";

export async function auditMathJaxOwnedSource(
  root: string,
  directory: string,
  runDiagnostics: MathJaxDiagnosticsRunner,
  observeInspection?: (inspection: MathJaxModuleInspectionInput) => void,
): Promise<MathJaxOwnedRawReport> {
  const inspector = await createMathJaxModuleInspector(root, observeInspection);
  const before = inspector.inspectCanonical();
  const source = before.physicalSources.find((entry) => entry.sourcePath === MATHJAX_SOURCE_PATH);
  if (!source) throw new Error("MathJax owned render source is missing from physical inventory");
  const raw = readSource(root, MATHJAX_SOURCE_PATH);
  if (raw.sha256 !== source.sourceSha256 || raw.code.length !== source.rawLength)
    throw new Error("MathJax owned render source pin changed before diagnostics");
  const result = runDiagnostics(MATHJAX_OWNED_DIAGNOSTIC_NAME, raw.code);
  if (result.codeSha256 !== raw.sha256) throw new Error("MathJax diagnostic input hash changed");
  const validatedDiagnostics = inspectUnusedBiomeDiagnostics(result.diagnostics, result.exit);
  const diagnostics = bindMathJaxOwnedDiagnostics(
    root,
    directory,
    MATHJAX_OWNED_DIAGNOSTIC_NAME,
    raw,
    validatedDiagnostics,
  );
  const after = inspector.inspectCanonical();
  const afterSource = after.physicalSources.find(
    (entry) => entry.sourcePath === MATHJAX_SOURCE_PATH,
  );
  if (!afterSource || !isDeepStrictEqual(afterSource, source))
    throw new Error("MathJax owned render source pin changed after diagnostics");
  return ownedRawReport(after, raw, diagnostics, result.exit);
}

export function readMathJaxOwnedAuditEvidence(
  root: string,
  directory: string,
  inspection: unknown,
  result: MathJaxDiagnosticsResult,
  inputPins?: readonly FileRecord[],
): MathJaxOwnedRawReport {
  const origin = validateTrustedMathJaxInspection(root, inspection);
  if (
    inputPins &&
    [...origin.physicalSources, ...origin.physicalInputPins].some(
      (source) =>
        !inputPins.some(
          (pin) =>
            pin.path === path.resolve(root, source.sourcePath) &&
            pin.sha256 === source.sourceSha256,
        ),
    )
  )
    throw new Error("MathJax inspection source/input is absent from acquisition pins");
  const raw = readSource(root, MATHJAX_SOURCE_PATH);
  if (result.codeSha256 !== raw.sha256) throw new Error("MathJax diagnostic input hash changed");
  const diagnostics = bindMathJaxOwnedDiagnostics(
    root,
    directory,
    MATHJAX_OWNED_DIAGNOSTIC_NAME,
    raw,
    inspectUnusedBiomeDiagnostics(result.diagnostics, result.exit),
  );
  return ownedRawReport(origin, raw, diagnostics, result.exit);
}

function ownedRawReport(
  origin: MathJaxModuleOrigin,
  raw: RawUnusedSource,
  diagnostics: readonly MathJaxOwnedRawBinding[],
  diagnosticExit: number,
): MathJaxOwnedRawReport {
  return {
    auditOnly: true,
    acceptedConsumerClosure: false,
    incompleteConsumer: "MathJax ESM consumer (not a classic program)",
    sourcePath: MATHJAX_SOURCE_PATH,
    sourceSha256: raw.sha256,
    rawLength: raw.code.length,
    diagnosticName: MATHJAX_OWNED_DIAGNOSTIC_NAME,
    diagnostics,
    diagnosticExit,
    canonical: {
      moduleCount: origin.moduleCount,
      staticImportCount: origin.staticImportCount,
      sourceMapSourceCount: origin.sourceMapSourceCount,
      physicalSourceCount: origin.physicalSources.length,
      physicalInputPinCount: origin.physicalInputPins.length,
      canonicalOutputSha256: origin.canonicalOutputSha256,
      canonicalInspectionGlobalVerified: true,
    },
  };
}
