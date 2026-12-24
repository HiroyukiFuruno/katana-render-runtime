import { restoreReviewedFeatureCatalogTestProcess } from "./owned-asset-catalog";
import { MANAGED_FULL_COMPARE_TEST } from "./owned-asset-paths";
import {
  removeReviewedNativeFrameBuildProofTest,
  removeReviewedNativeFrameEvidenceTest,
  removeReviewedNativeRenderBatchTest,
  removeReviewedNativeSourceManifestTest,
  removeReviewedRuntimeBundleFingerprintTest,
  removeReviewedTestToken,
} from "./owned-asset-tokens";
import { unitCommand } from "./owned-unit-commands";

const bundleSuite = [
  "./scripts/runtime-bundles/runtime-bundle-checks_test.ts",
  "./scripts/runtime-bundles/bundle-utility-types_test.ts",
  "./scripts/runtime-bundles/bundle-utility-vm_test.ts",
  "./scripts/runtime-bundles/bundle-mathjax-contract_test.ts",
  "./scripts/runtime-bundles/bundle-mathjax-errors_test.ts",
];

function restoreBundleSuite(commands: string[]) {
  const suite = bundleSuite.join(" ");
  const matches = commands.filter((line) => line.endsWith(suite));
  if (matches.length !== 1) return undefined;
  return commands.map((line) =>
    line.endsWith(suite) ? line.slice(0, -suite.length) + bundleSuite[0] : line,
  );
}

export function removeReviewedRuntimeAssetTests(commands: string[]): string[] | undefined {
  const lines = restoreBundleSuite(commands);
  if (!lines) return undefined;
  const withoutRecipes = removeReviewedTestToken(
    lines,
    "./scripts/runtime-assets/depends-update-recipes_test.ts",
    "./scripts/runtime-assets/depends-update-all_test.ts",
    "./scripts/runtime-assets/runtime-package-asset-compressor_test.ts",
  );
  if (!withoutRecipes) return undefined;
  const withoutDownload = removeReviewedTestToken(
    withoutRecipes,
    "./scripts/runtime-assets/update-drawio_test.ts",
    "./scripts/runtime-assets/update_test.ts",
    "./scripts/runtime-assets/published-asset_test.ts",
  );
  if (!withoutDownload) return undefined;
  const withoutPublishedOwner = removeReviewedTestToken(
    withoutDownload,
    "./scripts/runtime-assets/published-asset_test.ts",
    "./scripts/runtime-assets/update_test.ts",
    "./scripts/runtime-assets/latest-check_test.ts",
  );
  if (!withoutPublishedOwner) return undefined;
  const withoutPatchedMermaid = removeReviewedTestToken(
    withoutPublishedOwner,
    "./scripts/runtime-assets/patched-mermaid-build_test.ts",
    "./scripts/runtime-assets/mermaid-patched-build-recipe_test.ts",
    "./scripts/mermaid/official_renderer_i18n_test.ts",
  );
  if (!withoutPatchedMermaid) return undefined;
  const withoutPerformanceHistory = removeReviewedTestToken(
    withoutPatchedMermaid,
    "./scripts/html/performance-history_test.ts",
    "./scripts/html/scroll-coverage_test.ts",
    "./scripts/html/toc-fidelity_test.ts",
  );
  if (!withoutPerformanceHistory) return undefined;
  const withoutNativeArtifact = removeReviewedTestToken(
    withoutPerformanceHistory,
    "./scripts/mermaid/svg-marker-native-artifact_test.ts",
    "./scripts/mermaid/svg-marker-browser-diagnostic_test.ts",
    "./scripts/mermaid/reference_pair_repository_test.ts",
  );
  if (!withoutNativeArtifact) return undefined;
  const withoutMarkerDiagnostic = removeReviewedTestToken(
    withoutNativeArtifact,
    "./scripts/mermaid/svg-marker-browser-diagnostic_test.ts",
    "./scripts/mermaid/svg-marker-browser-capture_test.ts",
    "./scripts/mermaid/reference_pair_repository_test.ts",
  );
  if (!withoutMarkerDiagnostic) return undefined;
  const withoutMarkerCapture = removeReviewedTestToken(
    withoutMarkerDiagnostic,
    "./scripts/mermaid/svg-marker-browser-capture_test.ts",
    "./scripts/mermaid/rasterize_svg_input_test.ts",
    "./scripts/mermaid/reference_pair_repository_test.ts",
  );
  return withoutMarkerCapture
    ? removeRemainingReviewedRuntimeAssetTests(withoutMarkerCapture)
    : undefined;
}

