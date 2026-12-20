import { expect, test } from "bun:test";
import {
  inspectMoonCacheFixtureRoute,
  inspectOwnedValidationContract,
} from "./owned-validation-contract";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import {
  adapterCases,
  classicGenerationUnitTestPaths,
  markerCaptureTestPath,
  markerDiagnosticTestPath,
  markerNativeArtifactTestPath,
  performanceHistoryTestPath,
  strictUnusedRegistrationFixture,
} from "./validation-strict-fixture";

export type RecipeMutation = readonly [
  label: string,
  before: string,
  after: string,
  recipeName: string,
];

export const classicGenerationRecipeMutations = [
  [
    "performance history omitted",
    " ./scripts/html/performance-history_test.ts",
    "",
    "runtime-asset-script-test",
  ],
  [
    "performance history duplicated",
    "./scripts/html/performance-history_test.ts",
    "./scripts/html/performance-history_test.ts ./scripts/html/performance-history_test.ts",
    "runtime-asset-script-test",
  ],
  [
    "performance history moved",
    "./scripts/html/scroll-coverage_test.ts ./scripts/html/performance-history_test.ts",
    "./scripts/html/performance-history_test.ts ./scripts/html/scroll-coverage_test.ts",
    "runtime-asset-script-test",
  ],
  [
    "performance history filtered",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/html/reference-capture_test.ts",
    "bun test --path-ignore-patterns 'tmp/**' --test-name-pattern history ./scripts/html/reference-capture_test.ts",
    "runtime-asset-script-test",
  ],
  [
    "producer write mode",
    "bun scripts/runtime-bundles/bundle-runtime.ts --check --classic-generation-evidence",
    "bun scripts/runtime-bundles/bundle-runtime.ts --write --classic-generation-evidence",
    "runtime-classic-generation-evidence",
  ],
  [
    "evidence output path",
    "tmp/quality/classic-generation-evidence/current.json",
    "tmp/quality/classic-generation-evidence/replayed.json",
    "runtime-asset-script-test",
  ],
  [
    "Bun consumer scope",
    "./scripts/runtime-bundles/runtime-classic-generation_test.ts",
    "./scripts/runtime-bundles/runtime-unused-check_test.ts",
    "runtime-asset-script-test",
  ],
  [
    "official raw metrics diagnostic test binding",
    "./scripts/mermaid/official_raw_metrics_diagnostic_test.ts",
    "./scripts/mermaid/official_reference_mode_test.ts",
    "runtime-asset-script-test",
  ],
] satisfies readonly RecipeMutation[];

export const classicGenerationCommandIssue = "moon-cache-fixture-owner-command-unverified";

export function validationClassicRegistration(): void {
  test("classic generation evidence registration accepts the canonical commands", () => {
    const root = strictUnusedRegistrationFixture();
    const issueCodes = inspectMoonCacheFixtureRoute(root).issues.map((issue) => issue.code);
    expect(issueCodes).not.toContain(classicGenerationCommandIssue);
  });

  test.each(classicGenerationRecipeMutations)(
    "classic generation evidence registration rejects changed %s",
    (_label, before, after, recipeName) => {
      const root = strictUnusedRegistrationFixture();
      const body = actualRecipeBody(recipeName);
      expect(body).toContain(before);
      recipes(root, { [recipeName]: body.replace(before, after) });
      const issueCodes = inspectMoonCacheFixtureRoute(root).issues.map((issue) => issue.code);
      expect(issueCodes).toContain(classicGenerationCommandIssue);
    },
  );

  test("runtime asset consumer registers evidence, performance history, and marker tests in local and CI", () => {
    const root = strictUnusedRegistrationFixture();
    expect(adapterCases).toHaveLength(11);
    const report = inspectOwnedValidationContract(root);
    const issueCodes = report.issues.map((issue) => `${issue.code}:${issue.path}`);
    for (const name of [
      ...classicGenerationUnitTestPaths,
      performanceHistoryTestPath,
      markerCaptureTestPath,
      markerDiagnosticTestPath,
      markerNativeArtifactTestPath,
    ]) {
      expect(report.units.bun).toContain(name);
      expect(issueCodes).not.toContain(`unit-local-missing:${name}`);
      expect(issueCodes).not.toContain(`unit-ci-missing:${name}`);
    }
  });
}
