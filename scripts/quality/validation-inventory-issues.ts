import { expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { RUNTIME_QUALITY_LEAVES } from "../html/harness-contract-graph";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import {
  actualRuntimeAssetTestInvocations,
  actualRuntimeAssetUnitPaths,
} from "./validation-asset-invocations";
import { playwrightMacosRecipe, playwrightUnitPaths } from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { actualRecipeBody } from "./validation-recipe-headers";
import { expectRuntimeAssetRegistrationRejected } from "./validation-strict-fixture";
import { fixture } from "./validation-template-copy";

export function codes(root: string): Set<string> {
  return new Set(
    inspectOwnedValidationContract(root).issues.map((issue) => `${issue.code}:${issue.path}`),
  );
}
export function validationInventoryIssues(): void {
  test("fixture clones keep source bytes and Git indexes independent", () => {
    const first = fixture();
    const original = fs.readFileSync(path.join(first, "scripts/tool.ts"), "utf8");
    write(first, "scripts/tool.ts", "export const value = 2;\n");
    write(first, "scripts/clone-only.ts", "export const cloneOnly = true;\n");
    track(first);
    const second = fixture();
    expect(fs.readFileSync(path.join(second, "scripts/tool.ts"), "utf8")).toBe(original);
    expect(readOwnedRepositoryIndex(first).tracked).toContain("scripts/tool.ts");
    expect(readOwnedRepositoryIndex(first).tracked).toContain("scripts/clone-only.ts");
    expect(readOwnedRepositoryIndex(second).tracked).toContain("scripts/tool.ts");
    expect(readOwnedRepositoryIndex(second).tracked).not.toContain("scripts/clone-only.ts");
    const firstTool = fs.statSync(path.join(first, "scripts/tool.ts"));
    const secondTool = fs.statSync(path.join(second, "scripts/tool.ts"));
    expect(firstTool.ino).not.toBe(secondTool.ino);
    expect(firstTool.nlink).toBe(1);
    expect(secondTool.nlink).toBe(1);
  });

  test("runtime asset registration uses Playwright without dropping sibling Bun tests", () => {
    const invocations = actualRuntimeAssetTestInvocations();
    const chromeTest = "scripts/html/feature-catalog_test.ts";
    const pureHtmlTests = [
      "scripts/html/visual-state-fidelity_test.ts",
      "scripts/html/dynamic-fidelity_test.ts",
      "scripts/html/interim-feature-results_test.ts",
    ];
    const catalogFontTest = "scripts/html/catalog-font-equivalence_test.ts";
    const catalogInvocation = invocations.find((paths) => paths.includes(catalogFontTest));

    expect(invocations.filter((paths) => paths.includes(chromeTest))).toEqual([]);
    expect(catalogInvocation).toEqual([
      "scripts/html/harness-contract_test.ts",
      "scripts/html/stage-score_test.ts",
      "scripts/html/stage-score-suite_test.ts",
      catalogFontTest,
      "scripts/html/chromium-font-trace_test.ts",
      "scripts/html/catalog-capture-producer-context_test.ts",
      "scripts/html/anonymized-fixture_test.ts",
      "scripts/html/actual-svg-font-request_test.ts",
      "scripts/html/compare-toc-evidence_test.ts",
    ]);
    expect(invocations.find((paths) => paths.includes(pureHtmlTests[0] ?? ""))).toEqual(
      pureHtmlTests,
    );
    const runtimeAssetCommands = actualRecipeBody("runtime-asset-script-test").split("\n");
    expect(runtimeAssetCommands.slice(-2)).toEqual([
      `just ${playwrightMacosRecipe}`,
      "just browser-contract-test",
    ]);
    for (const [id, testPath] of RUNTIME_QUALITY_LEAVES) {
      expect(actualRecipeBody(`${id}-run`)).toBe(
        `bun test --path-ignore-patterns 'tmp/**' ./${testPath}`,
      );
      expect(actualRecipeBody("runtime-asset-script-aggregate-run")).toContain(
        `just runtime-unused-script-verify-run ${id}`,
      );
    }
    expect(actualRecipeBody("browser-contract-test")).toBe(
      "node node_modules/playwright/cli.js test --config scripts/html/playwright.config.ts",
    );
    for (const playwrightUnit of playwrightUnitPaths)
      expect(actualRuntimeAssetUnitPaths()).not.toContain(playwrightUnit);
    expect(actualRuntimeAssetUnitPaths()).toEqual(expect.arrayContaining(pureHtmlTests));
    expect(actualRuntimeAssetUnitPaths()).toContain(
      "scripts/mermaid/native_cli_managed_frozen_build_test.ts",
    );
  });

  for (const requiredTest of [
    "catalog-font-equivalence",
    "chromium-font-trace",
    "actual-svg-font-request",
  ]) {
    test(`runtime asset registration rejects a missing ${requiredTest} test`, () => {
      const recipe = actualRecipeBody("runtime-asset-script-other-run");
      const token = ` ./scripts/html/${requiredTest}_test.ts`;
      const mutated = recipe.replace(token, "");
      expect(mutated).not.toBe(recipe);
      expectRuntimeAssetRegistrationRejected(mutated);
    });
  }

  test.each([
    ["empty", ""],
    ["configured", "rtk"],
  ] as const)("Just RTK proxy prefixes render correctly when RTK is %s", (_name, rtk) => {
    const root = path.resolve(import.meta.dir, "../..");
    const env: NodeJS.ProcessEnv = { ...process.env, RTK: rtk };
    delete env.CARGO;
    const expectedPrefix = rtk === "" ? "" : "rtk proxy ";

    const buildArgv = `${expectedPrefix}cargo test --release -p katana-render-runtime --lib --no-run --locked --message-format=json`;
    for (const recipe of [
      "html-input-state-fidelity-check",
      "html-input-state-fidelity-interim-check",
      "html-input-state-fidelity-release95-check",
      "html-dynamic-fidelity-check",
      "html-dynamic-fidelity-interim-check",
      "html-dynamic-fidelity-release95-check",
      "html-fidelity-check",
      "html-fidelity-interim-check",
      "html-fidelity-release95-check",
    ]) {
      const result = spawnSync("just", ["--dry-run", recipe], {
        cwd: root,
        encoding: "utf8",
        env,
      });
      expect(result.status).toBe(0);
      const output = `${result.stdout}\n${result.stderr}`;
      const buildCommands = [
        ...output.matchAll(
          /(?:^|;\s*)((?:rtk proxy )?cargo test --release -p katana-render-runtime --lib --no-run[^;>\n]*)(?=\s*>)/gu,
        ),
      ].map((match) => match[1]?.trim());
      expect(buildCommands).toEqual([buildArgv]);
    }

    const capacityResult = spawnSync("just", ["--dry-run", "build-capacity-check"], {
      cwd: root,
      encoding: "utf8",
      env,
    });
    expect(capacityResult.status).toBe(0);
    const capacityOutput = `${capacityResult.stdout}\n${capacityResult.stderr}`;
    const capacityCommand = `${expectedPrefix}python3 -m unittest discover -s scripts/build -p 'cargo_capacity_guard*test.py' -v`;
    expect(capacityOutput.split(capacityCommand)).toHaveLength(2);
  });
}
