import { expect } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { preSplitRust } from "../runtime-bundles/pre-split-rust";
import { inspectNativeWidthHashRoute, NATIVE_WIDTH_HASH_INPUTS } from "./owned-validation-contract";
import { cargoCapacityGuardPath } from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";

export function nativeWidthHashFixture(): string {
  const root = fixture();
  const actualRoot = path.resolve(import.meta.dir, "../..");
  const readSource = (name: string): string =>
    name.startsWith("crates/katana-render-runtime/src/markdown/mermaid_renderer/") &&
    name.endsWith(".rs")
      ? preSplitRust(name)
      : fs.readFileSync(path.join(actualRoot, name), "utf8");
  for (const name of NATIVE_WIDTH_HASH_INPUTS) write(root, name, readSource(name));
  const classicFactsTest = "scripts/runtime-bundles/runtime-unused-rust-classic_test.ts";
  write(root, classicFactsTest, fs.readFileSync(path.join(actualRoot, classicFactsTest), "utf8"));
  write(
    root,
    cargoCapacityGuardPath,
    fs.readFileSync(path.join(actualRoot, cargoCapacityGuardPath), "utf8"),
  );
  recipes(root, {
    "native-width-hash-facts": actualRecipeBody("native-width-hash-facts", true),
    "native-width-classic-facts": actualRecipeBody("native-width-classic-facts", true),
    "runtime-asset-script-test": actualRecipeBody("runtime-asset-script-test"),
  });
  track(root);
  return root;
}

export function expectNativeWidthHashRouteFailure(root: string, expectedIssueCode: string): void {
  const report = inspectNativeWidthHashRoute(root);
  expect(report.facts.factRecipeVerified).toBe(false);
  expect(report.facts.localCheckRegistered).toBe(false);
  expect(report.facts.ciCheckRegistered).toBe(false);
  expect(report.issues.map((issue) => issue.code)).toContain(expectedIssueCode);
}

export function expectNativeWidthRegistrationRejected(
  mutate: (body: string) => string,
  recipeName = "runtime-unused-script-regression-run",
): void {
  const root = nativeWidthHashFixture();
  recipes(root, {
    "native-width-hash-facts": actualRecipeBody("native-width-hash-facts", true),
    "native-width-classic-facts": actualRecipeBody("native-width-classic-facts", true),
    [recipeName]: mutate(actualRecipeBody(recipeName)),
  });
  track(root);
  const report = inspectNativeWidthHashRoute(root);
  expect(report.facts.factRecipeVerified).toBe(true);
  expect(report.facts.testCommandVerified).toBe(false);
  expect(report.facts.localCheckRegistered).toBe(false);
  expect(report.facts.ciCheckRegistered).toBe(false);
}
