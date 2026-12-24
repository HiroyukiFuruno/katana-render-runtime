import fs from "node:fs";
import path from "node:path";
import {
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_REGRESSION_TESTS,
} from "../html/harness-contract-graph";
import { actualRuntimeAssetUnitPaths } from "./validation-asset-invocations";
import { recipeBodies } from "./validation-fixture-commands";
import {
  playwrightConfigHelperPath,
  playwrightConfigPath,
  playwrightFixtureSource,
  playwrightGeometryTestPath,
  playwrightMacosConfigPath,
  playwrightMacosRecipe,
  playwrightMacosTestPath,
  playwrightUnitPaths,
  runtimeAssetUnitFixtureSource,
} from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { actualRecipeBody } from "./validation-recipe-source";

export function fixtureRecipeBodies(): Record<string, string> {
  const runtimeAssetScriptTest = actualRecipeBody("runtime-asset-script-other-run")
    .split("\n")
    .filter((line) => !line.startsWith("bun scripts/runtime-bundles/runtime-unused-check.ts "))
    .join("\n");
  const runtimeUnusedLeafIds = [
    "runtime-unused-fragment-loader",
    "runtime-unused-bundle-definitions",
    "runtime-unused-check",
    "runtime-unused-tool-fingerprint",
    "runtime-unused-mathjax",
    "runtime-unused-native-width",
    "runtime-unused-rust-classic",
  ];
  const runtimeUnusedLeafRecipes = Object.fromEntries(
    runtimeUnusedLeafIds.map((id, index) => [
      `${id}-run`,
      `bun test --path-ignore-patterns 'tmp/**' ./${RUNTIME_UNUSED_REGRESSION_TESTS[index]}`,
    ]),
  );
  return {
    ...recipeBodies,
    "check-standard": `${recipeBodies["check-standard"] ?? ""}\njust runtime-bundle-check`,
    "runtime-asset-script-test": runtimeAssetScriptTest,
    "runtime-asset-script-aggregate-run": actualRecipeBody("runtime-asset-script-aggregate-run"),
    "runtime-asset-script-preflight-run": actualRecipeBody("runtime-asset-script-preflight-run"),
    "runtime-classic-generation-evidence": actualRecipeBody("runtime-classic-generation-evidence"),
    "runtime-asset-script-other-run": runtimeAssetScriptTest,
    "runtime-unused-script-regression": actualRecipeBody("runtime-unused-script-regression"),
    "runtime-unused-script-producer-run": actualRecipeBody("runtime-unused-script-producer-run"),
    "runtime-unused-script-verify-run": actualRecipeBody("runtime-unused-script-verify-run"),
    "runtime-unused-script-cache-key": actualRecipeBody("runtime-unused-script-cache-key"),
    "runtime-unused-script-final-verify-run": actualRecipeBody(
      "runtime-unused-script-final-verify-run",
    ),
    "runtime-unused-script-regression-run": actualRecipeBody(
      "runtime-unused-script-regression-run",
    ),
    ...runtimeUnusedLeafRecipes,
    ...Object.fromEntries(
      RUNTIME_QUALITY_LEAVES.map(([id]) => [`${id}-run`, actualRecipeBody(`${id}-run`)]),
    ),
    "runtime-bundle-check": actualRecipeBody("runtime-bundle-check"),
    "rust-facts-host-build": actualRecipeBody("rust-facts-host-build", true),
    "rust-facts-host-metadata": actualRecipeBody("rust-facts-host-metadata", true),
    "rust-facts-host-prebuild": actualRecipeBody("rust-facts-host-prebuild"),
    "mathjax-owned-evidence": actualRecipeBody("mathjax-owned-evidence"),
    "browser-contract-test": actualRecipeBody("browser-contract-test"),
    [playwrightMacosRecipe]: actualRecipeBody(playwrightMacosRecipe),
  };
}

export function writeRuntimeAssetUnitFixtures(root: string): void {
  const actualRoot = path.resolve(import.meta.dir, "../..");
  const duplicationSources = new Set([
    "scripts/quality/duplication-check_test.ts",
    "scripts/quality/duplication-check.ts",
    "scripts/quality/duplication-schema.ts",
    "scripts/quality/owned-source-inventory.ts",
    "scripts/drawio/resource-common.ts",
    "scripts/drawio/resource-image-validation.ts",
  ]);
  for (const name of actualRuntimeAssetUnitPaths())
    write(
      root,
      name,
      duplicationSources.has(name)
        ? fs.readFileSync(path.join(actualRoot, name), "utf8")
        : runtimeAssetUnitFixtureSource,
    );
  for (const name of [...duplicationSources].filter(
    (name) => !fs.existsSync(path.join(root, name)),
  ))
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
  for (const name of playwrightUnitPaths)
    write(
      root,
      name,
      name === playwrightGeometryTestPath
        ? fs.readFileSync(path.join(actualRoot, name), "utf8")
        : playwrightFixtureSource,
    );
  for (const name of [playwrightMacosTestPath, playwrightMacosConfigPath])
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
  write(
    root,
    ".github/workflows/test-and-build.yml",
    fs.readFileSync(path.join(actualRoot, ".github/workflows/test-and-build.yml"), "utf8"),
  );
  for (const name of [
    ".github/actions/native-tools/action.yml",
    ".github/actions/native-checks/action.yml",
    ".github/actions/validation-scope/action.yml",
  ])
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
  write(
    root,
    playwrightConfigPath,
    fs.readFileSync(path.join(actualRoot, playwrightConfigPath), "utf8"),
  );
  write(
    root,
    playwrightConfigHelperPath,
    fs.readFileSync(path.join(actualRoot, playwrightConfigHelperPath), "utf8"),
  );
}
