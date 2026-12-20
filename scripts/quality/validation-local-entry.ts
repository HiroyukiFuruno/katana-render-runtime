import { expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { generatedRuntimeRustAssetPaths } from "../runtime-assets/runtime-package-asset-compressor";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import {
  inspectOwnedValidationContract,
  inspectPlaywrightRoute,
} from "./owned-validation-contract";
import { actualRuntimeAssetUnitPaths } from "./validation-asset-invocations";
import {
  playwrightConfigHelperPath,
  playwrightConfigPath,
  playwrightFixtureSource,
  playwrightMacosTestPath,
  playwrightUnitPaths,
  svgEngineProvenanceSources,
} from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { moonFixtureInputPaths } from "./validation-moon-inputs";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";

export function validationLocalEntry(): void {
  test("Playwright imports classify owned units without admitting an unknown entry", () => {
    const root = fixture();
    const extra = "scripts/html/unregistered-browser_test.ts";
    write(root, extra, playwrightFixtureSource);
    track(root);
    const report = inspectOwnedValidationContract(root);
    expect(report.units.playwright).toEqual(
      [...playwrightUnitPaths, playwrightMacosTestPath, extra].sort(),
    );
    expect(report.units.bun).not.toContain(extra);
    expect(
      report.issues.filter((issue) => issue.path === extra).map((issue) => issue.code),
    ).toEqual(["unit-local-missing", "unit-ci-missing"]);
  });

  test.each([playwrightConfigPath, playwrightConfigHelperPath, ...playwrightUnitPaths])(
    "Playwright registration rejects the missing physical input %s",
    (name) => {
      const root = fixture();
      fs.unlinkSync(path.join(root, name));
      const route = inspectPlaywrightRoute(root);
      expect(route.localRegistered).toBe(false);
      expect(route.issues.map((issue) => issue.code)).toContain("playwright-inputs-unverified");
    },
  );

  test("Playwright registration rejects all inputs disappearing from the owned inventory", () => {
    const root = fixture();
    const inputs = [playwrightConfigPath, playwrightConfigHelperPath, ...playwrightUnitPaths];
    for (const name of inputs) execFileSync("git", ["rm", "--cached", "--", name], { cwd: root });
    for (const name of inputs) fs.unlinkSync(path.join(root, name));
    const route = inspectPlaywrightRoute(root);
    expect(route.issues.map((issue) => issue.code)).toContain("playwright-inputs-unverified");
    expect(route.localRegistered).toBe(false);
    expect(route.ciRegistered).toBe(false);
  });

  test.each([
    ["type-only", 'import type { test } from "playwright/test";'],
    ["deleted cases", 'import { test } from "playwright/test";'],
    ["skip", playwrightFixtureSource.replace('test("canonical', 'test.skip("canonical')],
    ["unapproved lifecycle hook", `${playwrightFixtureSource}test.beforeEach(() => {});`],
    [
      "describe skip",
      `${playwrightFixtureSource.replace('test("canonical', 'test.describe.skip("group", () => { test("canonical')} });`,
    ],
    ["per-test timeout", `${playwrightFixtureSource}\ntest.setTimeout(6000);`],
  ] as const)("Playwright registration rejects %s test boundaries", (_label, source) => {
    const root = fixture();
    write(root, playwrightUnitPaths[0], source);
    const route = inspectPlaywrightRoute(root);
    expect(route.localRegistered).toBe(false);
    expect(route.issues.map((issue) => issue.code)).toContain("playwright-inputs-unverified");
  });

  test("actual Git inventory distinguishes tracked and nonignored untracked sources", () => {
    const root = fixture();
    write(root, "scripts/new.ts", "export const added = 1;\n");
    write(root, "tmp/ignored.ts", "ignored\n");
    const index = readOwnedRepositoryIndex(root);
    expect(index.tracked).toContain("scripts/tool_test.py");
    expect(index.untracked).toEqual(["scripts/new.ts"]);
    expect(codes(root)).toContain("untracked-source:scripts/new.ts");
  });

  test("fixture sources stay classified when its shell registration is unsupported", () => {
    const root = fixture();
    recipes(root, {
      "runtime-asset-script-test": `${actualRecipeBody("runtime-asset-script-test")}\necho unsupported owner route`,
    });
    const report = inspectOwnedValidationContract(root);
    expect(report.issues.map((issue) => `${issue.code}:${issue.path}`)).toEqual([
      "moon-cache-fixture-owner-command-unverified:Justfile",
      "moon-cache-fixture-owner-unregistered:runtime-asset-script-test",
      "moon-cache-fixture-owner-unregistered:runtime-asset-script-test",
      "parser-body-onload-test-unregistered:runtime-asset-script-test",
      "playwright-macos-registration-unverified:macos-browser-contract-test",
      "unit-local-missing:scripts/runtime-bundles/parser-body-onload-generation.test.ts",
      "unit-ci-missing:scripts/runtime-bundles/parser-body-onload-generation.test.ts",
      "unit-local-missing:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
      "unit-ci-missing:tests/fixtures/quality-cache/moon-cache-subject.test.ts",
      ...[...playwrightUnitPaths, playwrightMacosTestPath]
        .sort()
        .flatMap((name) =>
          name === playwrightMacosTestPath
            ? [`unit-local-missing:${name}`]
            : [`unit-local-missing:${name}`, `unit-ci-missing:${name}`],
        ),
    ]);
    const runtimeUnitPaths = actualRuntimeAssetUnitPaths();
    expect(report.languageCounts).toEqual({
      rust: 2,
      typescript:
        16 +
        playwrightUnitPaths.length +
        3 +
        runtimeUnitPaths.filter((name) => name.endsWith(".ts")).length +
        svgEngineProvenanceSources.length,
      javascript: 2 + runtimeUnitPaths.filter((name) => name.endsWith(".js")).length,
      python: 3 + moonFixtureInputPaths.filter((name) => name.endsWith(".py")).length,
    });
    expect(report.units).toEqual({
      bun: [
        ...runtimeUnitPaths,
        "scripts/tool_test.ts",
        "tests/fixtures/quality-cache/moon-cache-subject.test.ts",
      ].sort(),
      python: ["scripts/tool_test.py"],
      playwright: [...playwrightUnitPaths, playwrightMacosTestPath].sort(),
    });
    expect(report.moonCacheFixture).toEqual({
      path: "tests/fixtures/quality-cache/moon-cache-subject.test.ts",
      owner: "scripts/quality/moon_cache_contract_test.py",
      ownerAstHelper: "scripts/quality/owned_python_owner_contract.py",
      ownerAstContract: "moon-owner-host-evidence-barrier-v3",
      fixtureSha256: expect.stringMatching(/^[a-f0-9]{64}$/),
      ownerSha256: expect.stringMatching(/^[a-f0-9]{64}$/),
      ownerAstHelperSha256: expect.stringMatching(/^[a-f0-9]{64}$/),
      fixtureVerified: true,
      ownerVerified: true,
      ownerAstVerified: true,
      rootDagVerified: true,
      rootConfig: "moon.yml",
      rootConfigSha256: expect.stringMatching(/^[a-f0-9]{64}$/),
      localCheckRegistered: false,
      ciCheckRegistered: false,
    });
    expect(report.sourceDigest).toMatch(/^[a-f0-9]{64}$/);
    expect(report.generatedRustAssets).toEqual({
      paths: generatedRuntimeRustAssetPaths(root),
      inputCount: 3,
      inputDigest: expect.stringMatching(/^[a-f0-9]{64}$/),
      byteVerification: "not-executed",
      requiredCheck: "runtime-package-asset-check",
      localCheckRegistered: true,
      ciCheckRegistered: true,
    });
  });
}
