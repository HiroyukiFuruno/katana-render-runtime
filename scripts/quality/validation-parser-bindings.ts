import fs from "node:fs";
import path from "node:path";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { write, writeJson } from "./validation-fixture-writer";
import { recipes } from "./validation-recipe-headers";

export function writeParserBindingFixture(root: string): void {
  const directory = "crates/katana-render-runtime/src/renderer/backends/html_runtime";
  const canonical = `${directory}/parser_body_onload.ts`;
  const output = `${directory}/parser_body_onload.js`;
  const host = `${directory}/host_parser_onload.d.ts`;
  const producer = "scripts/runtime-bundles/parser-body-onload-generation.ts";
  const unitTest = "scripts/runtime-bundles/parser-body-onload-generation.test.ts";
  const domBootstrap = `${directory}/dom_bootstrap_test.js`;
  const actualRoot = path.resolve(import.meta.dir, "../..");
  for (const name of [canonical, output, host, producer, unitTest, domBootstrap])
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
  const options = {
    target: "ES2024",
    module: "ESNext",
    moduleResolution: "Bundler",
    lib: ["ES2024"],
    types: [],
    strict: true,
    noImplicitAny: true,
    strictNullChecks: true,
    noUncheckedIndexedAccess: true,
    exactOptionalPropertyTypes: true,
    useUnknownInCatchVariables: true,
    noEmit: true,
    noUnusedLocals: true,
    noUnusedParameters: true,
  };
  writeJson(root, "scripts/quality/tsconfig-owned-native-html-parser.json", {
    compilerOptions: options,
    files: [`../../${canonical}`, `../../${host}`],
  });
  writeJson(root, "scripts/quality/tsconfig-owned-native-html-parser-tool.json", {
    compilerOptions: { ...options, allowJs: true, checkJs: true },
    files: [
      producer.replace("scripts/", "../"),
      unitTest.replace("scripts/", "../"),
      "../../crates/katana-render-runtime/src/renderer/backends/html_runtime/dom_bootstrap_test.js",
    ],
  });
  writeJson(root, "package.json", {
    scripts: {
      biome: "biome check --error-on-warnings",
      typecheck:
        "tsc --noEmit && tsc -p scripts/quality/tsconfig-owned-native-html-parser.json --noEmit && tsc -p scripts/quality/tsconfig-owned-native-html-parser-tool.json --noEmit",
    },
    devDependencies: {
      "@swc/core": "1.13.5",
      typescript: "7.1.2",
      biome: "2.4.8",
      zod: "4.6.7",
      playwright: "1.64.1",
    },
  });
  writeJson(root, "tsconfig.json", {
    compilerOptions: {
      strict: true,
      noUnusedLocals: true,
      noUnusedParameters: true,
      useUnknownInCatchVariables: true,
      lib: ["es2024"],
      allowJs: true,
      checkJs: true,
    },
    include: [
      "scripts/**/*.ts",
      "scripts/**/*.js",
      "crates/**/*.js",
      "tests/fixtures/quality-cache/*.ts",
    ],
    exclude: [
      "crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.js",
    ],
  });
  writeJson(root, "biome.json", {
    files: {
      includes: [
        "scripts/**/*.ts",
        "scripts/**/*.js",
        "tests/fixtures/quality-cache/*.ts",
        "crates/katana-render-runtime/src/renderer/backends/html_runtime/**/*.js",
        "crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.ts",
        "crates/katana-render-runtime/src/renderer/backends/html_runtime/host_parser_onload.d.ts",
      ],
    },
  });
  recipes(root, {
    "check-standard": fixtureRecipeBodies()["check-standard"] ?? "",
  });
}
