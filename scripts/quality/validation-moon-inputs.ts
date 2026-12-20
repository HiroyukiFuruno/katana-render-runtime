import fs from "node:fs";
import path from "node:path";
import { svgEngineProvenanceSources } from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";

export const moonFixtureInputPaths = [
  "scripts/quality/moon_cache_contract_test.py",
  "scripts/quality/owned_python_owner_contract.py",
  "tests/fixtures/quality-cache/moon-cache-subject.test.ts",
  "tests/fixtures/quality-cache/moon-cache-subject.ts",
  "moon.yml",
  "scripts/release/native_coverage_result_cli.py",
  "scripts/release/native_coverage_local_aggregate.py",
  "scripts/release/run_html_performance.py",
  "scripts/release/automation_release_test_cache.py",
  "scripts/release/automation_release_test_cases.py",
  "scripts/release/automation_release_test_identity.py",
  "scripts/release/runtime_script_fingerprint_files.py",
  "scripts/release/runtime_script_fingerprint_git.py",
] as const;

export function writeCurrentMoonFixtureInputs(root: string): void {
  const actualRoot = path.resolve(import.meta.dir, "../..");
  for (const name of moonFixtureInputPaths)
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
}

export function writeSvgEngineProvenanceFixture(root: string): void {
  const actualRoot = path.resolve(import.meta.dir, "../..");
  for (const name of svgEngineProvenanceSources)
    write(root, name, fs.readFileSync(path.join(actualRoot, name), "utf8"));
}
