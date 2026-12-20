import { expect } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectMathJaxUnusedAuditRoute, MATHJAX_UNUSED_INPUTS } from "./owned-validation-contract";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";

export const strictUnusedAuditInputPaths: string[] = [...MATHJAX_UNUSED_INPUTS];

const bundleDirectory = "scripts/runtime-bundles";
const adapterSources = fs
  .readdirSync(path.join(import.meta.dir, "../runtime-bundles"))
  .filter((file) => /^runtime-unused-semantic-adapter_test_.*\.ts$/.test(file))
  .map((file) => `${bundleDirectory}/${file}`);

export const adapterCases = adapterSources.filter((name) => name.endsWith("-cases.ts"));

export const classicGenerationUnitTestPaths = [
  "scripts/runtime-bundles/runtime-unused-classic-capture_test.ts",
  "scripts/runtime-bundles/runtime-unused-classic-binding_test.ts",
  "scripts/runtime-bundles/runtime-classic-generation_test.ts",
  ...adapterCases,
];

export const performanceHistoryTestPath = "scripts/html/performance-history_test.ts";

export const markerCaptureTestPath = "scripts/mermaid/svg-marker-browser-capture_test.ts";

export const markerDiagnosticTestPath = "scripts/mermaid/svg-marker-browser-diagnostic_test.ts";

export const markerNativeArtifactTestPath = "scripts/mermaid/svg-marker-native-artifact_test.ts";

export function strictUnusedRegistrationFixture(): string {
  const root = fixture(),
    actualRoot = path.resolve(import.meta.dir, "../..");
  for (const name of strictUnusedAuditInputPaths) {
    if (name !== "Justfile")
      write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
  }
  for (const name of [
    ...new Set([...classicGenerationUnitTestPaths, ...adapterSources]),
    performanceHistoryTestPath,
    markerCaptureTestPath,
    markerDiagnosticTestPath,
    markerNativeArtifactTestPath,
  ])
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
  recipes(root, { "runtime-asset-script-test": actualRecipeBody("runtime-asset-script-test-run") });
  track(root);
  return root;
}

export function expectRuntimeAssetRegistrationRejected(recipe: string): void {
  const root = strictUnusedRegistrationFixture();
  recipes(root, { "runtime-asset-script-other-run": recipe });
  track(root);
  const report = inspectMathJaxUnusedAuditRoute(root);
  expect(report.binding.standardCommandVerified).toBe(false);
  expect(report.issues.map((issue) => issue.code)).toContain(
    "mathjax-host-evidence-registration-unverified",
  );
}

export function installMoonGraphPolicy(root: string): void {
  const actualRoot = path.resolve(import.meta.dir, "../..");
  const actualPolicy = JSON.parse(
    fs.readFileSync(path.join(actualRoot, "scripts/html/harness-contract-policy.json"), "utf8"),
  ) as { moon: unknown };
  const fixturePolicyPath = path.join(root, "scripts/html/harness-contract-policy.json");
  const fixturePolicy = JSON.parse(fs.readFileSync(fixturePolicyPath, "utf8")) as Record<
    string,
    unknown
  >;
  fixturePolicy.moon = actualPolicy.moon;
  writeJson(root, "scripts/html/harness-contract-policy.json", fixturePolicy);
  write(
    root,
    ".moon/workspace.yml",
    fs.readFileSync(path.join(actualRoot, ".moon/workspace.yml"), "utf8"),
  );
}
