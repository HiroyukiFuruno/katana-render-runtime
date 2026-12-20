import path from "node:path";
import { MATHJAX_SOURCE_PATH } from "./mathjax-module-schema";
import type { RawUnusedSource, UnusedDiagnostic } from "./runtime-unused-origin";
import { Lines } from "./runtime-unused-source-map";

export const MATHJAX_OWNED_DIAGNOSTIC_NAME = "mathjax-owned-raw";

export interface MathJaxDiagnosticsResult {
  readonly diagnostics: readonly UnusedDiagnostic[];
  readonly exit: number;
  readonly codeSha256: string;
}

export type MathJaxDiagnosticsRunner = (name: string, code: string) => MathJaxDiagnosticsResult;

export interface MathJaxOwnedRawBinding {
  readonly diagnostic: UnusedDiagnostic;
  readonly sourcePath: typeof MATHJAX_SOURCE_PATH;
  readonly sourceSha256: string;
  readonly start: number;
  readonly end: number;
  readonly rawText: string;
}

export interface MathJaxOwnedRawReport {
  readonly auditOnly: true;
  readonly acceptedConsumerClosure: false;
  readonly incompleteConsumer: "MathJax ESM consumer (not a classic program)";
  readonly sourcePath: typeof MATHJAX_SOURCE_PATH;
  readonly sourceSha256: string;
  readonly rawLength: number;
  readonly diagnosticName: typeof MATHJAX_OWNED_DIAGNOSTIC_NAME;
  readonly diagnostics: readonly MathJaxOwnedRawBinding[];
  readonly diagnosticExit: number;
  readonly canonical: {
    readonly moduleCount: number;
    readonly staticImportCount: number;
    readonly sourceMapSourceCount: number;
    readonly physicalSourceCount: number;
    readonly physicalInputPinCount: number;
    readonly canonicalOutputSha256: string;
    readonly canonicalInspectionGlobalVerified: true;
  };
}

export function bindMathJaxOwnedDiagnostics(
  root: string,
  directory: string,
  name: string,
  raw: RawUnusedSource,
  diagnostics: readonly UnusedDiagnostic[],
): readonly MathJaxOwnedRawBinding[] {
  const expectedFile = path.resolve(directory, `${name}.js`);
  const lines = new Lines(raw.code);
  return diagnostics.map((diagnostic) => {
    if (path.resolve(root, diagnostic.location.path) !== expectedFile)
      throw new Error("MathJax diagnostic source does not match owned temporary input");
    const start = lines.biome(diagnostic.location.start.line, diagnostic.location.start.column);
    const end = lines.biome(diagnostic.location.end.line, diagnostic.location.end.column);
    if (end <= start) throw new Error("MathJax diagnostic range is empty or reversed");
    return {
      diagnostic,
      sourcePath: MATHJAX_SOURCE_PATH,
      sourceSha256: raw.sha256,
      start,
      end,
      rawText: raw.code.slice(start, end),
    };
  });
}
