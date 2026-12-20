import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  generatedRuntimeRustAssetInputPaths,
  generatedRuntimeRustAssetPaths,
} from "../runtime-assets/runtime-package-asset-compressor";
import { writeRuntimeAssetUnitFixtures } from "./validation-asset-recipes";
import { duplication, sources } from "./validation-fixture-commands";
import { fixtures } from "./validation-fixture-state";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import {
  writeCurrentMoonFixtureInputs,
  writeSvgEngineProvenanceFixture,
} from "./validation-moon-inputs";
import { writeParserBindingFixture } from "./validation-parser-bindings";

export function buildFixture(): string {
  const redirects = [
    "GIT_DIR",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_WORK_TREE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
  ];
  if (redirects.some((key) => process.env[key] !== undefined))
    throw new Error("fixture Git paths must be isolated");
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "krr-owned-contract-")));
  fixtures.push(root);
  execFileSync("git", ["init", "-q", root]);
  write(root, ".gitignore", "tmp/\nnode_modules/\n");
  for (const [name, source] of Object.entries(sources)) write(root, name, source);
  writeRuntimeAssetUnitFixtures(root);
  writeCurrentMoonFixtureInputs(root);
  writeSvgEngineProvenanceFixture(root);
  writeJson(root, "scripts/quality/duplication-policy.json", duplication);
  writeJson(root, duplication.assetManifest, {
    version: 1,
    resourcesRoot: duplication.assetResourcesRoot,
    resources: [],
  });
  writeJson(root, "scripts/html/harness-contract-policy.json", {
    schema: 1,
    codeRoots: ["scripts/", "crates/"],
    localRecipes: ["check-standard"],
    localBridge: { recipe: "check", source: "scripts/local.py" },
    ciWorkflow: ".github/workflows/check.yml",
    recipeDispatch: {},
    python: {
      lintRecipe: "python-lint",
      typeRecipe: "python-typecheck",
      ruff: "0.16.10",
      mypy: "2.4.0",
    },
    rust: { lintRecipe: "lint", workspace: "Cargo.toml" },
  });
  writeJson(root, "package.json", {
    scripts: {
      biome: "biome check --error-on-warnings",
      typecheck: "tsc --noEmit",
    },
    devDependencies: {
      typescript: "7.1.2",
      biome: "2.4.8",
      playwright: "1.64.1",
      zod: "4.6.7",
    },
  });
  write(root, "bun.lock", "{}\n");
  writeJson(root, "biome.json", {
    files: {
      includes: ["scripts/**/*.ts", "scripts/**/*.js", "tests/fixtures/quality-cache/*.ts"],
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
    include: ["scripts/**/*.ts", "scripts/**/*.js", "tests/fixtures/quality-cache/*.ts"],
  });
  write(
    root,
    "Cargo.toml",
    '[workspace]\nmembers = ["crates/demo", "crates/katana-render-runtime"]\n',
  );
  write(root, "crates/demo/Cargo.toml", '[package]\nname = "demo"\nversion = "0.1.0"\n');
  write(
    root,
    "crates/katana-render-runtime/Cargo.toml",
    '[package]\nname = "katana-render-runtime"\nversion = "0.1.0"\n',
  );
  const resource =
    "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/resources/shapes/basic.xml";
  write(root, resource, "fixture-resource-name-only");
  for (const name of generatedRuntimeRustAssetInputPaths(root)) {
    if (name === resource) continue;
    const contents = `export const fixtureRuntimeInput = ${JSON.stringify(name)};\n`;
    write(root, name, contents);
    write(
      root,
      `${name}.sha256`,
      `${createHash("sha256").update(contents).digest("hex")}  ${path.posix.basename(name)}\n`,
    );
  }
  for (const name of generatedRuntimeRustAssetPaths(root))
    write(root, name, `fixture generated output: ${name}\n`);
  write(
    root,
    ".github/workflows/check.yml",
    "jobs:\n  check:\n    steps:\n      - name: standard\n        run: just check-standard\n",
  );
  writeParserBindingFixture(root);
  track(root);
  // 各ケースの作業ファイルとindexは独立させ、複製前にテンプレートのGitオブジェクトだけをまとめる。
  execFileSync("git", ["--git-dir=.git", "repack", "-adq"], { cwd: root });
  return root;
}