function removeRemainingReviewedRuntimeAssetTests(lines: string[]): string[] | undefined {
  const withoutFrameContext = removeReviewedTestToken(
    lines,
    "./scripts/mermaid/native_frame_capture_context_test.ts",
    "./scripts/mermaid/native_frame_evidence_test.ts",
    "./scripts/mermaid/native-render-batch_test.ts",
  );
  if (!withoutFrameContext) return undefined;
  const bboxTest = "./scripts/mermaid/dom_svg_bbox_visibility_contract_test.ts";
  const withoutBbox = withoutFrameContext.some((line) => unitCommand(line).includes(bboxTest))
    ? removeReviewedTestToken(
        withoutFrameContext,
        bboxTest,
        "./scripts/mermaid/dom_plain_text_measure_contract_test.ts",
        `./${MANAGED_FULL_COMPARE_TEST}`,
      )
    : withoutFrameContext;
  if (!withoutBbox) return undefined;
  const withoutGeometry = removeReviewedTestToken(
    withoutBbox,
    "./scripts/mermaid/reference_svg_geometry_test.ts",
    "./scripts/mermaid/reference_score_policy_test.ts",
    "./scripts/mermaid/split_markdown_fixtures_test.ts",
  );
  if (!withoutGeometry) return undefined;
  const withoutSvgFontRequest = removeReviewedTestToken(
    withoutGeometry,
    "./scripts/html/actual-svg-font-request_test.ts",
    "./scripts/html/anonymized-fixture_test.ts",
    "./scripts/html/compare-toc-evidence_test.ts",
  );
  if (!withoutSvgFontRequest) return undefined;
  const restoredBrowserInvocation = restoreReviewedFeatureCatalogTestProcess(withoutSvgFontRequest);
  if (!restoredBrowserInvocation) return undefined;
  const withoutChromiumFontTrace = removeReviewedTestToken(
    restoredBrowserInvocation,
    "./scripts/html/chromium-font-trace_test.ts",
    "./scripts/html/catalog-font-equivalence_test.ts",
    "./scripts/html/catalog-capture-producer-context_test.ts",
  );
  if (!withoutChromiumFontTrace) return undefined;
  const withoutCatalogFontEquivalence = removeReviewedTestToken(
    withoutChromiumFontTrace,
    "./scripts/html/catalog-font-equivalence_test.ts",
    "./scripts/html/stage-score-suite_test.ts",
    "./scripts/html/catalog-capture-producer-context_test.ts",
  );
  if (!withoutCatalogFontEquivalence) return undefined;
  const withoutManagedFullCompare = removeReviewedTestToken(
    withoutCatalogFontEquivalence,
    `./${MANAGED_FULL_COMPARE_TEST}`,
    "./scripts/mermaid/dom_plain_text_measure_contract_test.ts",
    "./scripts/mermaid/mermaid_pair_manifest_test.ts",
  );
  if (!withoutManagedFullCompare) return undefined;
  const withoutFingerprint = removeReviewedRuntimeBundleFingerprintTest(withoutManagedFullCompare);
  if (!withoutFingerprint) return undefined;
  const withoutNativeSourceManifest = removeReviewedNativeSourceManifestTest(withoutFingerprint);
  if (!withoutNativeSourceManifest) return undefined;
  const withoutNativeFrameBuildProof = removeReviewedNativeFrameBuildProofTest(
    withoutNativeSourceManifest,
  );
  if (!withoutNativeFrameBuildProof) return undefined;
  const withoutNativeFrameEvidence = removeReviewedNativeFrameEvidenceTest(
    withoutNativeFrameBuildProof,
  );
  if (!withoutNativeFrameEvidence) return undefined;
  const withoutNativeRenderBatch = removeReviewedNativeRenderBatchTest(withoutNativeFrameEvidence);
  if (!withoutNativeRenderBatch) return undefined;
  const withoutOfficialRawMetrics = removeReviewedTestToken(
    withoutNativeRenderBatch,
    "./scripts/mermaid/official_raw_metrics_diagnostic_test.ts",
    "./scripts/mermaid/official_reference_mode_test.ts",
    "./scripts/mermaid/official_renderer_provenance_test.ts",
  );
  return withoutOfficialRawMetrics
    ? removeReviewedTestToken(
        withoutOfficialRawMetrics,
        "./scripts/mermaid/native_product_score_test.ts",
        "./scripts/quality/duplication-check_test.ts",
        "./scripts/runtime-bundles/runtime-bundle-checks_test.ts",
      )
    : undefined;
}
