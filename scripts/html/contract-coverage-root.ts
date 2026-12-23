import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import {
  MATHJAX_UNUSED_INPUTS,
  NATIVE_WIDTH_HASH_INPUTS,
} from "../quality/owned-validation-contract";
import { preSplitMermaidFixture } from "../runtime-bundles/pre-split-rust";
import { runtimeUnusedImportInputs } from "../runtime-bundles/runtime-mathjax-audit-evidence-inputs";
import { coverageFixtureContexts, replaceSources } from "./contract-base-fixtures";
import {
  canonicalBunTestSourcePaths,
  finitePinnedImportClosure,
} from "./contract-coverage-imports";
import { coverageFixtureJustfile } from "./contract-coverage-justfile";
import { coverageMoonSource } from "./contract-coverage-tasks";
import { moonFixture } from "./contract-moon-fixtures";
import { MOON_TERMINAL_SOURCES } from "./graph-moon-ci-leaves";
import type { HarnessSnapshot } from "./harness-contract";
import { moonRunContract, resolveRepositoryCode } from "./harness-contract-cli";
import { MOON_QUALITY_INPUTS } from "./moon-quality-inputs";

export function localCoverageMoonFixture(): HarnessSnapshot {
  const snapshot = moonFixture();
  const root = path.resolve(import.meta.dir, "../..");
  const runtimeImportSources = runtimeUnusedImportInputs(root).sources.map((file) =>
    path.relative(root, file),
  );
  const canonicalRecipeSourcePaths = canonicalBunTestSourcePaths(root);
  const fixtureCrateScriptPaths = [
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/drawio/runtime_definition.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mermaid/runtime_definition.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mermaid/runtime_entrypoint.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/shared/dom_fragments.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/shared/runtime_bundle.ts",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/zenuml/runtime_definition.ts",
  ];
  const pinnedSourcePaths = new Set([
    ...runtimeImportSources.filter((name) => !canonicalRecipeSourcePaths.has(name)),
    ...NATIVE_WIDTH_HASH_INPUTS,
    ...MATHJAX_UNUSED_INPUTS,
    "scripts/build/initialize_ci_capacity_state.py",
    "scripts/quality/duplication-check_test.ts",
    ...fixtureCrateScriptPaths,
    "scripts/quality/moon_cache_contract_test.py",
    "scripts/mermaid/browser-process-observe.py",
    "scripts/quality/duplication-schema.ts",
    "scripts/quality/owned-source-inventory.ts",
    "scripts/release/runtime_script_cache_cli.py",
    "scripts/runtime-bundles/bundle-runtime.ts",
    "scripts/runtime-bundles/runtime-bundle-cli.ts",
    "scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts",
    "scripts/runtime-bundles/runtime-rust-facts-host.ts",
    "scripts/runtime-bundles/runtime-rust-facts-host-inputs.ts",
    "scripts/runtime-bundles/runtime-rust-facts-host-protocol.ts",
    "scripts/runtime-bundles/runtime-source-provenance.ts",
    "scripts/runtime-bundles/runtime-unused-semantic-node.ts",
    "scripts/runtime-bundles/runtime-unused-check.ts",
    "scripts/mermaid/official-renderer.ts",
  ]);
  const syntheticSourcePaths = new Set(
    [...canonicalRecipeSourcePaths].filter((name) => !pinnedSourcePaths.has(name)),
  );
  const historical = new Map<string, string>();
  for (const name of NATIVE_WIDTH_HASH_INPUTS) {
    const source = preSplitMermaidFixture(name);
    if (source !== undefined) historical.set(name, source);
  }
  for (const name of finitePinnedImportClosure(
    root,
    pinnedSourcePaths,
    syntheticSourcePaths,
    historical,
  ))
    pinnedSourcePaths.add(name);
  for (const name of [...pinnedSourcePaths, ...canonicalRecipeSourcePaths])
    snapshot.tracked.add(name);
  const packageJson = z
    .record(z.string(), z.unknown())
    .parse(JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8")));
  const packageDependencies = new Set<string>([
    ...Object.keys(z.record(z.string(), z.unknown()).parse(packageJson.dependencies ?? {})),
    ...Object.keys(z.record(z.string(), z.unknown()).parse(packageJson.devDependencies ?? {})),
  ]);
  coverageFixtureContexts.set(snapshot, {
    dependencies: packageDependencies,
    resolveCode: (reference, importer) =>
      resolveRepositoryCode(root, snapshot.policy.codeRoots, reference, importer),
  });
  const fixtureSourcePaths = new Set([
    ...Object.keys(moonRunContract(root).inputSha256),
    ...MOON_QUALITY_INPUTS,
    "scripts/build/cargo_capacity_guard.py",
    "scripts/hooks/local_review_lock.py",
    "scripts/hooks/run_locked_command.py",
    "scripts/html/helper.ts",
    "scripts/html/main.ts",
    "scripts/quality/duplication-check.ts",
    "scripts/quality/owned-validation-contract.ts",
    "scripts/release/native_coverage_local_aggregate.py",
    "scripts/release/native_coverage_result_cli.py",
    "scripts/release/native_nextest_root_coverage.py",
  ]);
  const fixtureRead = snapshot.read;
  snapshot.read = (name) => {
    const fixtureSource = fixtureRead(name) ?? historical.get(name);
    if (fixtureSource !== undefined) return fixtureSource;
    if (!pinnedSourcePaths.has(name)) {
      if (canonicalRecipeSourcePaths.has(name))
        return 'import { test } from "bun:test"; test("coverage unit fixture", () => {});\n';
      if (!fixtureSourcePaths.has(name)) return undefined;
    }
    const absolute = path.join(root, name);
    return fs.existsSync(absolute) && fs.statSync(absolute).isFile()
      ? fs.readFileSync(absolute, "utf8")
      : undefined;
  };
  if (!snapshot.policy.moon) throw new Error("fixture moon policy missing");
  snapshot.biomeIncludes.push(...fixtureCrateScriptPaths);
  snapshot.typeIncludes.push(...fixtureCrateScriptPaths);
  snapshot.javaScriptTyped = (name) =>
    name ===
    "crates/katana-render-runtime/src/renderer/backends/html_runtime/dom_bootstrap_test.js";
  snapshot.biomeIncludes.push(
    "crates/katana-render-runtime/src/renderer/backends/html_runtime/dom_bootstrap_test.js",
  );
  snapshot.typeIncludes.push(
    "crates/katana-render-runtime/src/renderer/backends/html_runtime/dom_bootstrap_test.js",
  );
  snapshot.policy.moon.entry = "coverage";
  snapshot.policy.moon.requiredHeavy.push("coverage", "unit-test", "runtime-asset-script-test");
  const moonSource = coverageMoonSource(snapshot);
  const terminalSources = Object.fromEntries(
    Object.keys(MOON_TERMINAL_SOURCES).map((name) => [
      name,
      fs.readFileSync(path.join(root, name), "utf8"),
    ]),
  );
  replaceSources(snapshot, {
    "moon.yml": moonSource,
    ...terminalSources,
    [snapshot.policy.ciWorkflow]:
      "jobs:\n  test:\n    steps:\n      - run: bun run moon --concurrency 3 exec krr:coverage --on-failure continue --no-actions\n",
    Justfile: coverageFixtureJustfile(snapshot.read("Justfile") ?? ""),
    "scripts/build/cargo_capacity_guard.py": fs.readFileSync(
      path.join(root, "scripts/build/cargo_capacity_guard.py"),
      "utf8",
    ),
  });
  snapshot.tracked.add("scripts/build/cargo_capacity_guard.py");
  snapshot.tracked.add("scripts/release/native_coverage_result_cli.py");
  snapshot.tracked.add("scripts/release/native_coverage_local_aggregate.py");
  snapshot.tracked.add("scripts/release/native_coverage_local_anchor.py");
  snapshot.tracked.add("scripts/release/native_coverage_local_result.py");
  snapshot.tracked.add("scripts/release/native_nextest_root_coverage.py");
  for (const name of Object.keys(MOON_TERMINAL_SOURCES)) snapshot.tracked.add(name);
  for (const name of [...snapshot.graph.local, ...snapshot.graph.ci]) snapshot.tracked.add(name);
  return snapshot;
}
