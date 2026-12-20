import { expect, test } from "bun:test";
import path from "node:path";
import { readRootJustfile } from "../html/harness-contract-graph";
import {
  inspectMoonCacheFixtureRoute,
  inspectNativeWidthHashRoute,
} from "./owned-validation-contract";
import { nativeWidthHashHeader } from "./validation-asset-invocations";
import { REPOSITORY_GRAPH_TEST_TIMEOUT_MS } from "./validation-fixture-state";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import {
  expectNativeWidthHashRouteFailure,
  nativeWidthHashFixture,
} from "./validation-width-fixture";

export function validationWidthRegistration(): void {
  test.each([
    ["reordered parameters", "native-width-hash-facts source_root=REPO_ROOT root=REPO_ROOT:"],
    ["changed repository default", "native-width-hash-facts root=. source_root=REPO_ROOT:"],
    ["changed source default", "native-width-hash-facts root=REPO_ROOT source_root=.:"],
    [
      "extra parameter",
      "native-width-hash-facts root=REPO_ROOT source_root=REPO_ROOT extra=REPO_ROOT:",
    ],
  ])("scoped NativeWidth binding rejects %s in the recipe header", (_name, changedHeader) => {
    const root = nativeWidthHashFixture();
    const justfile = readRootJustfile(root);
    expect(justfile).toContain(nativeWidthHashHeader);
    write(root, "Justfile", justfile.replace(nativeWidthHashHeader, changedHeader));
    track(root);
    expectNativeWidthHashRouteFailure(root, "native-width-hash-fact-recipe-unverified");
  });

  test("scoped NativeWidth binding rejects a removed focused audit test", () => {
    const root = nativeWidthHashFixture();
    const recipe = actualRecipeBody("runtime-unused-script-regression-run");
    recipes(root, {
      "native-width-hash-facts": actualRecipeBody("native-width-hash-facts"),
      "native-width-classic-facts": actualRecipeBody("native-width-classic-facts"),
      "runtime-unused-script-regression-run": recipe.replace(
        "scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts",
        "scripts/runtime-bundles/unregistered-native-width-hash_test.ts",
      ),
    });
    track(root);
    const report = inspectNativeWidthHashRoute(root);
    expect(report.facts.testCommandVerified).toBe(false);
    expect(report.facts.localCheckRegistered).toBe(false);
    expect(report.facts.ciCheckRegistered).toBe(false);
    expect(report.issues.map((issue) => issue.code)).toContain(
      "native-width-hash-test-unregistered",
    );
  });

  test("scoped NativeWidth binding rejects a changed guarded facts route", () => {
    const root = nativeWidthHashFixture();
    const canonicalRecipe = actualRecipeBody("native-width-hash-facts", true);
    const baseline = inspectNativeWidthHashRoute(root);
    expect(baseline.facts.factRecipeVerified).toBe(true);
    recipes(root, {
      "native-width-hash-facts": canonicalRecipe.replace(
        "run {{quote(root)}} native-width",
        "run {{quote(root)}} mathjax",
      ),
      "runtime-unused-script-regression-run": actualRecipeBody(
        "runtime-unused-script-regression-run",
      ),
    });
    track(root);
    expectNativeWidthHashRouteFailure(root, "native-width-hash-fact-recipe-unverified");
  });

  test(
    "the actual repository binds the Moon fixture to its real owner in both standard lanes",
    () => {
      const report = inspectMoonCacheFixtureRoute(path.resolve(import.meta.dir, "../.."));
      expect(report.issues.filter((issue) => issue.code.startsWith("moon-cache-fixture-"))).toEqual(
        [],
      );
      expect(report.binding.path).toBe("tests/fixtures/quality-cache/moon-cache-subject.test.ts");
      expect(report.binding.owner).toBe("scripts/quality/moon_cache_contract_test.py");
      expect(report.binding.ownerAstHelper).toBe("scripts/quality/owned_python_owner_contract.py");
      expect(report.binding.ownerAstContract).toBe("moon-owner-host-evidence-barrier-v3");
      expect(report.binding.fixtureVerified).toBe(true);
      expect(report.binding.ownerAstVerified).toBe(true);
      expect(report.binding.rootDagVerified).toBe(true);
      expect(report.binding.localCheckRegistered).toBe(true);
      expect(report.binding.ciCheckRegistered).toBe(true);
      expect(report.binding.ownerAstHelperSha256).toMatch(/^[a-f0-9]{64}$/);
      expect(report.bunUnitRegistered).toBe(true);
    },
    REPOSITORY_GRAPH_TEST_TIMEOUT_MS,
  );
}
