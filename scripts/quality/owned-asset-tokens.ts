import {
  MATHJAX_UNUSED_AUDIT_TEST,
  NATIVE_SOURCE_MANIFEST_TEST,
  RUNTIME_BUNDLE_TOOL_FINGERPRINT_TEST,
} from "./owned-asset-paths";
import { unitCommand } from "./owned-unit-commands";

export function removeReviewedRuntimeBundleFingerprintTest(lines: string[]): string[] | undefined {
  if (
    !lines.some((line) => unitCommand(line).includes(`./${RUNTIME_BUNDLE_TOOL_FINGERPRINT_TEST}`))
  )
    return lines;
  return removeReviewedTestToken(
    lines,
    `./${RUNTIME_BUNDLE_TOOL_FINGERPRINT_TEST}`,
    "./scripts/runtime-bundles/runtime-unused-check_test.ts",
    `./${MATHJAX_UNUSED_AUDIT_TEST}`,
  );
}
export function removeReviewedNativeSourceManifestTest(lines: string[]): string[] | undefined {
  return removeReviewedTestToken(
    lines,
    `./${NATIVE_SOURCE_MANIFEST_TEST}`,
    "./scripts/mermaid/native-cli-process_test.ts",
    "./scripts/mermaid/native_render_provenance_test.ts",
  );
}
export function removeReviewedNativeRenderBatchTest(lines: string[]): string[] | undefined {
  return removeReviewedTestToken(
    lines,
    "./scripts/mermaid/native-render-batch_test.ts",
    "./scripts/mermaid/native_render_provenance_test.ts",
    "./scripts/mermaid/official_reference_mode_test.ts",
  );
}
export function removeReviewedNativeFrameEvidenceTest(lines: string[]): string[] | undefined {
  return removeReviewedTestToken(
    lines,
    "./scripts/mermaid/native_frame_evidence_test.ts",
    "./scripts/mermaid/native_render_provenance_test.ts",
    "./scripts/mermaid/native-render-batch_test.ts",
  );
}
export function removeReviewedNativeFrameBuildProofTest(lines: string[]): string[] | undefined {
  return removeReviewedTestToken(
    lines,
    "./scripts/mermaid/native_frame_build_proof_test.ts",
    "./scripts/mermaid/native_render_provenance_test.ts",
    "./scripts/mermaid/native_frame_evidence_test.ts",
  );
}
export function removeReviewedTestToken(
  lines: string[],
  testPath: string,
  previousTestPath: string,
  nextTestPath: string,
): string[] | undefined {
  const indexes = lines.flatMap((line, index) =>
    unitCommand(line).includes(testPath) ? [index] : [],
  );
  if (indexes.length !== 1) return undefined;
  const index = indexes[0];
  if (index === undefined) return undefined;
  const line = lines[index];
  if (!line) return undefined;

  const words = unitCommand(line);
  const pathIndex = words.indexOf(testPath);
  if (
    words[0] !== "bun" ||
    words[1] !== "test" ||
    words[pathIndex - 1] !== previousTestPath ||
    words[pathIndex + 1] !== nextTestPath ||
    words.filter((word) => word === testPath).length !== 1
  )
    return undefined;

  const normalizedLine = line.replace(` ${testPath}`, "");
  if (normalizedLine === line) return undefined;
  const normalized = [...lines];
  normalized[index] = normalizedLine;
  return normalized;
}
